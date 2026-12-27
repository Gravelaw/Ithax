"""Opening a project from its zip file (``POST /v1/projects/import``; spec 3 "Endpoints", the
import note; #825).

The zip is what ``ithax.service.export`` writes, or a project folder zipped by hand, with its
files at the top or in one folder. It may come from anyone, so before anything is written:

- its bytes are at most ``MAX_ZIP_BYTES`` (the route counts them), its directory at most
  ``MAX_DIRECTORY_BYTES``, its files at most ``MAX_FILES`` holding together, unpacked, at most
  ``MAX_UNPACKED_BYTES`` and no more than the disk has free;
- each file's name is a plain path inside the project: no ``..``, no absolute path or drive,
  no backslash or control character, and none written twice;
- none is a link or encrypted.

What a file says of its unpacked size is what is read of it: ``zipfile`` stops there and
checks its sum. The run index, writes in progress and a recorded save are not unpacked: a
project folder makes its own.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import stat
import time
import zipfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Any

from ithax.files import is_temporary
from ithax.model.issues import Issue
from ithax.runs.index import INDEX_FILE
from ithax.service.commit import RECORD
from ithax.service.errors import PROJECT_FOLDER, ServiceError
from ithax.service.projects_store import PROJECT_FILE, ProjectRecord, project_record
from ithax.strict_json import read_json

__all__ = [
    "MAX_DIRECTORY_BYTES",
    "MAX_FILES",
    "MAX_UNPACKED_BYTES",
    "MAX_ZIP_BYTES",
    "Packed",
    "packed",
    "unpack",
    "zip_refused",
]

#: The most a project's zip may hold, packed and unpacked, and the files in it (proposed).
MAX_ZIP_BYTES = 2**30
MAX_UNPACKED_BYTES = 4 * 2**30
MAX_FILES = 100_000
#: The most its directory, which is read whole, may hold (proposed).
MAX_DIRECTORY_BYTES = 16 * 2**20
#: The most ``project.json`` may hold.
_MAX_RECORD_BYTES = 2**20
_WINDOWS = os.name == "nt"
_CHUNK = 2**20

_UNREADABLE = (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zlib.error)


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


def _left_out(path: PurePosixPath) -> bool:
    """Whether the project folder makes ``path`` itself (module docstring)."""
    index = len(path.parts) == 1 and path.name.removeprefix(".").startswith(INDEX_FILE)
    return index or path.name == RECORD or is_temporary(path.name)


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
        if not _plain(name) or name in seen or linked or info.flag_bits & 0x1:
            raise zip_refused(
                "The zip holds a file that a project cannot have: a link, an encrypted file, or "
                "one whose name leaves the project's folder or is there twice.",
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
    except _UNREADABLE:
        raise zip_refused(
            "The file is not a zip that can be read.",
            "Choose the zip that 'Export project' made, or one of a whole project folder.",
        ) from None
    with archive:
        found = archive.infolist()
        size = sum(info.file_size for info in found)
        if len(found) > MAX_FILES or size > MAX_UNPACKED_BYTES:
            raise zip_refused(
                f"The zip holds more than {MAX_FILES:,} files, or more than "
                f"{MAX_UNPACKED_BYTES // 2**30} GiB once unpacked, the most a project's zip may.",
                _BY_HAND,
            )
        files = _checked(found)
        record = next(info for info, path in files if str(path) == PROJECT_FILE)
        try:
            known = record.file_size <= _MAX_RECORD_BYTES
            read = project_record(read_json(archive.read(record))) if known else None
        except (*_UNREADABLE, ValueError):
            read = None
        if read is None:
            raise _not_a_project()
        yield Packed(archive, files, read)


def unpack(zipped: Packed, folder: Path) -> None:
    """Writes the project's files into ``folder``, which is new; E186 when the disk has no
    room for them or a file cannot be read. What was written stays for the caller to remove."""
    folder.mkdir(parents=True)
    if shutil.disk_usage(folder).free < sum(info.file_size for info, _ in zipped.files):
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
