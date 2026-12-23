"""The run worker's process group (``ithax.runs.groups``, #316): nothing an engine starts
outlives its run, after a normal end, a cancel or a limit, even a process that ignores
SIGTERM under a leader that exits on it (``AGENTS.md``: a process left behind is P1)."""

import json
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any, Literal

import pytest
from dummy_adapters import (
    GROUP_RECORD,
    GroupLeavingAdapter,
    GroupLeavingCancelledAdapter,
    GroupLeavingLimitAdapter,
)
from test_local_target import coffee_shop, file_bytes, log_text, target

from ithax.engines.adapter import EngineAdapter
from ithax.runs import groups, targets
from ithax.runs.limits import Limits, limit_exceeded
from processes import kill_quietly, process_alive, unreadable_processes

pytestmark = pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups")


def engine_pids(run_folder: Path) -> list[int]:
    found = list(run_folder.glob(f"**/{GROUP_RECORD}"))
    assert found, "the adapter recorded no engine processes"
    pids: list[int] = json.loads(found[0].read_text(encoding="utf-8"))
    return pids


def ended(pids: list[int], within_s: float = 10.0) -> bool:
    deadline = time.monotonic() + within_s
    while any(process_alive(pid) for pid in pids):  # a poll with a deadline
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


@pytest.mark.parametrize(
    ("adapter", "state", "options"),
    [
        (GroupLeavingAdapter(), "done", {}),
        (GroupLeavingCancelledAdapter(), "cancelled", {}),
    ],
    ids=["normal end", "cancel"],
)
def test_no_engine_process_outlives_the_run(
    tmp_path: Path, adapter: EngineAdapter, state: str, options: dict[str, object]
) -> None:
    run = target(tmp_path, adapter, kill_grace_s=2.0, **options).create(
        file_bytes(coffee_shop()), "base"
    )
    if state == "cancelled":

        def cancel_once_started() -> None:
            deadline = time.monotonic() + 30
            while not list(run.folder.glob(f"**/{GROUP_RECORD}")):
                if time.monotonic() > deadline:
                    return
                time.sleep(0.05)
            run.cancel()

        threading.Thread(target=cancel_once_started, daemon=True).start()
    assert run.execute() == state
    pids = engine_pids(run.folder)
    assert ended(pids, within_s=1.0), f"left running: {[p for p in pids if process_alive(p)]}"
    assert "process(es) the worker's engine left running" in log_text(run)


def test_no_engine_process_outlives_a_run_stopped_at_its_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The time limit is reported exceeded once the engine's group is recorded, so the
    test does not race the start-up of three interpreters against a fixed limit (#404: a
    5 s limit expired first on a loaded runner). The run's own limit, 600 s, is a backstop;
    what follows the limit, stopping the worker and its descendants, is the real path."""
    run = target(
        tmp_path,
        GroupLeavingLimitAdapter(),
        kill_grace_s=2.0,
        limits=Limits(time_s=600.0, memory_bytes=None),
        limit_grace_s=0.3,
    ).create(file_bytes(coffee_shop()), "base")

    def once_the_engine_runs(
        limits: Limits, *, elapsed_s: float, memory_bytes: int | None
    ) -> Literal["time", "memory"] | None:
        if list(run.folder.glob(f"**/{GROUP_RECORD}")):
            return "time"
        return limit_exceeded(limits, elapsed_s=elapsed_s, memory_bytes=memory_bytes)

    monkeypatch.setattr(targets, "limit_exceeded", once_the_engine_runs)
    assert run.execute() == "failed"
    pids = engine_pids(run.folder)
    assert ended(pids, within_s=1.0), f"left running: {[p for p in pids if process_alive(p)]}"
    assert "time limit exceeded; stopping the worker" in log_text(run)


def test_end_group_never_signals_the_callers_own_group() -> None:
    told: list[str] = []
    groups.end_group(os.getpgrp(), 0.1, 0.1, told.append)
    groups.end_group(1, 0.1, 0.1, told.append)
    assert told == []


def test_an_empty_group_is_left_alone(tmp_path: Path) -> None:
    told: list[str] = []
    groups.end_group(2**22 + 4321, 0.1, 0.1, told.append)  # above pid_max: no such group
    assert told == []
    assert groups.group_members(2**22 + 4321) == []


def test_without_proc_a_group_is_found_by_signal_zero(tmp_path: Path) -> None:
    assert groups.group_members(os.getpgrp(), proc=tmp_path / "no-proc") == [os.getpgrp()]
    assert groups.group_members(2**22 + 4321, proc=tmp_path / "no-proc") == []


def test_a_member_that_outlives_sigkill_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """The wait after SIGKILL is bounded: a member stuck in uninterruptible sleep is
    reported, and end_group returns."""
    signals: list[int] = []
    monkeypatch.setattr(groups, "group_members", lambda group, proc=None: [4242])
    monkeypatch.setattr(os, "killpg", lambda group, signum: signals.append(signum))
    told: list[str] = []
    start = time.monotonic()
    groups.end_group(4242, 0.05, 0.05, told.append)
    assert time.monotonic() - start < 5
    assert signals == [signal.SIGTERM, signal.SIGKILL]
    assert any("did not end even when killed" in line for line in told)


def test_sigkill_is_sent_even_when_the_sigterm_step_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signals: list[int] = []

    def killpg(group: int, signum: int) -> None:
        signals.append(signum)
        if signum == signal.SIGTERM:
            raise OSError("the SIGTERM step failed")

    members = iter([[4242], [4242], []])
    monkeypatch.setattr(groups, "group_members", lambda group, proc=None: next(members, []))
    monkeypatch.setattr(os, "killpg", killpg)
    with pytest.raises(OSError, match="SIGTERM step failed"):
        groups.end_group(4242, 0.05, 0.05, lambda line: None)
    assert signals == [signal.SIGTERM, signal.SIGKILL]


def test_the_worker_leads_its_own_group() -> None:
    """``lead_group`` in a child makes it a group leader; ``adopt_group`` from the parent
    is harmless once it has."""
    import subprocess

    code = (
        "import os; from ithax.runs.groups import lead_group; lead_group(); "
        "print(os.getpgrp() == os.getpid())"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "True"
    groups.adopt_group(2**22 + 4321)  # no such process: ignored


def test_a_group_is_seen_when_proc_cannot_be_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Second review of #686: with no descriptor left, ``/proc`` is there but unreadable; the
    group is then asked itself, or nothing would be stopped."""

    def unreadable(_: Path) -> Any:
        raise OSError("too many open files")

    monkeypatch.setattr(Path, "iterdir", unreadable)
    assert groups.group_members(os.getpgrp()) == [os.getpgrp()]


@pytest.mark.parametrize("when", ["at every look", "after SIGTERM only"])
def test_a_group_is_stopped_when_its_processes_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str
) -> None:
    """Third review of #686: ``/proc`` lists, but no descriptor is left to read a process. A
    live member is not taken as ended, so SIGTERM, and SIGKILL for the child that ignores it,
    still go to the group."""
    signals: list[int] = []
    send = groups._signal

    def signalled(group: int, signum: int) -> None:
        signals.append(signum)
        send(group, signum)

    monkeypatch.setattr(groups, "_signal", signalled)
    unreadable_processes(monkeypatch, now=lambda: when == "at every look" or bool(signals))
    run = target(tmp_path, GroupLeavingAdapter(), kill_grace_s=2.0, limit_grace_s=0.3).create(
        file_bytes(coffee_shop()), "base"
    )
    assert run.execute() == "done"
    pids = engine_pids(run.folder)
    monkeypatch.undo()
    gone = ended(pids, within_s=1.0)
    for pid in pids:
        kill_quietly(pid, signal.SIGKILL)
    assert gone
    assert signals == [signal.SIGTERM, signal.SIGKILL]
