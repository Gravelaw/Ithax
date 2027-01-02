"""Reading, writing, editing and validating a project's model (spec 3 "Revision",
"Endpoints", "Model edits"; AKS-111, redesigned after the review of PR #35).

``ModelStore`` is what the model routes call. Two mechanisms hold every path:

- **Admission.** A model document is admitted only when it becomes the exact bytes the
  service writes (``encode_json``: JSON without NaN or infinities, in strict UTF-8).
  ``admit`` is the one gate, run on every path and whatever else loading reports: a
  ``model.json`` read from disk (``GET``, edits, the 409 body, an opened folder; E186), a
  ``PUT`` body (E100), the result of an edit batch (E180) and ``validate`` (its E100 is
  the only issue reported). An edit's own fields are checked as the request's shape first
  (E184, ``ithax.model.edits.check_edits``).
- **Saving.** ``_commit`` saves ``model.json`` and then ``project.json`` (the new revision)
  as one change through ``ithax.service.commit``, which a data import also uses: both
  files' bytes first, then the commit record, then the renames (#71). A failure before the
  record changes nothing (E186, "not saved"). A failure after it leaves the change recorded,
  to be finished on the next use of the project (E186, "recorded"), so the folder never
  pairs one revision with another's model. The project's listeners are told only once the
  change is in place. Every write of one project holds that project's lock, so two writes that state
  the same ``base_revision`` cannot both pass the check. The lock is re-entrant and public
  (``locked``): a data import holds it while it saves a file and its column index, and a
  run while it reads the model and its data, so neither sees half of the other (AKS-113).

A refused write changes nothing: 400 with E184 (malformed), E180 (an edit that cannot be
applied), E100 or E101 (a ``PUT`` body that fails the schema pass) or E186 (a project
folder or ``model.json`` that cannot be used), or 409 with E181 (a stale
``base_revision``). The store never puts exception text in a message (guide
"Conventions", Errors).
"""

from __future__ import annotations

import contextlib
import logging
import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ithax.engines.adapter import EngineAdapter
from ithax.engines.registry import installed_engines, select_adapter
from ithax.model.catalogue import BlockType
from ithax.model.data import DataIndex, read_data_index
from ithax.model.edits import apply_edits, check_edits, first_unstorable, renames_of
from ithax.model.issues import SCHEMA_CODES, Issue, issue_limit, pointer
from ithax.model.loading import LoadResult, load_document, load_text
from ithax.model.model import Model
from ithax.model.model_file import (
    MAX_MODEL_BYTES,
    ModelFileTooLarge,
    model_bytes,
    read_model_file,
)
from ithax.model.new_step import fit_new_step
from ithax.model.schema import schema_pass
from ithax.service.commit import CommitFailed, Overtaken, Planned, replace_in_order
from ithax.service.errors import MALFORMED, PROJECT_FOLDER, ServiceError, malformed
from ithax.service.events import ProjectEvents, Rename
from ithax.service.lock_table import LockTable
from ithax.service.projects_store import (
    MODEL_FILE,
    PROJECT_FILE,
    ProjectRecord,
    ProjectRegistry,
    encode_json,
    read_project,
    sha256,
    write_json,
)
from ithax.strict_json import MAX_DEPTH, MAX_WHOLE, json_text, parse_json, too_deep

__all__ = [
    "CONFLICT",
    "EDIT_REJECTED",
    "ModelStore",
    "Written",
    "admit",
    "base_revision",
    "writable",
]

_log = logging.getLogger(__name__)

#: Spec 1: an edit that cannot be applied (400), and a model changed since the stated
#: revision (409).
EDIT_REJECTED = "E180"
CONFLICT = "E181"

# A revision as the query parameter writes it (at most 18 digits, so it fits 64 bits).
_WHOLE = re.compile(r"-?[0-9]{1,18}")


#: The coarsest step of a file system's clock the service allows for (FAT's is 2 s).
_TICK_NS = 2_000_000_000


def _no_seed() -> int:
    # Loading for issues only: a seed the file leaves out is never used, so none is drawn.
    return 0


@dataclass(frozen=True)
class Written:
    """A saved model, its new revision and the issues of loading it."""

    model: object
    revision: int
    issues: tuple[Issue, ...]

    def body(self) -> dict[str, Any]:
        """The response body ``{model, revision, issues}``."""
        return {
            "model": self.model,
            "revision": self.revision,
            "issues": [issue.as_dict() for issue in self.issues],
        }


def admit(document: object) -> Issue | None:
    """The admission gate: ``None`` for a ``document`` that ``model.json`` can hold, or an
    E100 issue: the model nests deeper than ``MAX_DEPTH`` (#290), or a value stops it from
    being written (a number JSON cannot hold, or text that is not valid Unicode). Such a
    file cannot be read unambiguously, so spec 1 makes it a schema-pass issue; the issue
    never quotes the value. Every saved model passes here, so a model the store accepts is
    one it can read back (review of PR #302: an edit can land deeper than its request). The
    size is not judged here, since a file being read passes here too: ``writable``. Nor is it
    indented, since a small and deep one takes gigabytes so (#1104)."""
    if too_deep(document):
        return Issue(
            code="E100",
            component=None,
            path="",
            message=f"The model cannot be stored: it is nested too deeply, more than "
            f"{MAX_DEPTH} levels of objects and arrays.",
            hint=f"A model may nest objects and arrays at most {MAX_DEPTH} levels deep, "
            "counting the top-level object as level 1.",
        )
    try:
        json_text(document, compact=True).encode("utf-8")
    except (TypeError, ValueError):
        place = first_unstorable(document) or ""
        where = f"at '{place}'" if place else "in the model"
        return Issue(
            code="E100",
            component=None,
            path=place,
            message=f"The model cannot be stored: the value {where} is a number too large "
            "to store, or text that is not valid Unicode.",
            hint="Write numbers a 64-bit float can hold (below about 1.8e308) and text "
            "that is valid Unicode.",
        )
    return None


def writable(document: object) -> bytes | Issue:
    """The bytes of ``model.json`` for a model about to be saved; the E100 issue of ``admit``,
    or that they would be more than the file may hold (#564)."""
    return admit(document) or model_bytes(document)


def _folder_error(message: str, issues: Sequence[Issue] = ()) -> ServiceError:
    return ServiceError(400, PROJECT_FOLDER, message, issues)


@dataclass(frozen=True)
class _Stored:
    """A ``model.json`` as read and admitted: its document and its bytes."""

    document: object
    data: bytes


@dataclass(frozen=True)
class _Loaded:
    """A model as loaded, and whether that rests on its text alone (``ModelStore._keep``)."""

    result: LoadResult
    by_text: bool


@dataclass(frozen=True)
class _Seen:
    """A project's ``model.json`` as it was last seen: its revision, its digest (``None`` after
    a replayed save, until the next look), and its inode, size and times, by which the same file
    is not read again; ``None`` for one so new that it may still change within a clock tick."""

    revision: int
    digest: str | None
    mark: tuple[int, int, int, int] | None


@dataclass(frozen=True)
class _Kept:
    """The last model saved, as loaded: its project, its ``model.json`` and the result."""

    pid: str
    data: bytes
    result: LoadResult


class ModelStore:
    """The models of the registered projects.

    ``adapters`` are the installed adapters, for engine selection, the component types of
    ``add_component`` and the adapter's ``validate``; ``events`` are told of every write;
    ``data_index`` gives the column index of a project's ``data/`` folder (``read_data_index``
    by default).
    """

    def __init__(
        self,
        projects: ProjectRegistry,
        adapters: Mapping[str, EngineAdapter],
        events: ProjectEvents,
        data_index: Callable[[Path], DataIndex] = read_data_index,
    ) -> None:
        self.projects = projects
        self.adapters = adapters
        self.events = events
        self.data_index = data_index
        #: Each project's write lock, re-entrant, kept only while in use (#569).
        self.locks: LockTable[str] = LockTable(threading.RLock)
        #: The last model saved, until it is checked (``_keep``).
        self._kept: _Kept | None = None
        #: The digest of each project's last saved model, which passed the schema pass (#590).
        self._passed: dict[str, str] = {}
        #: What each used project's ``model.json`` last was (``_taken_in``).
        self._seen: dict[str, _Seen] = {}

    # --- reading ---------------------------------------------------------------------

    @contextmanager
    def locked(self, pid: str) -> Iterator[None]:
        """Holds project ``pid``'s write lock: no write of its model or data is under way
        meanwhile. Re-entrant, so a holder may call the store's own methods."""
        with self.locks.held(pid):
            yield

    @contextlib.contextmanager
    def settled(self, pid: str) -> Iterator[tuple[Path, ProjectRecord]]:
        """Holds project ``pid``'s write lock, finishes a save recorded in its folder, and
        gives the folder and its record. Every read of the folder's model, ``project.json``
        or column index is made inside one such hold, so no save can be left unfinished
        between the settling and the read (fifth review of PR #182;
        ``tests/test_conventions.py`` checks it). A folder that does not answer is refused
        before the lock is waited for, which a use that it holds up may hold (#844)."""
        self.projects.answering(pid)
        with self.locked(pid):
            yield self._record(pid)

    def _record(self, pid: str) -> tuple[Path, ProjectRecord]:
        folder = self.projects.folder(pid)
        record = read_project(folder)
        if record is None or record.id != pid:
            raise _folder_error(
                f"The project '{pid}' cannot be used: the {PROJECT_FILE} in '{folder}' is "
                "missing or cannot be read."
            )
        return folder, self._taken_in(folder, record)

    def _taken_in(self, folder: Path, record: ProjectRecord) -> ProjectRecord:
        """``record``, with a ``model.json`` that another program changed taken in as the next
        revision (#811): a revision says which model it numbers only while the file is the one
        the service saved. Every use of the project passes here, so a write that states the
        revision before the change is refused (E181), and the project's listeners hear of a
        revision by no known client.

        The file is another's when its digest is not the one ``project.json`` holds. It is too
        when both files were replaced together (a ``git pull``, a folder kept in step) and the
        revision did not rise above the last one seen here, or fell below it, since a window
        may still state that one. A revision that rose is taken as it is, and told."""
        seen = self._seen.get(record.id)
        try:
            stat = (folder / MODEL_FILE).stat()
            mark = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            # A file changed this moment may change again within one tick of its clock.
            settled = time.time_ns() - max(stat.st_mtime_ns, stat.st_ctime_ns) > _TICK_NS
            if seen is not None and settled and seen.mark == mark and seen.digest:
                digest = seen.digest
            else:
                digest = sha256(read_model_file(folder / MODEL_FILE))
        except (OSError, ModelFileTooLarge):
            return record  # a use that needs the model says what is wrong with it
        replaced = record.model_sha256 is not None and digest != record.model_sha256
        if seen is not None:
            rose = record.model_revision - seen.revision
            replaced = replaced or rose < 0 or (rose == 0 and seen.digest not in (None, digest))
        if replaced:
            # No model to number, or one that cannot be recorded yet: every use tries again, and
            # ``_commit`` writes over neither.
            last = max(record.model_revision, 0 if seen is None else seen.revision)
            last_seen = replace(record, model_revision=last)
            taken = self._next(folder, last_seen, digest) if self._usable(folder) else None
            if taken is None:
                return record
            record = taken
        if replaced or (seen is not None and record.model_revision > seen.revision):
            self.events.model_written(record.id, record.model_revision, None)
        self._seen[record.id] = _Seen(record.model_revision, digest, mark if settled else None)
        return record

    def replayed(self, pid: str, revision: int) -> None:
        """A save of ``pid`` that a use of its folder finished (#71): its listeners are told of
        it here, by no known client, and not again as a change of the file."""
        seen = self._seen.get(pid)
        if seen is not None:
            self._seen[pid] = replace(seen, revision=revision, digest=None, mark=None)
        self.events.model_written(pid, revision, None)

    @classmethod
    def _usable(cls, folder: Path) -> bool:
        """Whether ``folder``'s ``model.json`` is a model file that could be shown. Its issues
        are left to the use that shows them, which has one list for them (``issue_limit``)."""
        try:
            return admit(cls._parse(cls._raw(folder))) is None
        except (ServiceError, ValueError):
            return False

    def _next(self, folder: Path, record: ProjectRecord, digest: str) -> ProjectRecord | None:
        """The revision after ``record``'s, for a file changed outside; ``None`` when it cannot
        be written."""
        if record.model_revision >= MAX_WHOLE:
            return None
        changed = replace(record, model_revision=record.model_revision + 1, model_sha256=digest)
        try:
            write_json(folder / PROJECT_FILE, changed.document())
        except OSError:
            _log.warning("The change to %s could not be recorded.", folder, exc_info=True)
            return None
        return changed

    @staticmethod
    def _raw(folder: Path) -> bytes:
        """The bytes of ``folder``'s ``model.json``; E186 for one over the size limit, which
        is not read whole (``ithax.model.model_file``, #564)."""
        try:
            return read_model_file(folder / MODEL_FILE)
        except ModelFileTooLarge:
            raise _folder_error(
                f"The {MODEL_FILE} in '{folder}' is larger than {MAX_MODEL_BYTES // 2**20} "
                "MiB, the most a model file may hold, so it was not read; write a smaller "
                "model to replace it."
            ) from None
        except OSError:
            raise _folder_error(
                f"The {MODEL_FILE} in '{folder}' is missing or cannot be read."
            ) from None

    @staticmethod
    def _parse(raw: bytes) -> object:
        """``raw`` as JSON; ``ValueError`` when it is not, or when it writes a key twice in one
        object, which would leave out a value the file holds (#570)."""
        try:
            # The model file's own admission names the place of a value that read_json would
            # refuse outright (see ithax.strict_json; #99, P5).
            document = parse_json(raw.decode("utf-8-sig"), unique_keys=True)
        except (ValueError, RecursionError):
            raise ValueError("not a JSON model file") from None
        return document  # its depth is checked by ``admit``, with the other admission rules

    @classmethod
    def _stored(cls, folder: Path) -> _Stored:
        """The admitted ``model.json`` of ``folder``; E186 when it cannot be used."""
        raw = cls._raw(folder)
        try:
            document = cls._parse(raw)
        except ValueError:
            raise _folder_error(
                f"The {MODEL_FILE} in '{folder}' is not a JSON model file; write a whole "
                "model to replace it.",
                load_text(raw, engines=()).issues,
            ) from None
        refused = admit(document)
        if refused is not None:
            raise _folder_error(
                f"The {MODEL_FILE} in '{folder}' cannot be stored as it is; write a whole "
                "model to replace it.",
                [refused],
            )
        return _Stored(document, raw)

    def project_folder(self, pid: str) -> Path:
        """The folder of project ``pid``: 404 with E185 for an unknown project, 400 with
        E186 for one whose ``project.json`` cannot be read."""
        with self.settled(pid) as (folder, _record):
            return folder

    def read(self, pid: str) -> dict[str, Any]:
        """``{model, revision}`` of project ``pid``."""
        with self.settled(pid) as (folder, record):
            return {"model": self._stored(folder).document, "revision": record.model_revision}

    def model_file(self, pid: str) -> bytes:
        """The bytes of project ``pid``'s admitted ``model.json``, read while no write of it
        is under way, for a run to copy byte for byte (AKS-112); E186 when it cannot be
        used."""
        with self.settled(pid) as (folder, _record):
            return self._stored(folder).data

    def revision(self, pid: str) -> int:
        """The current revision of project ``pid``."""
        with self.settled(pid) as (_folder, record):
            return record.model_revision

    # --- validating ------------------------------------------------------------------

    def _load(self, pid: str, text: bytes | None, document: object = None) -> _Loaded:
        """Loads a model against the project's column index. The folder is settled in the
        same hold of the lock, since the meaning pass hashes the data files: a data import
        renames its file before its index, and must never be seen between the two
        (AKS-113; fifth review of PR #182)."""
        engines = installed_engines(self.adapters)
        with self.settled(pid) as (folder, _record):
            data = self.data_index(folder / "data")
            if text is not None:
                result = load_text(text, seed_source=_no_seed, data=data, engines=engines)
            else:
                result = load_document(document, seed_source=_no_seed, data=data, engines=engines)
            return _Loaded(result, by_text=not data.files)

    def _keep(self, pid: str, data: bytes, loaded: _Loaded) -> None:
        """Keeps the model just saved as ``data`` for the check that follows a save, which
        would load it again: a second for a plan of 100,000 decisions (#696). Only one model
        is kept, and only until it is taken. Not kept: a model of a project with imported
        files, which the loading reads, and one that loads with warnings, whose list the
        adapter's issues are still added to under one limit (#702)."""
        result = loaded.result
        plain = result.model is None or not result.issues
        self._kept = _Kept(pid, data, result) if loaded.by_text and plain else None

    def _taken(self, pid: str, raw: bytes) -> LoadResult | None:
        """The result kept for exactly the model file ``raw`` of ``pid``, which is then let go."""
        kept = self._kept
        if kept is None or kept.pid != pid:
            return None
        self._kept = None
        with self.settled(pid) as (folder, _record):
            same = kept.data == raw and not self.data_index(folder / "data").files
        return kept.result if same else None

    def validate(self, pid: str) -> dict[str, Any]:
        """``{revision, issues}`` of the saved model: when it is JSON, the admission gate
        first (its E100 alone when it fails), then the schema pass, the meaning pass and
        the adapter's ``validate`` when the first two find no error."""
        with self.settled(pid) as (folder, record):
            raw = self._raw(folder)
            loaded = self._taken(pid, raw)
            if loaded is None:
                with contextlib.suppress(ValueError):
                    refused = admit(self._parse(raw))
                    if refused is not None:
                        return {"revision": record.model_revision, "issues": [refused.as_dict()]}
            with issue_limit() as listed:  # one list: loading's issues and the adapter's
                # In the hold that read model.json, so the column index is of the same folder.
                result = loaded or self._load(pid, raw).result
                adapter = [] if result.model is None else self._adapter_issues(result.model)
                issues = listed((*result.issues, *adapter))
        return {"revision": record.model_revision, "issues": [issue.as_dict() for issue in issues]}

    def _adapter_issues(self, model: Model) -> list[Issue]:
        """The adapter's ``validate`` issues; for a chain, each member's, at its place under
        ``/models/<i>/model`` (review of PR #495: a chain has no adapter of its own)."""
        if model.chain is not None:
            return [
                issue.moved(pointer("models", index, "model") + issue.path)
                for index, member in enumerate(model.chain.members)
                for issue in self._adapter_issues(member.model)
            ]
        selection = select_adapter(model.domain, model.run.engine, self.adapters)
        # A model that loads has passed engine selection (E102); a chain's members too.
        assert selection.adapter is not None
        return selection.adapter.validate(model)

    # --- writing ---------------------------------------------------------------------

    def _check_revision(self, folder: Path, record: ProjectRecord, base: int | None) -> None:
        if base is None or base == record.model_revision:
            return
        raise ServiceError(
            409,
            CONFLICT,
            f"The model has changed since revision {base}: it is now at revision "
            f"{record.model_revision}, so nothing was applied.",
            extra={"model": self._stored(folder).document, "revision": record.model_revision},
        )

    def _commit(
        self,
        pid: str,
        folder: Path,
        record: ProjectRecord,
        data: bytes,
        client: str,
        *,
        over: bool = False,
        renames: Sequence[Rename] = (),
    ) -> int:
        """Save the admitted model bytes ``data`` as the next revision, and tell the listeners,
        with the ``renames`` it made. Unless ``over`` says
        the write is meant to replace whatever is there, the file is looked at once more just
        before the commit point, and a change by another program is kept (#811)."""
        revision = record.model_revision + 1
        if revision > MAX_WHOLE:
            raise _folder_error(
                f"The project in '{folder}' is at the largest revision the {PROJECT_FILE} may "
                "hold, so the model was not saved."
            )
        # The record was read by the strict reader, so it can be written back (PR #36).
        project_data = encode_json(
            replace(record, model_revision=revision, model_sha256=sha256(data)).document()
        )
        try:
            replace_in_order(
                [Planned(folder / MODEL_FILE, data), Planned(folder / PROJECT_FILE, project_data)],
                lambda: over or self._as_seen(pid, folder),
            )
        except Overtaken:
            raise self._overtaken(pid, folder) from None
        except CommitFailed as failed:
            if failed.pending:
                raise _folder_error(
                    f"The project folder '{folder}' could not be written to the end. The "
                    "save is recorded, and it is finished the next time the project is used."
                ) from None
            raise _folder_error(
                f"The project folder '{folder}' cannot be written, so the model was not saved."
            ) from None
        self._seen[pid] = _Seen(revision, sha256(data), None)
        self._passed[pid] = sha256(data)
        self.events.model_written(pid, revision, client, renames)
        return revision

    def _as_seen(self, pid: str, folder: Path) -> bool:
        """Whether ``model.json`` is still the file this hold of the project began with, or is
        missing, which holds nothing to keep."""
        seen = self._seen.get(pid)
        try:
            return seen is not None and sha256(read_model_file(folder / MODEL_FILE)) == seen.digest
        except FileNotFoundError:
            return True
        except (OSError, ModelFileTooLarge):
            return False

    def _overtaken(self, pid: str, folder: Path) -> ServiceError:
        """Why a save was not made over another program's change: E181 once the change is taken
        in, and E186 when it is no model or cannot be recorded."""
        _folder, record = self._record(pid)
        stored = self._stored(folder)
        if not self._as_seen(pid, folder):
            return _folder_error(
                f"Another program changed the {MODEL_FILE} in '{folder}', and the change could "
                f"not be recorded in {PROJECT_FILE}, so the model was not saved over it."
            )
        return ServiceError(
            409,
            CONFLICT,
            "Another program changed the model while this change was being saved: it is now at "
            f"revision {record.model_revision}, so nothing was applied.",
            extra={"model": stored.document, "revision": record.model_revision},
        )

    def rename(self, pid: str, name: str) -> None:
        """Give project ``pid`` the name ``name`` in its ``project.json`` (#97), in the hold
        of its writes, so a save's ``model_revision`` and the new name never overwrite each
        other; the model and its revision are unchanged."""
        with self.settled(pid) as (folder, record):
            try:
                write_json(folder / PROJECT_FILE, replace(record, name=name).document())
            except OSError:
                raise _folder_error(
                    f"The project folder '{folder}' cannot be written, so it was not renamed."
                ) from None

    def put(self, pid: str, body: bytes, base_revision: int | None, client: str) -> Written:
        """Save the model file ``body`` when it passes the schema pass and is admitted."""
        loaded = self._load(pid, body)
        schema = [issue for issue in loaded.result.issues if issue.code in SCHEMA_CODES]
        if schema:
            raise ServiceError(
                400,
                schema[0].code,
                "The model file does not pass the schema pass, so it was not saved.",
                schema,
            )
        model = self._parse(body)
        admitted = writable(model)
        if isinstance(admitted, Issue):
            raise ServiceError(
                400,
                admitted.code,
                "The model file does not pass the schema pass, so it was not saved.",
                [admitted],
            )
        with self.settled(pid) as (folder, record):
            self._check_revision(folder, record, base_revision)
            # Without a base revision, the write is meant to replace what is there.
            over = base_revision is None
            revision = self._commit(pid, folder, record, admitted, client, over=over)
        self._keep(pid, admitted, loaded)
        return Written(model, revision, loaded.result.issues)

    def _component_types(self, domain: object) -> dict[str, BlockType]:
        """The component types the installed adapters offer for ``domain``; where two
        adapters declare one type, the first by name."""
        types: dict[str, BlockType] = {}
        for name in sorted(self.adapters):
            capabilities = self.adapters[name].capabilities()
            if domain in capabilities.domains:
                for type_name, block in capabilities.component_types.items():
                    types.setdefault(type_name, block)
        return types

    def edit(self, pid: str, edits: object, base_revision: int | None, client: str) -> Written:
        """Apply the batch ``edits`` and save the result."""
        shape = check_edits(edits)
        if shape:
            raise malformed([*shape])
        assert isinstance(edits, list)
        with self.settled(pid) as (folder, record):
            self._check_revision(folder, record, base_revision)
            stored = self._stored(folder)
            current = stored.document
            # Most edits follow a save of this service, whose model is known to pass (#590).
            saved_here = self._passed.get(pid) == sha256(stored.data)
            schema = [] if saved_here else schema_pass(current)
            if schema:
                raise _folder_error(
                    f"The {MODEL_FILE} in '{folder}' does not pass the schema pass, so edits "
                    "cannot be applied to it; write a whole model to replace it.",
                    schema,
                )
            assert isinstance(current, dict)  # the schema requires an object
            outcome = apply_edits(current, edits, self._component_types(current["domain"]))
            if outcome.model is None:
                raise ServiceError(400, EDIT_REJECTED, outcome.issues[0].message, outcome.issues)
            fit_new_step(current, outcome.model, edits)
            admitted = writable(outcome.model)
            if isinstance(admitted, Issue):
                issue = Issue(
                    code=EDIT_REJECTED,
                    component=None,
                    path="/edits",
                    message="The edits would leave a model that cannot be stored: "
                    + admitted.message[0].lower()
                    + admitted.message[1:],
                    hint=admitted.hint,
                )
                raise ServiceError(400, EDIT_REJECTED, issue.message, [issue])
            revision = self._commit(
                pid, folder, record, admitted, client, renames=renames_of(edits)
            )
        loaded = self._load(pid, None, outcome.model)
        self._keep(pid, admitted, loaded)
        return Written(outcome.model, revision, loaded.result.issues)


def base_revision(text: str | None) -> int | None:
    """The ``base_revision`` query parameter of ``PUT .../model``: a whole number, or
    ``None`` when absent; anything else is 400 with E184."""
    if text is None:
        return None
    if _WHOLE.fullmatch(text) is None:
        raise malformed(
            [
                Issue(
                    code=MALFORMED,
                    component=None,
                    path="",
                    message=f"The query parameter 'base_revision' is '{text}', which is not "
                    "a whole number.",
                    hint="Send the revision the model was read at, such as ?base_revision=3.",
                )
            ]
        )
    return int(text)
