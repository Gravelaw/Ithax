"""The folders this service has made on a remote host and has not seen removed (#666).

A removal can fail: the host is slow or gone, or this service ends first. So each folder is
written down here, in the service's own folder and never in a project's, before ``ssh`` starts;
the record goes only when the host says that the folder is gone. A record that no run of this
service uses is a leftover, also after a restart, and the next remote run on the same host
removes it (``ithax.runs.remote``).

A record is ``<run_id>-<n>.json``, ``{"destination", "folder"}``. Its folder is taken only when
it is ``<...>/<run_id>/<n>`` with the record's own run and number, which is a folder that this
service named (``docs/decisions/2026-12-24-a-remote-run-s-folder-is-written-down.md``).
"""

from __future__ import annotations

import contextlib
import re
import threading
from pathlib import Path

from ithax.files import atomic_write
from ithax.runs.ids import RUN_ID_PATTERN
from ithax.strict_json import encode_json, read_json

__all__ = ["HostFolders", "recorded_folder"]

#: A run's folder on a host, as ``ithax.runs.remote`` names it; never an option.
_FOLDER = re.compile(rf"(?!-)[^\n\0]*/({RUN_ID_PATTERN.pattern})/([1-9][0-9]*)")


def _record_name(folder: str) -> str | None:
    found = _FOLDER.fullmatch(folder)
    return None if found is None else f"{found[1]}-{found[2]}.json"


def recorded_folder(raw: bytes, name: str, destination: str) -> str | None:
    """The folder on ``destination`` that the record ``raw`` of the file ``name`` holds;
    ``None`` for another host's, and for anything that is not such a record."""
    try:
        record = read_json(raw)
    except ValueError:
        return None
    if not isinstance(record, dict) or record.get("destination") != destination:
        return None
    folder = record.get("folder")
    return folder if isinstance(folder, str) and _record_name(folder) == name else None


class HostFolders:
    """The records in ``folder``, which one service at a time uses."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._lock = threading.Lock()
        self._in_use: set[str] = set()  # the records of the runs of this service

    def use(self, destination: str, folder: str) -> None:
        """Writes down that a run is about to make ``folder`` on ``destination``. Raises
        ``OSError`` when it cannot: the run then makes nothing there."""
        name = _record_name(folder)
        assert name is not None  # ``RemoteRun`` names it
        with self._lock:
            self._in_use.add(name)
        self._folder.mkdir(parents=True, exist_ok=True)
        atomic_write(
            self._folder / name, encode_json({"destination": destination, "folder": folder})
        )

    def leave(self, folder: str, *, removed: bool) -> None:
        """The run is done with ``folder``, which is a leftover unless it was ``removed``."""
        name = _record_name(folder)
        assert name is not None
        if removed:
            with contextlib.suppress(OSError):  # it stays, and a folder is removed twice
                (self._folder / name).unlink(missing_ok=True)
        with self._lock:
            self._in_use.discard(name)

    def leftovers(self, destination: str) -> list[str]:
        """The folders on ``destination`` that no run uses, the oldest run's first."""
        found = []
        for path in sorted(self._folder.glob("*.json")):
            with self._lock:
                if path.name in self._in_use:
                    continue
            with contextlib.suppress(OSError):  # another run has just removed it
                folder = recorded_folder(path.read_bytes(), path.name, destination)
                if folder is not None:
                    found.append(folder)
        return found
