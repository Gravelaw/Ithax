"""``ithax.windows``: a child's limits and its end with all it started, on native Windows (#833).
The tests marked ``windows_only`` run in CI's ``windows`` job."""

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from ithax import windows
from ithax.model import bounded_child
from ithax.runs.groups import adopt_group, end_group
from ithax.runs.limits import default_memory_limit, process_tree_memory

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows'")
MIB = 2**20

#: Starts a process that would write ``ended`` in the folder given after 3 s, then says so and
#: waits.
PARENT = """
import subprocess, sys, time
late = "import pathlib, sys, time; time.sleep(3); pathlib.Path(sys.argv[1], 'ended').touch()"
subprocess.Popen([sys.executable, "-c", late, sys.argv[1]])
print("started", flush=True)
time.sleep(60)
"""


def limited(body: str, memory_bytes: int = 2**31, cpu_seconds: int = 60) -> list[str]:
    """The command of a child that limits itself, as every reader does, then runs ``body``."""
    limit = f"from ithax.model.bounded_child import limit_self; limit_self({memory_bytes}, "
    return [sys.executable, "-c", f"{limit}{cpu_seconds})\n{body}"]


def bounded(statement: str, wall_seconds: float = 60.0) -> bytes:
    """What ``statement`` answers as a bounded child; ``timeit`` runs it and adds its time."""
    limits = bounded_child.ChildLimits(2**31, wall_seconds, 1000)
    names = "memory = cpu = 1"  # it runs the limits' options, --memory and --cpu, as well
    return bounded_child.run_child("timeit", ["-n1", "-r1", names, statement], b"input", limits)


def test_a_bounded_child_answers() -> None:
    """On every system: test_bounded_child.py, whose children are shell scripts, is POSIX's."""
    bounded_child.allow_children(bounded_child.MOST_CHILDREN)
    assert bounded("import sys; print(sys.stdin.read())").split()[0] == b"input"


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        ("print('x' * 5000)", "answer"),
        ("import os; os._exit(3)", "exit"),
        ("import time; time.sleep(30)", "time"),
    ],
)
def test_a_bounded_child_is_ended_at_its_limits(statement: str, reason: str) -> None:
    bounded_child.allow_children(bounded_child.MOST_CHILDREN)
    started = time.monotonic()
    with pytest.raises(bounded_child.ChildFailed) as caught:
        bounded(statement, wall_seconds=5.0)
    assert caught.value.reason == reason
    assert time.monotonic() - started < 20


def test_a_stop_ends_a_running_child() -> None:
    bounded_child.allow_children(bounded_child.MOST_CHILDREN)
    ends: list[Exception] = []

    def read() -> None:
        try:
            bounded("import time; time.sleep(60)")
        except Exception as end:
            ends.append(end)

    reader = threading.Thread(target=read)
    reader.start()
    try:
        deadline = time.monotonic() + 20
        while not bounded_child._running:  # bound: deadline
            assert time.monotonic() < deadline, "the child did not start"
            time.sleep(0.02)  # sleep: between two looks
        assert bounded_child.end_children(10.0)
        reader.join(10)
    finally:
        bounded_child.allow_children(bounded_child.MOST_CHILDREN)
    assert [type(end) for end in ends] == [bounded_child.ChildrenEnded]
    assert not bounded_child._running


@pytest.mark.skipif(sys.platform == "win32", reason="what the other systems do")
def test_elsewhere_nothing_is_contained(tmp_path: Path) -> None:
    child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        windows.contain(child.pid)
        assert windows.memory(child.pid) is None
        windows.end(child.pid)
        assert child.poll() is None
    finally:
        child.communicate(b"\n", timeout=20)
    assert child.returncode == 0


@windows_only
def test_memory_past_the_limit_is_refused() -> None:
    found = subprocess.run(
        limited("b = bytearray(512 * 2**20)", memory_bytes=256 * MIB),
        capture_output=True,
        timeout=60,
    )
    assert found.returncode == 1
    assert b"MemoryError" in found.stderr
    within = limited("b = bytearray(64 * 2**20)", memory_bytes=256 * MIB)
    assert subprocess.run(within, timeout=60).returncode == 0


@windows_only
def test_processor_time_past_the_limit_ends_the_child() -> None:
    command = limited("while True: pass", cpu_seconds=1)
    assert subprocess.run(command, timeout=60).returncode == windows.OUT_OF_TIME
    assert bounded_child._OUT_OF_CPU == windows.OUT_OF_TIME


@windows_only
def test_a_worker_is_ended_with_all_it_started(tmp_path: Path) -> None:
    worker = subprocess.Popen([sys.executable, "-c", PARENT, str(tmp_path)], stdout=subprocess.PIPE)
    with worker:
        adopt_group(worker.pid)
        assert worker.stdout is not None
        assert worker.stdout.readline().split() == [b"started"]
        memory = process_tree_memory(worker.pid)
        assert memory is not None
        assert memory > 10 * MIB  # two interpreters
        end_group(worker.pid, 1.0, 1.0, print)
        assert worker.wait(20) == 1
    assert process_tree_memory(worker.pid) is None
    time.sleep(5)  # sleep: past the time at which the process it started would write its file
    assert not (tmp_path / "ended").exists()


@windows_only
def test_a_run_has_a_memory_limit_by_default() -> None:
    limit = default_memory_limit()
    assert limit is not None
    assert limit > 256 * MIB
