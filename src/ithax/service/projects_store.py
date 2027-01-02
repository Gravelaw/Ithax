"""Project folders and the project registry (spec 3 "Project folder" and "Endpoints").

A project folder holds ``project.json`` ``{id, name, created, layout_version,
model_revision}``, ``model.json``, ``data/`` and ``runs/`` (``index.sqlite`` is made with
the first run, AKS-112). The service keeps ``projects.json`` in its configuration folder,
an object mapping each project id to its folder's absolute path, in the order the
projects were registered.

``ProjectRegistry`` creates, opens, lists and finds projects; it refuses with
``ServiceError`` (E184, E185, E186) and never with exception text. It is safe to call from
several threads (FastAPI runs plain routes in a thread pool).

Each time a project folder is used (listed, found or opened), the store first finishes a
save that a stopped process, or a failed rename, left recorded there, in the folder and in
its ``data/`` (``ithax.service.commit.replay``; #71). A save this process is making there
at that moment is left to finish itself. A recorded save that cannot be finished refuses
the project with E186, and the next use tries again; a listing shows such a project as not
available.

A project folder may come from anyone, so one whose ``data`` or ``runs`` leads out of it by a
link is refused with E186 at every use (#825): the service writes there.

A project that a later Ithax saved in a layout above ``LAYOUT_VERSION`` is refused with E186 at
every use, before anything is written there (#815); a field of ``project.json`` that this one does
not know is kept at every save.

``open`` and ``take`` meet a project whose id is registered already, a copy, in one of the ways
of ``COPY_WAYS``: ``copy`` makes it a project of its own, with a new id and new ids for its
runs (``ithax.service.project_copy``); ``replace`` puts it in the place of the registered one,
whose folder is kept.

A project's folder is asked whether it answers before it is read
(``ithax.service.folder_checks``; #844), and a
fault in one project is that project's own: the list says it in ``problem``, one of
``PROBLEMS`` (#1028). ``projects.json`` that cannot be read just now refuses the request and is
left as it is; one whose content is damaged is kept aside, and the list is made again from
what can still be read of it and the projects under the data folder.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import itertools
import logging
import os
import re
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ithax.files import atomic_write, move, remove_tree
from ithax.model.domain import domains
from ithax.model.issues import Issue
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model_file import model_bytes
from ithax.service.commit import FILE_ERRORS, RECORD, CommitFailed, NotOurs, replay
from ithax.service.errors import INTERNAL, NOT_FOUND, PROJECT_FOLDER, ServiceError
from ithax.service.folder_checks import FolderChecks, FolderSilent
from ithax.service.paths import canonical, same_folder
from ithax.service.project_copy import renew_runs
from ithax.strict_json import (
    MAX_WHOLE,
    encode_json,
    is_unicode,
    json_text,
    read_json_file,
    whole_in,
)

__all__ = [
    "COPY_WAYS",
    "LAYOUT_VERSION",
    "MODEL_FILE",
    "NOTES_FILE",
    "NOTE_FIELDS",
    "PROBLEMS",
    "PROJECTS_FILE",
    "PROJECT_FILE",
    "ProjectRecord",
    "ProjectRegistry",
    "default_model",
    "encode_json",
    "is_newer",
    "project_record",
    "read_project",
    "sha256",
    "silent",
    "utc_now",
    "write_json",
]

_log = logging.getLogger(__name__)

PROJECT_FILE = "project.json"
#: The most ``project.json`` may hold to be read (proposed; it holds about 300 bytes).
MAX_RECORD_BYTES = 2**20
MODEL_FILE = "model.json"
PROJECTS_FILE = "projects.json"
#: What the interface keeps about each registered project (#97): when it was last opened,
#: the template it came from, and the step a lesson reached. In the configuration folder,
#: so the project folder keeps spec 3's layout.
NOTES_FILE = "project-notes.json"
#: The fields of a project's notes, each listed by ``GET /v1/projects`` (``null`` unknown).
NOTE_FIELDS = ("opened", "template", "lesson_step")

#: The version of the project folder layout of spec 3 "Project folder".
LAYOUT_VERSION = 1

_FIELDS = ("id", "name", "created", "layout_version", "model_revision")

#: What a copy of a registered project may be opened as (module docstring).
COPY_WAYS = ("copy", "replace")

#: What is wrong with a listed project: its folder does not answer, is not there, holds no
#: project that can be read, can be read and not written, or was saved by a later Ithax.
PROBLEMS = ("silent", "missing", "damaged", "read_only", "newer")

#: What the name of a folder starts with while a project is unpacked there (``arriving``).
ARRIVING = ".arriving-"

#: The folders of a project that the service writes in, which no link may lead elsewhere.
_WRITTEN = ("data", "runs")
_DIGEST = re.compile("[0-9a-f]{64}")


def utc_now() -> str:
    """The time now, ISO 8601 UTC to the millisecond, ending in ``Z``."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def edited_at(folder: Path) -> str | None:
    """When ``folder``'s model was last saved, as ``utc_now`` writes a time: the
    modification time of its ``model.json``, or ``None`` when it cannot be read (#265)."""
    try:
        stamp = (folder / MODEL_FILE).stat().st_mtime
    except OSError:
        return None
    return (
        datetime.fromtimestamp(stamp, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def default_model(name: str, domain: str) -> dict[str, Any]:
    """The model of a project created without a template (spec 3 "Endpoints" notes)."""
    model: dict[str, Any] = {"format_version": FORMAT_VERSION, "meta": {"name": name}}
    keys = domains()[domain].new_model if domain in domains() else _CHAIN
    # A copy: the caller owns the model it gets (review of #529).
    model.update({"domain": domain, **copy.deepcopy(dict(keys))})
    model["run"] = {"target": "local", "fidelity": "standard"}
    return model


#: A new chain file (spec 5 "Combining engines"), which is no domain of its own.
_CHAIN: Mapping[str, Any] = {"models": [], "links": []}


@dataclass(frozen=True)
class ProjectRecord:
    """The content of ``project.json``."""

    id: str
    name: str
    created: str
    layout_version: int
    model_revision: int
    #: The SHA-256 of the ``model.json`` that ``model_revision`` numbers (#811); ``None`` in a
    #: project not saved since the field was added.
    model_sha256: str | None = None
    #: What else the file holds, written back as it is (#815).
    rest: Mapping[str, Any] = field(default_factory=dict, hash=False)

    def document(self) -> dict[str, Any]:
        """The content of ``project.json`` that holds this record."""
        known = {key: getattr(self, key) for key in (*_FIELDS, "model_sha256")}
        return {**known, **self.rest}

    def listed(self) -> dict[str, Any]:
        """The fields the API shows; the digest is the service's own."""
        return {key: getattr(self, key) for key in _FIELDS}


def _is_uuid4(text: str) -> bool:
    try:
        parsed = uuid.UUID(text)
    except ValueError:
        return False
    return parsed.version == 4 and str(parsed) == text


def read_project(folder: Path) -> ProjectRecord | None:
    """The ``project.json`` of ``folder``, or ``None`` when it is missing, unreadable or
    does not hold the five fields with the right kinds (``id`` a UUID4 string,
    ``layout_version`` from 1 and ``model_revision`` from 0, each at most ``MAX_WHOLE``); a
    ``model_sha256`` that is not a digest is read as absent. A file the
    service could not write back (``ithax.strict_json.read_json``) cannot be read."""
    return project_record(_content(folder / PROJECT_FILE))


def _content(file: Path) -> object:
    """What ``file``, a ``project.json``, holds; ``None`` when it cannot be read."""
    try:
        return read_json_file(file, MAX_RECORD_BYTES)
    except (OSError, ValueError):  # also a file that could not be written back (PR #36)
        return None


def is_newer(loaded: object) -> bool:
    """Whether the content of a ``project.json`` is of a later layout than this Ithax knows,
    whatever else such a layout changes (#815)."""
    return isinstance(loaded, dict) and (
        whole_in(loaded.get("layout_version"), LAYOUT_VERSION + 1, MAX_WHOLE) is not None
    )


def project_record(loaded: object) -> ProjectRecord | None:
    """The record that the content of a ``project.json`` holds, as ``read_project`` reads it."""
    if not isinstance(loaded, dict) or not all(key in loaded for key in _FIELDS):
        return None
    texts = all(isinstance(loaded[key], str) for key in ("id", "name", "created"))
    # Typed and bounded (review of PR #36): a revision from 0, a layout from 1, each at
    # most MAX_WHOLE.
    whole = (
        whole_in(loaded["layout_version"], 1, MAX_WHOLE) is not None
        and whole_in(loaded["model_revision"], 0, MAX_WHOLE) is not None
    )
    if not (texts and whole and _is_uuid4(loaded["id"])):
        return None
    digest = loaded.get("model_sha256")
    known = isinstance(digest, str) and _DIGEST.fullmatch(digest) is not None
    rest = {key: loaded[key] for key in loaded if key not in (*_FIELDS, "model_sha256")}
    try:
        encode_json(rest, MAX_RECORD_BYTES // 2)
    except ValueError:  # with its indents, the file written back could be over the limit
        return None
    return ProjectRecord(
        **{key: loaded[key] for key in _FIELDS}, model_sha256=digest if known else None, rest=rest
    )


def _named(folder: Path) -> tuple[str, str] | None:
    """The id and the time of creation of the project in ``folder``; of one that a later Ithax
    saved too, whose time may be empty (#815)."""
    content = _content(folder / PROJECT_FILE)
    record = project_record(content)
    if record is not None:
        return record.id, record.created
    if not (isinstance(content, dict) and is_newer(content)):
        return None
    pid, created = content.get("id"), content.get("created")
    if not (isinstance(pid, str) and _is_uuid4(pid)):
        return None
    return pid, created if isinstance(created, str) else ""


def sha256(data: bytes) -> str:
    """The digest ``project.json`` keeps of a ``model.json`` holding ``data``."""
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    """Write ``value`` as ``encode_json`` gives it, with ``ithax.files.atomic_write``, so a
    reader never sees half a file. Nothing is written when ``value`` cannot be encoded
    (``ValueError``); an ``OSError`` is raised, with no temporary file left behind."""
    atomic_write(path, encode_json(value))


def _folder_error(message: str) -> ServiceError:
    return ServiceError(400, PROJECT_FOLDER, message)


class NewerProject(ServiceError):
    """The E186 answer to a use of the project in ``folder`` that a later Ithax saved (#815)."""

    def __init__(self, folder: Path) -> None:
        super().__init__(
            400,
            PROJECT_FOLDER,
            f"The project in '{folder}' was saved by a newer version of Ithax, in a form that "
            "this one does not know, so it cannot be used here. Update Ithax to open it.",
        )


def _is_ours(files: Mapping[str, Path]) -> bool:
    """Whether the save of ``files`` is not a later Ithax's, whose layout it may begin."""
    file = files.get(PROJECT_FILE)
    if file is None:
        return True
    try:
        return not is_newer(read_json_file(file, MAX_RECORD_BYTES))
    except (FileNotFoundError, ValueError):  # in its place already, or nobody's
        return True


def silent(folder: Path) -> ServiceError:
    """The E186 answer to a use of a project whose folder does not answer (#844)."""
    return _folder_error(
        f"The project folder '{folder}' does not answer, so the project cannot be used now. If "
        "it is on a network drive or a removable disk, connect it again."
    )


def _no_list() -> ServiceError:
    return ServiceError(
        503,
        INTERNAL,
        "The list of projects cannot be read just now. Nothing is lost; try again.",
    )


def _is_a_copy(name: str, known: str) -> ServiceError:
    """The E186 answer to a copy opened without saying as what, at the field ``as``."""
    message = (
        f"{name} has the same id as the project open in '{known}', so it is a copy: open it as "
        "a separate copy, or in the place of that one."
    )
    hint = "Send 'as': 'copy' for a separate copy, or 'as': 'replace' to replace the other."
    issue = Issue(code=PROJECT_FOLDER, component=None, path="/as", message=message, hint=hint)
    return ServiceError(400, PROJECT_FOLDER, message, [issue])


def _keeps_inside(folder: Path) -> None:
    """E186 when a folder that the service writes in leads out of the project ``folder``, or
    is there without being a folder: a file, or a link that leads nowhere or round in a
    circle, which Python 3.12 cannot follow and later versions take as it is."""
    for name in _WRITTEN:
        try:
            inside = canonical(folder / name).is_relative_to(canonical(folder))
            usable = (folder / name).is_dir() or not os.path.lexists(folder / name)
        except FILE_ERRORS:
            inside = usable = False
        if not usable:
            raise _folder_error(
                f"The folder '{name}' in the project folder '{folder}' cannot be read as a "
                "folder, so the project cannot be used."
            )
        if not inside:
            raise _folder_error(
                f"The folder '{name}' in the project folder '{folder}' is a link to another "
                "place, so the project cannot be used: its files must be inside it. Put the "
                f"files in the place of the link '{name}'."
            )


def _usable(note: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of a stored note that hold what they should: ``opened`` and ``template``
    text, ``lesson_step`` a whole number from 0; anything else is left out (unknown)."""
    kept: dict[str, Any] = {}
    for key in ("opened", "template"):
        if isinstance(note.get(key), str):
            kept[key] = note[key]
    step = whole_in(note.get("lesson_step"), 0, MAX_WHOLE)
    if step is not None:
        kept["lesson_step"] = step
    return kept


class ProjectRegistry:
    """The projects the service knows, kept in ``projects.json`` in ``config_dir``;
    projects without a ``path`` are created under ``<data_dir>/projects/<id>/``."""

    def __init__(
        self,
        config_dir: Path,
        data_dir: Path,
        new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
        on_replayed: Callable[[str, int], None] = lambda pid, revision: None,
    ) -> None:
        # Canonical, so that the paths in projects.json do not depend on the working
        # directory or on an alias (review of PR #34).
        self.config_dir = canonical(config_dir)
        self.data_dir = canonical(data_dir)
        self._new_id = new_id
        self._on_replayed = on_replayed
        self._lock = threading.Lock()
        self.checks = FolderChecks()

    # --- projects.json --------------------------------------------------------------

    @property
    def _file(self) -> Path:
        return self.config_dir / PROJECTS_FILE

    def _load(self) -> dict[str, str]:
        try:
            loaded = read_json_file(self._file)
        except FileNotFoundError:
            return {}
        except OSError:
            # Not damaged: moving it aside would lose the list to a passing fault (#1028).
            _log.warning("%s cannot be read now.", self._file, exc_info=True)
            raise _no_list() from None
        except ValueError:
            loaded = None
        held = loaded if isinstance(loaded, dict) else {}
        kept = {pid: path for pid, path in held.items() if isinstance(path, str)}
        if isinstance(loaded, dict) and len(kept) == len(held):
            return kept
        # Kept aside, not overwritten: the registrations may be recovered by hand.
        text = self._kept_aside(self._file)
        if text is None:
            raise _no_list()
        found = self._under_data(text)
        if held:  # the others were taken off the list, or are elsewhere
            found = {pid: path for pid, path in found.items() if pid in held}
        found = {**found, **kept}
        with contextlib.suppress(OSError):  # the damaged file is still there for the next try
            self._save(found)
        return found

    @staticmethod
    def _kept_aside(file: Path) -> bytes | None:
        """The bytes of ``file``, whose content is damaged, once a copy of it is beside it, under
        a name that no other copy has; ``None`` when that cannot be, and ``file`` may not be
        written over (#1028). ``file`` stays until the next write replaces it."""
        try:
            data = file.read_bytes()
            for n in itertools.count(1):  # bound: the copies that are there
                copied = file.with_name(f"{file.name}.unreadable{'' if n == 1 else f'-{n}'}")
                if not os.path.lexists(copied):
                    atomic_write(copied, data)
                    _log.warning("%s cannot be read; it is kept as %s.", file, copied)
                    break
                if copied.is_file() and copied.read_bytes() == data:
                    break
        except OSError:
            _log.warning("%s is damaged and cannot be kept aside.", file, exc_info=True)
            return None
        return data

    def _under_data(self, damaged: bytes) -> dict[str, str]:
        """The projects in the folders of the data folder, oldest first: what is left of the
        list when ``projects.json`` is ``damaged``. Of two folders with one id, a project and
        the one that it replaced, the one that the damaged text still names, or else the one
        changed last."""
        text = damaged.decode("utf-8", "replace")
        found: list[tuple[str, bool, int, str, Path]] = []
        with contextlib.suppress(OSError):
            for folder in (self.data_dir / "projects").iterdir():
                if not is_unicode(str(folder)):  # projects.json cannot hold its name
                    _log.warning("%r is left out: its name is not valid Unicode.", str(folder))
                    continue
                named = None if folder.name.startswith(ARRIVING) else _named(folder)
                if named is not None:
                    pid, created = named
                    is_named = json_text(str(folder)) in text
                    # Not a file's own time, which an import sets to the zip's.
                    changed = folder.stat().st_ctime_ns
                    found.append((created, is_named, changed, pid, folder))
        found.sort(key=lambda item: item[:3])
        return {pid: str(folder) for _, _, _, pid, folder in found}

    def _save(self, projects: dict[str, str]) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        write_json(self._file, projects)

    def _read_notes(self) -> dict[str, Any]:
        """The content of ``project-notes.json``, with what this version does not know;
        ``OSError`` when it cannot be read now, ``ValueError`` when it is damaged."""
        try:
            loaded = read_json_file(self.config_dir / NOTES_FILE)
        except FileNotFoundError:
            return {}
        if not isinstance(loaded, dict):
            raise ValueError("not a project's notes")
        return loaded

    def _notes(self) -> dict[str, dict[str, Any]]:
        """Each project's notes, to show; none while they cannot be read, since they are a
        convenience."""
        try:
            notes = self._read_notes()
        except (OSError, ValueError):
            return {}
        return {pid: _usable(note) for pid, note in notes.items() if isinstance(note, dict)}

    def _change_notes(self, pid: str, change: Mapping[str, Any] | None) -> None:
        """``change`` made to project ``pid``'s notes, or its notes dropped (``None``). What
        cannot be read now is never written over, and a damaged file is kept aside (#1028)."""
        file = self.config_dir / NOTES_FILE
        try:
            notes = self._read_notes()
        except OSError:
            _log.warning("The projects' notes cannot be read now.", exc_info=True)
            return
        except ValueError:
            if self._kept_aside(file) is None:
                return
            notes = {}
        held = notes.pop(pid, None)
        if change is not None:
            notes[pid] = {**(held if isinstance(held, dict) else {}), **change}
        elif held is None:
            return
        self.config_dir.mkdir(parents=True, exist_ok=True)
        write_json(file, notes)

    def _settle(self, folder: Path) -> Path:
        """``folder``, with a recorded save there finished (module docstring); E186 when
        one cannot be. A model save finished here is told to ``on_replayed`` with the
        project's id and new revision, so its listeners hear of it (third review of PR
        #182). E186 too when its files would be written elsewhere (``_keeps_inside``)."""
        _keeps_inside(folder)
        if is_newer(_content(folder / PROJECT_FILE)):
            raise NewerProject(folder)
        try:
            finished = replay(folder, _is_ours)
            replay(folder / "data")
        except NotOurs:  # the save that makes it a later Ithax's is for that one to finish
            raise NewerProject(folder) from None
        except CommitFailed:
            raise _folder_error(
                f"The project folder '{folder}' holds a save that could not be finished, so "
                "the project cannot be used until it can be written. If the folder was "
                f"changed by hand, remove '{RECORD}' from it."
            ) from None
        if finished:
            if is_newer(_content(folder / PROJECT_FILE)):
                raise NewerProject(folder)
            record = read_project(folder)
            if record is not None:
                self._on_replayed(record.id, record.model_revision)
        return folder

    # --- reading --------------------------------------------------------------------

    @staticmethod
    def view(
        pid: str,
        folder: Path,
        record: ProjectRecord | None,
        note: Mapping[str, Any] | None = None,
        problem: str | None = None,
    ) -> dict[str, Any]:
        """A project as the API shows it; ``record`` ``None`` for one that cannot be
        read, which is ``available`` ``false``. ``note`` gives ``opened``, ``template`` and
        ``lesson_step``, each ``null`` when unknown (#97); ``edited`` is ``edited_at`` once
        the model has been saved since the project was made, else ``null`` (#265); ``problem``
        is one of ``PROBLEMS``, or ``null`` (#1028)."""
        noted = {field: (note or {}).get(field) for field in NOTE_FIELDS}
        if record is None or record.id != pid:
            empty: dict[str, Any] = dict.fromkeys(_FIELDS)
            return {
                **empty,
                "id": pid,
                "path": str(folder),
                "available": False,
                **noted,
                "edited": None,
                "problem": problem or "damaged",
            }
        # Revision 0 is the model as the project was made: not yet edited (review of #520).
        edited = edited_at(folder) if record.model_revision > 0 else None
        return {
            **record.listed(),
            "path": str(folder),
            "available": True,
            **noted,
            "edited": edited,
            "problem": problem,
        }

    def _look(self, pid: str, folder: Path, note: Mapping[str, Any] | None) -> dict[str, Any]:
        """Project ``pid`` as the list shows it, read from its folder, which answers."""
        try:
            there = folder.is_dir()
        except OSError:
            there = True  # there, and closed to this user
        if not there:
            return self.view(pid, folder, None, note, "missing")
        problem = None if os.access(folder, os.W_OK) else "read_only"
        try:
            record = read_project(self._settle(folder))
        except NewerProject:
            return self.view(pid, folder, None, note, "newer")
        except ServiceError:
            record = None
        return self.view(pid, folder, record, note, problem if record else None)

    def entries(self) -> list[dict[str, Any]]:
        """Every registered project, in the order registered."""
        with self._lock:
            projects = self._load()
            notes = self._notes()
        silent_ones = self.checks.silent([Path(path) for path in projects.values()])
        return [
            self.view(pid, folder, None, notes.get(pid), "silent")
            if (folder := Path(path)) in silent_ones
            else self._look(pid, folder, notes.get(pid))
            for pid, path in projects.items()
        ]

    def entry(self, pid: str) -> dict[str, Any]:
        """Project ``pid`` as ``entries`` lists it; 404 with E185 when no project has it."""
        folder = self.answering(pid)
        with self._lock:
            note = self._notes().get(pid)
        return self._look(pid, folder, note)

    def ask(self, folder: Path) -> None:
        """E186 when ``folder`` does not answer (#844)."""
        try:
            self.checks.ask(folder)
        except FolderSilent:
            raise silent(folder) from None

    # --- notes and removing (#97) --------------------------------------------------

    def note(self, pid: str, changes: Mapping[str, Any]) -> None:
        """Set project ``pid``'s notes: ``opened`` ``True`` stamps now, and each other field
        given takes its value; 404 with E185 when no project has the id."""
        with self._lock:
            if pid not in self._load():
                raise ServiceError(404, NOT_FOUND, f"There is no project '{pid}'.")
            stamped = {key: utc_now() if key == "opened" else to for key, to in changes.items()}
            self._change_notes(pid, stamped)

    def remove(self, pid: str) -> dict[str, Any]:
        """Take project ``pid`` off the list, with its notes; its folder is kept, so
        ``open`` registers it again. 404 with E185 when no project has the id."""
        with self._lock:
            projects = self._load()
            path = projects.pop(pid, None)
            if path is None:
                raise ServiceError(404, NOT_FOUND, f"There is no project '{pid}'.")
            self._save(projects)
            self._change_notes(pid, None)
        return {"id": pid, "path": path}

    def registered(self, pid: str) -> Path:
        """The folder that project ``pid`` is listed at, not looked at; 404 with E185 when no
        project has that id."""
        with self._lock:
            path = self._load().get(pid)
        if path is None:
            raise ServiceError(404, NOT_FOUND, f"There is no project '{pid}'.")
        return Path(path)

    def folder(self, pid: str) -> Path:
        """The folder of project ``pid``, a save recorded there finished; 404 with E185 when no
        project has that id, E186 when the folder cannot be used or does not answer."""
        return self._settle(self.answering(pid))

    def answering(self, pid: str) -> Path:
        """The folder that project ``pid`` is listed at, which answers: E186 when it does not.
        Asked before the project's write lock is waited for too, which a use that such a
        folder holds up may hold."""
        folder = self.registered(pid)
        self.ask(folder)
        return folder

    # --- creating and opening ------------------------------------------------------

    def create(
        self,
        name: str,
        domain: str,
        path: Path | None,
        model: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a project named ``name`` in ``path`` (absolute; missing or empty) or
        under the data folder, and register it. Its model is ``model`` (a template's,
        AKS-122) or, when ``None``, the default model of ``domain``; E100 when its file
        would be over the size limit (#564), before the folder is made."""
        with self._lock:
            self._load()  # no folder is made while the list cannot take it
        pid = self._new_id()
        folder = self.data_dir / "projects" / pid if path is None else canonical(path)
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            raise _folder_error(
                f"'{folder}' is not an empty folder, so a project cannot be created there."
            )
        data = model_bytes(default_model(name, domain) if model is None else model)
        if isinstance(data, Issue):
            raise ServiceError(400, data.code, data.message, [data])
        record = ProjectRecord(pid, name, utc_now(), LAYOUT_VERSION, 0, sha256(data))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "data").mkdir()
            (folder / "runs").mkdir()
            atomic_write(folder / MODEL_FILE, data)
            write_json(folder / PROJECT_FILE, record.document())
        except OSError:
            _log.warning("Creating the project folder %s failed.", folder, exc_info=True)
            raise _folder_error(f"The project folder '{folder}' cannot be written.") from None
        template = None if model is None else model.get("meta", {}).get("template")
        note = {"template": template} if isinstance(template, str) else None
        with self._lock:
            projects = self._load()
            projects[pid] = str(folder)
            self._save(projects)
            if note is not None:
                self._change_notes(pid, note)
        return self.view(pid, folder, record, note)

    def record_at(self, path: Path) -> ProjectRecord:
        """The record of the project folder ``path`` (canonical); 404 with E185 when there is
        no such folder, E186 when it is not a project's, or does not answer."""
        self.ask(path)
        if not path.is_dir():
            raise ServiceError(404, NOT_FOUND, f"There is no folder '{path}'.")
        record = read_project(self._settle(path))
        if record is None:
            raise _folder_error(
                f"'{path}' is not a project folder: its {PROJECT_FILE} is missing or "
                "does not hold id, name, created, layout_version and model_revision."
            )
        return record

    def _original(self, pid: str) -> str | None:
        """The registered folder that still holds project ``pid``, if there is one."""
        with self._lock:
            known = self._load().get(pid)
        if known is None:
            return None
        folder = Path(known)
        if self.checks.silent([folder]):  # it may still hold it, so the user is asked
            return known
        other = _named(folder)
        return known if other is not None and other[0] == pid else None

    def _is_at(self, known: str, path: Path) -> bool:
        """Whether the registered folder ``known`` is ``path``, which answers; one that does not
        is another."""
        folder = Path(known)
        return folder == path or (not self.checks.silent([folder]) and same_folder(folder, path))

    def _registered(self, record: ProjectRecord, path: Path) -> dict[str, Any]:
        """Registers ``path`` as the folder of ``record``'s project, and returns it."""
        with self._lock:
            projects = self._load()
            projects[record.id] = str(path)
            self._save(projects)
            note = self._notes().get(record.id)
        return self.view(record.id, path, record, note)

    def _separate(self, folder: Path, record: ProjectRecord) -> ProjectRecord:
        """``record``'s copy in ``folder`` made a project of its own (module docstring)."""
        name = record.name if self._original(record.id) is None else f"{record.name} (copy)"
        own = replace(record, id=self._new_id(), name=name, created=utc_now())
        try:
            renew_runs(folder, own.id)
            write_json(folder / PROJECT_FILE, own.document())
        except OSError:
            _log.warning("Making %s a separate copy failed.", folder, exc_info=True)
            raise _folder_error(
                f"The project folder '{folder}' cannot be written, so it was not made a "
                "separate copy."
            ) from None
        return own

    def named(self, path: Path) -> Path:
        """``path`` made canonical, which follows its links; E186 when it does not answer."""
        self.ask(path)
        return canonical(path)

    def open(self, path: Path, way: str | None = None) -> dict[str, Any]:
        """Register the existing project folder ``path`` (absolute) and return it. A
        folder registered already, under any name for it, is returned unchanged; one
        holding a registered project's id while that project's folder still holds it is a
        copy, opened in ``way`` (module docstring) and refused without one (E186);
        otherwise the registration moves to ``path``."""
        path = canonical(path)
        record = self.record_at(path)
        with self._lock:
            known = self._load().get(record.id)
            note = self._notes().get(record.id)
        if known is not None and self._is_at(known, path):
            return self.view(record.id, Path(known), record, note)
        if way == "copy":
            return self._registered(self._separate(path, record), path)
        original = self._original(record.id)
        if way is None and original is not None:
            raise _is_a_copy(f"The project in '{path}'", original)
        return self._registered(record, path)

    def not_a_copy(self, record: ProjectRecord, way: str | None) -> None:
        """E186 when ``record``'s project, in a zip, is a copy and no ``way`` says as what."""
        original = self._original(record.id)
        if way is None and original is not None:
            raise _is_a_copy(f"The project '{record.name}' in the zip", original)

    @contextlib.contextmanager
    def arriving(self) -> Iterator[Path]:
        """An empty folder under the data folder for a project that is being written there
        (#825). What is still there at the end is removed; ``take`` moves it away."""
        folder = self.data_dir / "projects" / f"{ARRIVING}{uuid.uuid4()}"
        try:
            folder.mkdir(parents=True)
        except OSError:
            raise _folder_error(f"The project folder '{folder}' cannot be written.") from None
        try:
            yield folder
        finally:
            if folder.exists():
                remove_tree(folder)

    def clear_arriving(self) -> None:
        """Removes what a service that stopped while a project arrived left (on start, before
        any can arrive)."""
        for left in (self.data_dir / "projects").glob(f"{ARRIVING}*"):
            remove_tree(left)

    def take(self, record: ProjectRecord, arrived: Path, way: str | None = None) -> dict[str, Any]:
        """Registers ``record``'s project, whole in the folder ``arrived``, as ``open`` does,
        in a folder of its own beside it."""
        self.not_a_copy(record, way)
        if way == "copy":
            record = self._separate(arrived, record)
        with self._lock:
            folder = arrived.with_name(record.id)
            if folder.exists():  # of a project replaced, or taken off the list
                folder = arrived.with_name(self._new_id())
            try:
                move(arrived, folder)
            except OSError:
                raise _folder_error(f"The project folder '{folder}' cannot be written.") from None
        try:
            return self._registered(record, folder)
        except BaseException:
            remove_tree(folder)  # moved there by this call alone
            raise
