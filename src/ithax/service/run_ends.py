"""How runs ended, where their folders do not take it (#812).

A run's last manifest write can fail: the disk is full, or the folder may only be read. The run
has ended all the same, so its manifest is kept here and is what the service shows. Each later
read of the run tries to write it again, as does the service's stop; once written, the file is
read as any other. The end of a run whose folder the user deleted is dropped. A service that
ends before it could write one leaves the run to the next start (E191).
"""

from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ithax.runs.manifest import read_run_manifest, write_manifest
from ithax.service.projects_store import PROJECT_FILE

__all__ = ["RunEnds"]

_log = logging.getLogger(__name__)


@dataclass(frozen=True, eq=False)
class _End:
    manifest: dict[str, Any]
    #: Held while it is written, so that it never replaces a note written after it. Each run has
    #: its own: a folder that does not answer holds up no other.
    lock: threading.Lock = field(default_factory=threading.Lock)


class RunEnds:
    """The manifests of ended runs that are not on the disk yet, by run folder; safe from any
    thread."""

    def __init__(self) -> None:
        self._kept: dict[Path, _End] = {}

    def keep(self, folder: Path, manifest: Mapping[str, Any]) -> None:
        """Keeps the final ``manifest`` of the run in ``folder``."""
        self._kept[folder] = _End(dict(manifest))

    def forget(self, folder: Path) -> None:
        """Keeps nothing of a run whose folder is removed."""
        self._kept.pop(folder, None)

    def read(self, folder: Path) -> dict[str, Any] | None:
        """The manifest of the run in ``folder``: the one kept, written now if it can be, else
        the file's (``read_run_manifest``)."""
        end = self._kept.get(folder)
        if end is not None:
            with end.lock:
                if self._kept.get(folder) is end:  # else written meanwhile
                    try:
                        write_manifest(folder, end.manifest)
                    except OSError:
                        if not _is_deleted(folder):
                            return dict(end.manifest)
                    self.forget(folder)
        return read_run_manifest(folder)

    def write(self, folder: Path, manifest: dict[str, Any]) -> None:
        """Writes the manifest of an ended run, in place of one kept; ``OSError`` when it cannot
        be, and then nothing changes."""
        end = self._kept.get(folder)
        with contextlib.nullcontext() if end is None else end.lock:
            write_manifest(folder, manifest)
            self.forget(folder)

    def write_kept(self, within_s: float) -> None:
        """Tries each once more, as the service stops, for at most ``within_s``: each project's
        in a thread of its own, so that a folder that does not answer holds up no other."""
        ends = time.monotonic() + within_s
        threads = []
        for runs_root in {folder.parent: None for folder in list(self._kept)}:
            thread = threading.Thread(
                target=self._write_in, args=(runs_root,), name="run-ends", daemon=True
            )
            try:
                thread.start()
            except RuntimeError:  # no thread to be had: a write here could hold up the stop
                break
            threads.append(thread)
        for thread in threads:
            thread.join(max(ends - time.monotonic(), 0.0))
        for folder in list(self._kept):
            _log.warning("The end of the run in %s was not written.", folder)

    def _write_in(self, runs_root: Path) -> None:
        for folder in list(self._kept):
            if folder.parent == runs_root:
                self.read(folder)


def _is_deleted(folder: Path) -> bool:
    """Whether the run's ``folder`` is gone from a project (``<project>/runs/<run_id>``) that is
    still there; not when the whole project is away, as on a drive not connected, whose mount
    point can be an empty folder."""
    try:
        os.lstat(folder)
    except FileNotFoundError:
        return os.path.isfile(folder.parent.parent / PROJECT_FILE)
    except OSError:  # it does not say
        return False
    return False
