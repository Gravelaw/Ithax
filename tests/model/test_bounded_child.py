"""The bounded child (fourth review of PR #539): every way it can fail to answer is
``ChildFailed``, and its own limits hold without the parent."""

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from ithax.model import bounded_child
from ithax.model.bounded_child import (
    CHILD_THREADS,
    ChildFailed,
    ChildLimits,
    ChildrenEnded,
    allow_children,
    end_children,
    limit_self,
    run_child,
)
from processes import kill_quietly, process_alive

LIMITS = ChildLimits(memory_bytes=2**31, wall_seconds=20.0, answer_bytes=1000)


@pytest.fixture(autouse=True)
def children_allowed() -> Iterator[None]:
    """``end_children`` refuses every later child of the process: not the next test's."""
    yield
    allow_children()


def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Makes the child ``python`` a shell script with ``body``."""
    script = tmp_path / "child"
    script.write_text(f"#!/bin/sh\ncat > /dev/null\n{body}\n")
    script.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(script))


def test_an_answer_is_read_whole_within_its_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(tmp_path, monkeypatch, "printf 'answer'")
    assert run_child("any", [], b"input", LIMITS) == b"answer"


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("head -c 5000 /dev/zero", "answer"),  # more than answer_bytes
        ("head -c 200000 /dev/zero >&2", "answer"),  # more than error_bytes
        ("printf 'answer'; exit 3", "exit"),
        ("kill -9 $$", "exit"),
        # Ended by its processor limit, as when the parent is gone (review r539e).
        ("kill -XCPU $$", "time"),
    ],
)
def test_any_other_end_is_child_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, reason: str
) -> None:
    fake(tmp_path, monkeypatch, body)
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"input", LIMITS)
    assert caught.value.reason == reason


def test_a_child_past_its_wall_time_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(tmp_path, monkeypatch, "sleep 30")
    started = time.monotonic()
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"", ChildLimits(2**31, 0.5, 1000))
    assert caught.value.reason == "time"
    assert time.monotonic() - started < 10


def test_the_children_running_are_ended_with_all_they_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#638: a stop of the service ends them itself. The child here is a shell script, which
    asks for no parent-death signal, as on macOS, and has a child of its own."""
    fake(tmp_path, monkeypatch, f"sleep 60 & echo $! > {tmp_path}/$$; wait")
    ended: list[ChildrenEnded] = []

    def read() -> None:
        with pytest.raises(ChildrenEnded) as caught:
            run_child("any", [], b"", ChildLimits(2**31, 60.0, 1000))
        ended.append(caught.value)

    readers = [threading.Thread(target=read) for _ in range(2)]
    for reader in readers:
        reader.start()
    deadline = time.monotonic() + 20
    started: dict[int, str] = {}
    while len(started) < 2 or not all(started.values()):
        assert time.monotonic() < deadline, "the children did not start"
        started = {int(f.name): f.read_text() for f in tmp_path.iterdir() if f.name.isdigit()}
        time.sleep(0.02)  # sleep: between two looks at the folder
    assert end_children(10.0)
    for reader in readers:
        reader.join(10)
    assert len(ended) == 2
    for pid in [*started, *map(int, started.values())]:
        assert wait_gone(pid)


def wait_gone(pid: int) -> bool:
    deadline = time.monotonic() + 10
    while process_alive(pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)  # sleep: between two looks at the process
    return True


def test_a_stop_is_no_failure_of_the_child() -> None:
    """Whoever reads a file takes ``ChildFailed`` for its fault (second review of PR #685)."""
    assert not issubclass(ChildrenEnded, ChildFailed)


def test_no_child_starts_once_they_are_ended_until_they_are_allowed_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A request's thread outlives the serving, and could start a child after the last look
    for one (review of PR #685)."""
    assert end_children(0.0)
    fake(tmp_path, monkeypatch, f"touch {tmp_path}/started; printf 'answer'")
    with pytest.raises(ChildrenEnded):
        run_child("any", [], b"", LIMITS)
    assert not (tmp_path / "started").exists()
    allow_children()
    assert run_child("any", [], b"", LIMITS) == b"answer"
    assert not bounded_child._running


def test_a_thread_that_reads_file_after_file_starts_no_more_once_they_are_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run's data columns are read one after the other, a failed one not ending the rest."""
    fake(tmp_path, monkeypatch, f"touch {tmp_path}/$$.pid; exec sleep 60")
    refused: list[ChildrenEnded] = []
    ended = threading.Event()

    def read() -> None:
        for wait in (False, True):
            if wait:
                ended.wait(20)
            with pytest.raises(ChildrenEnded) as caught:
                run_child("any", [], b"", ChildLimits(2**31, 5.0, 1000))
            refused.append(caught.value)

    reader = threading.Thread(target=read)
    reader.start()
    deadline = time.monotonic() + 20
    while not list(tmp_path.glob("*.pid")):
        assert time.monotonic() < deadline, "the child did not start"
        time.sleep(0.02)  # sleep: between two looks at the folder
    assert end_children(10.0)
    ended.set()
    reader.join(20)
    assert len(refused) == 2
    assert len(list(tmp_path.glob("*.pid"))) == 1


def test_ending_children_waits_no_longer_than_it_is_told(monkeypatch: pytest.MonkeyPatch) -> None:
    class Stuck:
        pid = 0
        returncode = None

    ended: list[object] = []
    monkeypatch.setattr(bounded_child, "_running", {Stuck()})
    monkeypatch.setattr(bounded_child, "_end", ended.append)
    assert not end_children(0.2)
    assert ended


def test_a_child_that_cannot_start_is_child_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "executable", "/nonexistent/python")
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"", LIMITS)
    assert caught.value.reason == "start"


def test_the_child_limits_its_own_processor_time() -> None:
    # Review r539d: a child whose parent is killed must not run on unbounded.
    busy = (
        "from ithax.model.bounded_child import limit_self\n"
        "limit_self(2**31, 1)\n"
        "while True:  # bound: RLIMIT_CPU ends it\n"
        "    pass\n"
    )
    done = subprocess.run([sys.executable, "-c", busy], timeout=30, check=False)
    assert done.returncode < 0  # ended by SIGXCPU or SIGKILL


def test_the_child_limits_its_data_segment_not_its_address_space(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import resource

    calls: list[tuple[int, tuple[int, int]]] = []
    monkeypatch.setattr(resource, "setrlimit", lambda kind, limits: calls.append((kind, limits)))
    monkeypatch.setattr(resource, "getrlimit", lambda _kind: (0, resource.RLIM_INFINITY))
    limit_self(2**31, 70)
    assert calls == [
        (resource.RLIMIT_DATA, (2**31, 2**31)),
        (resource.RLIMIT_CPU, (70, 71)),
    ]
    assert bounded_child.CHILD_ENVIRONMENT["ARROW_DEFAULT_MEMORY_POOL"] == "system"


def test_an_inherited_hard_limit_below_the_child_s_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Review r539e: a hard limit below 4 GiB or the processor time made setrlimit raise,
    # and every import failed.
    import resource

    calls: list[tuple[int, tuple[int, int]]] = []
    monkeypatch.setattr(resource, "setrlimit", lambda kind, limits: calls.append((kind, limits)))
    monkeypatch.setattr(resource, "getrlimit", lambda _kind: (0, 50))
    limit_self(2**31, 70)
    assert calls == [(resource.RLIMIT_DATA, (50, 50)), (resource.RLIMIT_CPU, (49, 50))]


def test_an_inherited_hard_limit_does_not_stop_a_real_child() -> None:
    low = (
        "import resource\n"
        "resource.setrlimit(resource.RLIMIT_CPU, (100, 100))\n"
        "from ithax.model.bounded_child import limit_self\n"
        "limit_self(2**40, 1000)\n"
        "print(resource.getrlimit(resource.RLIMIT_CPU))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", low], capture_output=True, text=True, timeout=30, check=True
    )
    assert done.stdout.strip() == "(99, 100)"


def test_under_an_inherited_processor_limit_the_child_ends_as_out_of_time() -> None:
    # Review r539f: with soft equal to an inherited hard limit, Linux sent SIGKILL, read as
    # "cannot be read"; a second under it, the child gets SIGXCPU, the time refusal.
    busy = (
        "import resource\n"
        "resource.setrlimit(resource.RLIMIT_CPU, (2, 2))\n"
        "from ithax.model.bounded_child import limit_self\n"
        "limit_self(2**40, 1000)\n"
        "while True:  # bound: RLIMIT_CPU ends it\n"
        "    pass\n"
    )
    done = subprocess.run([sys.executable, "-c", busy], timeout=30, check=False)
    assert done.returncode == -signal.SIGXCPU


def test_the_processor_limit_is_every_thread_busy_for_the_wall_limit() -> None:
    # Review r539e: two decoding threads used more processor than wall time, and the
    # processor limit ended honest files first.
    assert ChildLimits(2**31, 300.0, 1000).cpu_seconds == 300 * (CHILD_THREADS + 1) + 10


def test_without_process_groups_the_child_itself_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review r539e: without os.killpg (Windows) the wall limit raised AttributeError.
    monkeypatch.delattr(os, "killpg")
    fake(tmp_path, monkeypatch, "exec sleep 30")
    started = time.monotonic()
    with pytest.raises(ChildFailed) as caught:
        run_child("any", [], b"", ChildLimits(2**31, 0.5, 1000))
    assert caught.value.reason == "time"
    assert time.monotonic() - started < 10


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="PR_SET_PDEATHSIG is Linux's")
def test_the_child_dies_with_its_parent() -> None:
    # Review r539e: the child must not outlive a killed service.
    child = (
        "from ithax.model.bounded_child import limit_self\n"
        "limit_self(2**31, 100)\n"
        "print('ready', flush=True)\n"
        "import time\n"
        "time.sleep(60)\n"  # nothing but its parent's end ends it sooner
    )
    parent = (
        "import subprocess, sys\n"
        f"child = subprocess.Popen([sys.executable, '-c', {child!r}])\n"
        "print(child.pid, flush=True)\n"
        "child.wait()\n"
    )
    with subprocess.Popen(
        [sys.executable, "-c", parent], stdout=subprocess.PIPE, text=True
    ) as started:
        assert started.stdout is not None
        pid = int(started.stdout.readline())
        assert started.stdout.readline().strip() == "ready"
        started.send_signal(signal.SIGKILL)
        started.wait(timeout=10)
    try:
        deadline = time.monotonic() + 10
        while process_alive(pid):  # bound: the deadline
            assert time.monotonic() < deadline, "the child outlived its parent"
            time.sleep(0.02)  # sleep: polling for the child's end, with a deadline
    finally:
        kill_quietly(pid, signal.SIGKILL)
