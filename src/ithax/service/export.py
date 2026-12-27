"""``GET /v1/projects/{pid}/export``: the project folder as a zip file (spec 3 "Endpoints",
the export note, and "Project folder"; AKS-138).

The zip holds every regular file of the project folder at its path relative to the folder,
names joined by ``/``, except:

- the run index (``index.sqlite``) and the files kept beside it (its SQLite journal, a
  rebuild in progress): a cache, rebuilt from ``runs/`` when the project is opened;
- anywhere in the folder, a temporary file of a write in progress or left behind by one
  that stopped, and the files named after it, such as SQLite's journal of a temporary
  database (``ithax.files.is_temporary``: ``.<hash>.<pid>.<thread>.tmp`` and
  ``.<hash>.<pid>.<thread>.tmp-<anything>``);
- under ``runs/``, everything but the folders of runs that have ended: a run's folder is
  included when the project's run index lists it and the run endpoints show it ``done``,
  ``failed`` or ``cancelled``, so no file a run is still writing is read;
- a link (symbolic link, Windows junction), which is never followed, anything whose real
  path lies outside the folder, and a name that is not valid Unicode (zip names are
  UTF-8);
- ``data/`` or ``runs/`` when the request leaves it out (``?data=false``, ``?runs=false``;
  #825): imported data may be about people, and a run keeps the columns it read.

The zip is written to a temporary file while the project's write lock is held
(``ModelStore.locked``), so no model write or data import meets half an export, and is then
sent from that file in parts of ``CHUNK`` bytes, never held whole in memory. The project's
folder is found as every project route finds it: 404 with E185 for an unknown project, 400
with E186 for one whose ``project.json`` cannot be read.
"""

from __future__ import annotations

import logging
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ithax.files import is_link, is_temporary
from ithax.model.data import INDEX_FILE as DATA_INDEX
from ithax.runs.index import INDEX_FILE, RUNS_FOLDER
from ithax.runs.snapshots import DATA_FOLDER
from ithax.runs.states import FINAL_STATES
from ithax.service.paths import canonical
from ithax.service.projects_store import MODEL_FILE, PROJECT_FILE
from ithax.service.state import ServiceState, service_state
from ithax.strict_json import is_unicode

__all__ = ["CHUNK", "archive_project", "contents", "parts", "router"]

router = APIRouter(prefix="/v1/projects")

State = Annotated[ServiceState, Depends(service_state)]

#: The most names that ``contents`` gives of each kind.
MAX_NAMED = 20
#: The size of each part of the zip sent.
CHUNK = 1 << 16

_log = logging.getLogger(__name__)


def _named(relative: Path) -> str | None:
    """The zip name of ``relative``: its parts joined by ``/``, or ``None`` when a part is
    not valid Unicode (a name read from the disk as ``surrogateescape``)."""
    name = "/".join(relative.parts)
    return name if is_unicode(name) else None


def _index_file(name: str) -> bool:
    """Whether a top-level file belongs to the run index: ``index.sqlite``, its journal,
    or a rebuild in progress."""
    return name.removeprefix(".").startswith(INDEX_FILE)


def _files(folder: Path, root: Path, ended: set[str]) -> Iterator[tuple[Path, str]]:
    """The files of ``folder`` (inside ``root``, the project folder) to put in the zip,
    with their zip names, in a stable order."""
    for entry in sorted(folder.iterdir(), key=lambda path: path.name):
        relative = entry.relative_to(root)
        name = _named(relative)
        if name is None:
            _log.warning("Left out of the export: a name that is not valid Unicode.")
            continue
        if is_link(entry) or not canonical(entry).is_relative_to(canonical(root)):
            continue
        top = len(relative.parts) == 1
        if entry.is_dir():
            if relative.parts[0] == RUNS_FOLDER and len(relative.parts) == 2:
                if entry.name not in ended:
                    continue
            yield from _files(entry, root, ended)
        elif entry.is_file():
            if is_temporary(entry.name) or (top and _index_file(entry.name)):
                continue  # a write in progress or left behind, or the run index's
            if relative.parts[0] == RUNS_FOLDER and len(relative.parts) == 2:
                continue  # a file directly in runs/ is not a run
            yield entry, name


def contents(state: ServiceState, pid: str) -> dict[str, Any]:
    """What the zip of project ``pid`` would hold besides its model, as ``_files`` finds it:
    the files of ``data/``, imported or put there by hand, the runs that have ended, and what
    else is in the folder, each named up to ``MAX_NAMED`` (#825)."""
    data: list[str] = []
    runs: set[str] = set()
    other: dict[str, None] = {}
    with state.models.settled(pid) as (root, _record):
        for _path, name in _files(root, root, _ended(state, pid)):
            top, _, rest = name.partition("/")
            if top == DATA_FOLDER and rest:
                if rest != DATA_INDEX:
                    data.append(rest)
            elif top == RUNS_FOLDER and rest:
                runs.add(rest.partition("/")[0])
            elif name not in (PROJECT_FILE, MODEL_FILE):
                other[top] = None
    return {"data": _named_first(data), "runs": len(runs), "other": _named_first(list(other))}


def _named_first(names: list[str]) -> dict[str, Any]:
    return {"count": len(names), "names": names[:MAX_NAMED]}


def _ended(state: ServiceState, pid: str) -> set[str]:
    return {run["run_id"] for run in state.runs.runs(pid) if run["state"] in FINAL_STATES}


def archive_project(
    state: ServiceState, pid: str, *, data: bool = True, runs: bool = True
) -> IO[bytes]:
    """The zip of project ``pid``'s folder, with its imported ``data`` and past ``runs`` or
    without, in a temporary file positioned at its start;
    the caller closes it."""
    left_out = {name for name, kept in ((DATA_FOLDER, data), (RUNS_FOLDER, runs)) if not kept}
    with state.models.settled(pid) as (root, _record):
        ended = _ended(state, pid)
        archive = tempfile.TemporaryFile()
        try:
            with zipfile.ZipFile(
                archive, "w", compression=zipfile.ZIP_DEFLATED, strict_timestamps=False
            ) as zipped:
                for path, name in _files(root, root, ended):
                    if name.partition("/")[0] not in left_out:
                        zipped.write(path, name)
        except BaseException:
            archive.close()
            raise
    archive.seek(0)
    return archive


def parts(archive: IO[bytes]) -> Iterator[bytes]:
    """``archive`` in parts of ``CHUNK`` bytes; closes it at the end."""
    with archive:
        while chunk := archive.read(CHUNK):
            yield chunk


@router.get("/{pid}/export/contents")
def export_contents(pid: str, state: State) -> dict[str, Any]:
    """What the project's zip would hold besides its model."""
    return contents(state, pid)


@router.get("/{pid}/export", response_model=None)
def export_project(
    pid: str, state: State, data: bool = True, runs: bool = True
) -> StreamingResponse:
    """The project folder as a zip file, without its imported data or its past runs when
    ``data`` or ``runs`` is false."""
    archive = archive_project(state, pid, data=data, runs=runs)
    return StreamingResponse(
        parts(archive),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{pid}.zip"'},
    )
