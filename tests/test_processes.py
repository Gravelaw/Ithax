"""``tests/processes.py``: whether a process has ended, read from ``/proc`` (#185, #389)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from processes import kill_quietly, process_alive, process_ended


def test_a_process_reaped_while_its_stat_is_read_has_ended(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Issue #185 (CI run 43675304933) and #389: the read of ``/proc/<pid>/stat`` raised
    ProcessLookupError, as when the process exits after the open."""

    def reaped(self: Path, *args: object, **options: object) -> str:
        raise ProcessLookupError(3, "No such process")

    monkeypatch.setattr(Path, "read_text", reaped)
    assert process_ended(os.getpid())
    assert not process_alive(os.getpid())


def test_this_process_runs_and_a_reaped_one_has_ended() -> None:
    assert process_alive(os.getpid())
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=30)
    assert process_ended(child.pid)


def test_a_clean_up_kill_of_a_gone_process_is_quiet() -> None:
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=30)
    kill_quietly(child.pid, 0)  # signal 0 tests only: the number may be reused
