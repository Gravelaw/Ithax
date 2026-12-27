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

``open`` and ``take`` meet a project whose id is registered already, a copy, in one of the ways
of ``COPY_WAYS``: ``copy`` makes it a project of its own, with a new id and new ids for its
runs (``ithax.service.project_copy``); ``replace`` puts it in the place of the registered one,
whose folder is kept.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import logging
import os
import re
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ithax.files import atomic_write, move, remove_tree
from ithax.model.domain import domains
from ithax.model.issues import Issue
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model_file import too_large_to_write
from ithax.service.commit import FILE_ERRORS, RECORD, CommitFailed, replay
from ithax.service.errors import NOT_FOUND, PROJECT_FOLDER, ServiceError
from ithax.service.paths import canonical, same_folder
from ithax.service.project_copy import renew_runs
from ithax.strict_json import MAX_WHOLE, encode_json, read_json_file, whole_in

__all__ = [
    "COPY_WAYS",
    "LAYOUT_VERSION",
    "MODEL_FILE",
    "NOTES_FILE",
    "NOTE_FIELDS",
    "PROJECTS_FILE",
    "PROJECT_FILE",
    "ProjectRecord",
    "ProjectRegistry",
    "default_model",
    "encode_json",
    "project_record",
    "read_project",
    "sha256",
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
    try:
        return project_record(read_json_file(folder / PROJECT_FILE, MAX_RECORD_BYTES))
    except (OSError, ValueError):  # also a file that could not be written back (PR #36)
        return None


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
    return ProjectRecord(
        **{key: loaded[key] for key in _FIELDS}, model_sha256=digest if known else None
    )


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
    for field in ("opened", "template"):
        if isinstance(note.get(field), str):
            kept[field] = note[field]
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

    # --- projects.json --------------------------------------------------------------

    @property
    def _file(self) -> Path:
        return self.config_dir / PROJECTS_FILE

    def _load(self) -> dict[str, str]:
        try:
            loaded = read_json_file(self._file)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            loaded = None
        if isinstance(loaded, dict) and all(
            isinstance(key, str) and isinstance(value, str) for key, value in loaded.items()
        ):
            return loaded
        # Kept aside, not overwritten: the registrations may be recovered by hand.
        aside = self._file.with_name(PROJECTS_FILE + ".unreadable")
        with contextlib.suppress(OSError):
            # A move of the file as it is, not a write: nothing to flush.
            move(self._file, aside)
        _log.warning("%s cannot be read; it is kept as %s.", self._file, aside)
        return {}

    def _save(self, projects: dict[str, str]) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        write_json(self._file, projects)

    def _notes(self) -> dict[str, dict[str, Any]]:
        """``project-notes.json``: each project's notes; a file that cannot be read is
        taken as none, since the notes are a convenience the next write replaces."""
        try:
            loaded = read_json_file(self.config_dir / NOTES_FILE)
        except (OSError, ValueError):
            return {}
        if not isinstance(loaded, dict):
            return {}
        return {pid: _usable(note) for pid, note in loaded.items() if isinstance(note, dict)}

    def _save_notes(self, notes: dict[str, dict[str, Any]]) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        write_json(self.config_dir / NOTES_FILE, notes)

    def _settle(self, folder: Path) -> Path:
        """``folder``, with a recorded save there finished (module docstring); E186 when
        one cannot be. A model save finished here is told to ``on_replayed`` with the
        project's id and new revision, so its listeners hear of it (third review of PR
        #182). E186 too when its files would be written elsewhere (``_keeps_inside``)."""
        _keeps_inside(folder)
        try:
            finished = replay(folder)
            replay(folder / "data")
        except CommitFailed:
            raise _folder_error(
                f"The project folder '{folder}' holds a save that could not be finished, so "
                "the project cannot be used until it can be written. If the folder was "
                f"changed by hand, remove '{RECORD}' from it."
            ) from None
        if finished:
            record = read_project(folder)
            if record is not None:
                self._on_replayed(record.id, record.model_revision)
        return folder

    def _settled(self, folder: Path) -> ProjectRecord | None:
        """``folder``'s record, read once a recorded save there is finished; ``None``
        when it cannot be read or the save cannot be finished (a listing's not available)."""
        try:
            return read_project(self._settle(folder))
        except ServiceError:
            return None

    # --- reading --------------------------------------------------------------------

    @staticmethod
    def view(
        pid: str,
        folder: Path,
        record: ProjectRecord | None,
        note: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """A project as the API shows it; ``record`` ``None`` for one that cannot be
        read, which is ``available`` ``false``. ``note`` gives ``opened``, ``template`` and
        ``lesson_step``, each ``null`` when unknown (#97); ``edited`` is ``edited_at`` once
        the model has been saved since the project was made, else ``null`` (#265)."""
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
            }
        # Revision 0 is the model as the project was made: not yet edited (review of #520).
        edited = edited_at(folder) if record.model_revision > 0 else None
        return {
            **record.listed(),
            "path": str(folder),
            "available": True,
            **noted,
            "edited": edited,
        }

    def entries(self) -> list[dict[str, Any]]:
        """Every registered project, in the order registered."""
        with self._lock:
            projects = self._load()
            notes = self._notes()
        return [
            self.view(pid, Path(path), self._settled(Path(path)), notes.get(pid))
            for pid, path in projects.items()
        ]

    def entry(self, pid: str) -> dict[str, Any]:
        """Project ``pid`` as ``entries`` lists it; 404 with E185 when no project has it."""
        folder = self.folder(pid)
        with self._lock:
            note = self._notes().get(pid)
        return self.view(pid, folder, self._settled(folder), note)

    # --- notes and removing (#97) --------------------------------------------------

    def note(self, pid: str, changes: Mapping[str, Any]) -> None:
        """Set project ``pid``'s notes: ``opened`` ``True`` stamps now, and each other field
        given takes its value; 404 with E185 when no project has the id."""
        with self._lock:
            if pid not in self._load():
                raise ServiceError(404, NOT_FOUND, f"There is no project '{pid}'.")
            notes = self._notes()
            note = dict(notes.get(pid, {}))
            for field, value in changes.items():
                note[field] = utc_now() if field == "opened" else value
            notes[pid] = note
            self._save_notes(notes)

    def remove(self, pid: str) -> dict[str, Any]:
        """Take project ``pid`` off the list, with its notes; its folder is kept, so
        ``open`` registers it again. 404 with E185 when no project has the id."""
        with self._lock:
            projects = self._load()
            path = projects.pop(pid, None)
            if path is None:
                raise ServiceError(404, NOT_FOUND, f"There is no project '{pid}'.")
            self._save(projects)
            notes = self._notes()
            if notes.pop(pid, None) is not None:
                self._save_notes(notes)
        return {"id": pid, "path": path}

    def folder(self, pid: str) -> Path:
        """The folder of project ``pid``; 404 with E185 when no project has that id."""
        with self._lock:
            path = self._load().get(pid)
        if path is None:
            raise ServiceError(404, NOT_FOUND, f"There is no project '{pid}'.")
        return self._settle(Path(path))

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
        pid = self._new_id()
        folder = self.data_dir / "projects" / pid if path is None else canonical(path)
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            raise _folder_error(
                f"'{folder}' is not an empty folder, so a project cannot be created there."
            )
        data = encode_json(default_model(name, domain) if model is None else model)
        too_large = too_large_to_write(data)
        if too_large is not None:
            raise ServiceError(400, too_large.code, too_large.message, [too_large])
        record = ProjectRecord(pid, name, utc_now(), LAYOUT_VERSION, 0, sha256(data))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "data").mkdir()
            (folder / "runs").mkdir()
            atomic_write(folder / MODEL_FILE, data)
            write_json(folder / PROJECT_FILE, asdict(record))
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
                notes = self._notes()
                notes[pid] = note
                self._save_notes(notes)
        return self.view(pid, folder, record, note)

    def record_at(self, path: Path) -> ProjectRecord:
        """The record of the project folder ``path`` (canonical); 404 with E185 when there is
        no such folder, E186 when it is not a project's."""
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
        other = None if known is None else read_project(Path(known))
        return known if other is not None and other.id == pid else None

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
            write_json(folder / PROJECT_FILE, asdict(own))
        except OSError:
            _log.warning("Making %s a separate copy failed.", folder, exc_info=True)
            raise _folder_error(
                f"The project folder '{folder}' cannot be written, so it was not made a "
                "separate copy."
            ) from None
        return own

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
        if known is not None and same_folder(Path(known), path):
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
