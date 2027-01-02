"""Opening a project from its zip file (``POST /v1/projects/import``; spec 3 "Endpoints", the
import note; #825).

The zip is what ``ithax.service.export`` writes, or a project folder zipped by hand, with its
files at the top or in one folder. It may come from anyone, so before anything is written:

- its bytes are at most ``MAX_ZIP_BYTES`` (the route counts them), its directory at most
  ``MAX_DIRECTORY_BYTES``, its files and folders at most ``MAX_FILES``, ``MAX_DEPTH`` deep,
  holding together, unpacked, at most ``MAX_UNPACKED_BYTES`` and no more than the disk has
  free;
- the manifests of its runs and its data index, which the service reads whole, the manifests at
  every start, hold together at most ``MAX_READ_WHOLE_BYTES``;
- each file's name is a plain path inside the project: no ``..``, no absolute path or drive,
  no backslash or control character, and none written twice;
- none is a link or encrypted, and each is stored or deflated, as the export writes them: the
  other methods can take memory at a size that the file chooses.

What a file says of its unpacked size is what is written of it, ``_CHUNK`` bytes at a time:
``zipfile`` stops there and checks its sum. The run index, writes in progress and a recorded save
are not unpacked: a project folder makes its own.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import stat
import time
import zipfile
import zlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Any

from ithax.files import free_space, is_temporary
from ithax.model.data import INDEX_FILE as DATA_INDEX
from ithax.model.issues import Issue
from ithax.runs.index import INDEX_FILE, RUNS_FOLDER
from ithax.runs.manifest import MANIFEST_FILE
from ithax.runs.snapshots import DATA_FOLDER
from ithax.service.commit import RECORD
from ithax.service.errors import PROJECT_FOLDER, ServiceError
from ithax.service.projects_store import (
    MAX_RECORD_BYTES,
    PROJECT_FILE,
    ProjectRecord,
    is_newer,
    project_record,
)
from ithax.strict_json import read_json

__all__ = [
    "MAX_DEPTH",
    "MAX_DIRECTORY_BYTES",
    "MAX_FILES",
    "MAX_READ_WHOLE_BYTES",
    "MAX_UNPACKED_BYTES",
    "MAX_ZIP_BYTES",
    "Packed",
    "packed",
    "unpack",
    "zip_refused",
]

#: The most a project's zip may hold, packed and unpacked, and the files and folders in it, and
#: how deep they may lie (proposed; a run's files lie four deep).
MAX_ZIP_BYTES = 2**30
MAX_UNPACKED_BYTES = 4 * 2**30
MAX_FILES = 100_000
MAX_DEPTH = 16
#: The most that the manifests of its runs and its data index may hold together (proposed; a
#: manifest holds about 2 KiB).
MAX_READ_WHOLE_BYTES = 32 * 2**20
#: The most its directory, which is read whole, may hold (proposed).
MAX_DIRECTORY_BYTES = 16 * 2**20
_WINDOWS = os.name == "nt"
_CHUNK = 2**20

_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
#: What ``zipfile`` raises for a damaged file; ``ValueError`` for a name that is not UTF-8.
_UNREADABLE = (
    zipfile.BadZipFile,
    NotImplementedError,
    RuntimeError,
    EOFError,
    ValueError,
    zlib.error,
)


def zip_refused(message: str, hint: str) -> ServiceError:
    """The E186 answer to a zip that cannot be opened, at the form's part ``file``."""
    issue = Issue(code=PROJECT_FOLDER, component=None, path="/file", message=message, hint=hint)
    return ServiceError(400, PROJECT_FOLDER, message, [issue])


_BY_HAND = "Unpack it yourself, look at what is in it, and open the folder instead."


def _not_a_project() -> ServiceError:
    return zip_refused(
        f"The file is not the zip of a project: it holds no readable {PROJECT_FILE}.",
        "Choose the zip that 'Export project' made, or one of a whole project folder.",
    )


class _Bounded:
    """The zip as ``zipfile`` reads it, refusing one read of more than its directory may
    hold: ``zipfile`` reads the directory whole, at the size that the file states."""

    def __init__(self, file: IO[bytes]) -> None:
        self._file = file
        self.seek, self.tell, self.seekable = file.seek, file.tell, file.seekable

    def read(self, size: int = -1) -> bytes:
        if not 0 <= size <= MAX_DIRECTORY_BYTES:
            raise zipfile.BadZipFile("its directory is too large")
        return self._file.read(size)


@dataclass(frozen=True)
class Packed:
    """A zip whose names and sizes have been checked: its files, each with its path in the
    project folder, and the project's record."""

    archive: zipfile.ZipFile
    files: tuple[tuple[zipfile.ZipInfo, PurePosixPath], ...]
    record: ProjectRecord


def _top(names: list[str]) -> str:
    """What stands before every name of the project: nothing, or one folder and ``/``."""
    if PROJECT_FILE in names:
        return ""
    tops = [name for name in names if name.count("/") == 1 and name.endswith(f"/{PROJECT_FILE}")]
    if len(tops) != 1:
        raise _not_a_project()
    return tops[0].removesuffix(PROJECT_FILE)


def _plain(name: str) -> bool:
    """Whether ``name`` is a path inside the project. A colon names a drive, or a stream of a
    file, on Windows only: elsewhere a project may hold a file named with one."""
    unwanted = "\\:" if _WINDOWS else "\\"
    return all(
        part not in ("", ".", "..")
        and not any(character in unwanted or ord(character) < 0x20 for character in part)
        for part in name.split("/")
    )


def _is_plain_file(info: zipfile.ZipInfo) -> bool:
    """Whether the file is neither encrypted nor packed by a method that is not taken."""
    return not info.flag_bits & 0x1 and info.compress_type in _METHODS


def _left_out(path: PurePosixPath) -> bool:
    """Whether the project folder makes ``path`` itself (module docstring)."""
    index = len(path.parts) == 1 and path.name.removeprefix(".").startswith(INDEX_FILE)
    return index or path.name == RECORD or is_temporary(path.name)


def _is_read_whole(path: PurePosixPath) -> bool:
    """Whether the service reads ``path`` as one JSON document wherever it shows the project."""
    manifest = path.name == MANIFEST_FILE and path.parts[0] == RUNS_FOLDER and len(path.parts) == 3
    return manifest or path.parts == (DATA_FOLDER, DATA_INDEX)


def _too_much(files: Sequence[tuple[zipfile.ZipInfo, PurePosixPath]]) -> bool:
    """Whether the files would make too many or too deep folders, or too much is read whole."""
    folders: set[PurePosixPath] = set()
    read_whole = 0
    for info, path in files:
        if len(path.parts) > MAX_DEPTH:
            return True
        folders.update(path.parents)
        if len(folders) + len(files) > MAX_FILES:
            return True
        read_whole += info.file_size if _is_read_whole(path) else 0
    return read_whole > MAX_READ_WHOLE_BYTES


def _over_a_limit() -> ServiceError:
    return zip_refused(
        f"The zip holds more than {MAX_FILES:,} files and folders, more than "
        f"{MAX_UNPACKED_BYTES // 2**30} GiB once unpacked, folders more than {MAX_DEPTH} deep, or "
        f"more than {MAX_READ_WHOLE_BYTES // 2**20} MiB of run manifests and data index, the "
        "most a project's zip may.",
        _BY_HAND,
    )


def _checked(found: list[zipfile.ZipInfo]) -> tuple[tuple[zipfile.ZipInfo, PurePosixPath], ...]:
    """The zip's files with their paths in the project; E186 for one that is not allowed."""
    top = _top([info.filename for info in found])
    files = []
    seen: set[str] = set()
    for info in found:
        if info.is_dir() or not info.filename.startswith(top):
            continue
        name = info.filename.removeprefix(top)
        linked = stat.S_ISLNK(info.external_attr >> 16)
        if not _plain(name) or name in seen or linked or not _is_plain_file(info):
            raise zip_refused(
                "The zip holds a file that a project cannot have: a link, an encrypted file, one "
                "packed in another way than deflated, or one whose name leaves the project's "
                "folder or is there twice.",
                _BY_HAND,
            )
        seen.add(name)
        path = PurePosixPath(name)
        if not _left_out(path):
            files.append((info, path))
    return tuple(files)


@contextlib.contextmanager
def packed(file: IO[bytes]) -> Iterator[Packed]:
    """The project's zip in ``file``, checked (module docstring); E186 for one refused."""
    reader: Any = _Bounded(file)
    try:
        archive = zipfile.ZipFile(reader)
    except (*_UNREADABLE, OSError):
        raise zip_refused(
            "The file is not a zip that can be read.",
            "Choose the zip that 'Export project' made, or one of a whole project folder.",
        ) from None
    with archive:
        found = archive.infolist()
        size = sum(info.file_size for info in found)
        if len(found) > MAX_FILES or size > MAX_UNPACKED_BYTES:
            raise _over_a_limit()
        files = _checked(found)
        if _too_much(files):
            raise _over_a_limit()
        record = next(info for info, path in files if str(path) == PROJECT_FILE)
        try:
            with archive.open(record) as source:
                text = source.read(MAX_RECORD_BYTES + 1)
            loaded = read_json(text) if len(text) <= MAX_RECORD_BYTES else None
        except _UNREADABLE:
            loaded = None
        if is_newer(loaded):
            raise zip_refused(
                "The project in the zip was saved by a newer version of Ithax, in a form that "
                "this one does not know.",
                "Update Ithax, then open the zip again.",
            )
        read = project_record(loaded)
        if read is None:
            raise _not_a_project()
        yield Packed(archive, files, read)


def unpack(zipped: Packed, folder: Path) -> None:
    """Writes the project's files into ``folder``, which is empty; E186 when the disk has no
    room for them or a file cannot be read. What was written stays for the caller to remove."""
    free = free_space(folder)
    if free is not None and free < sum(info.file_size for info, _ in zipped.files):
        raise zip_refused(
            "The disk that holds the projects has no room for what is in the zip.",
            "Free some space, or unpack the zip on another disk and open the folder.",
        )
    try:
        for info, path in zipped.files:
            target = folder.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipped.archive.open(info) as source, target.open("xb") as written:
                shutil.copyfileobj(source, written, _CHUNK)
            # When it was last changed, for Home's "Edited": a time zip cannot tell is left.
            with contextlib.suppress(ValueError, OverflowError, OSError):
                moment = time.mktime((*info.date_time, 0, 0, -1))
                os.utime(target, (moment, moment))
        for part in ("data", "runs"):  # left out of the zip when empty, or by choice
            (folder / part).mkdir(exist_ok=True)
    except _UNREADABLE:
        raise zip_refused(
            "The zip is damaged: a file in it cannot be read.", "Export the project again."
        ) from None
    except OSError:
        raise zip_refused(
            f"The zip could not be unpacked into '{folder}'.",
            "Check that the disk has room and can be written.",
        ) from None
