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

import pytest
from dummy_adapters import (
    GROUP_RECORD,
    GroupLeavingAdapter,
    GroupLeavingCancelledAdapter,
    GroupLeavingLimitAdapter,
)
from test_local_target import coffee_shop, file_bytes, log_text, target

from ithax.engines.adapter import EngineAdapter
from ithax.runs import groups
from ithax.runs.limits import Limits

pytestmark = pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX process groups")


def alive(pid: int) -> bool:
    """Whether ``pid`` runs: present and not a zombie (an init that never reaps keeps
    zombies)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except OSError:
        return False
    return stat[stat.rindex(")") + 2] != "Z"


def engine_pids(run_folder: Path) -> list[int]:
    found = list(run_folder.glob(f"**/{GROUP_RECORD}"))
    assert found, "the adapter recorded no engine processes"
    pids: list[int] = json.loads(found[0].read_text(encoding="utf-8"))
    return pids


def ended(pids: list[int], within_s: float = 10.0) -> bool:
    deadline = time.monotonic() + within_s
    while any(alive(pid) for pid in pids):  # a poll with a deadline
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


@pytest.mark.parametrize(
    ("adapter", "state", "options"),
    [
        (GroupLeavingAdapter(), "done", {}),
        (GroupLeavingCancelledAdapter(), "cancelled", {}),
        (
            GroupLeavingLimitAdapter(),
            "failed",
            {"limits": Limits(time_s=1.0, memory_bytes=None), "limit_grace_s": 0.3},
        ),
    ],
    ids=["normal end", "cancel", "time limit"],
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
    assert ended(pids, within_s=1.0), f"left running: {[p for p in pids if alive(p)]}"
    if state != "failed":  # at a limit, the worker's descendants are stopped with it
        assert "process(es) the worker's engine left running" in log_text(run)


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
