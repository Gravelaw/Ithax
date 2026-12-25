"""The bounded child (fourth review of PR #539): every way it can fail to answer is
``ChildFailed``, and its own limits hold without the parent."""

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from failing_threads import NO_THREAD, fail_thread_start
from ithax.model import bounded_child
from ithax.model.bounded_child import (
    CHILD_THREADS,
    MOST_CHILDREN,
    ChildFailed,
    ChildLimits,
    ChildrenEnded,
    allow_children,
    children_for,
    end_children,
    limit_self,
    own_turn,
    run_child,
)
from platforms import posix_only
from processes import kill_quietly, process_alive

#: How ``_end`` ends a child: SIGKILL, or on Windows its job's exit status.
ENDED = -signal.SIGKILL if sys.platform != "win32" else 1
LIMITS = ChildLimits(memory_bytes=2**31, wall_seconds=20.0, answer_bytes=1000)


@pytest.fixture(autouse=True)
def children_allowed() -> Iterator[None]:
    """``end_children`` refuses every later child of the process: not the next test's. Nor is
    a test here held to the count a service started in this process left."""
    allow_children(MOST_CHILDREN)
    yield
    allow_children(MOST_CHILDREN)


def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Makes the child ``python`` a shell script with ``body``; tests/test_windows.py has the
    like of these tests for Windows, which starts no script."""
    if os.name == "nt":
        pytest.skip("a script with a #! line does not start on Windows")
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


@pytest.mark.parametrize("failing", [1, 2, 3])
def test_a_thread_that_cannot_start_is_child_failed_and_leaves_no_child(
    monkeypatch: pytest.MonkeyPatch, failing: int
) -> None:
    """#725: the child had started, so it is ended, with the threads already started, and its
    turn goes to the next. Its pipes are closed: an open one is a ``ResourceWarning``."""
    children: list[subprocess.Popen[bytes]] = []
    original = subprocess.Popen

    def popen(*arguments: object, **options: object) -> subprocess.Popen[bytes]:
        children.append(original(*arguments, **options))  # type: ignore[call-overload]
        return children[-1]

    monkeypatch.setattr(subprocess, "Popen", popen)
    pipes = {bounded_child._read, bounded_child._write}
    picked = fail_thread_start(
        monkeypatch, lambda thread: getattr(thread, "_target", None) in pipes, failing
    )
    with pytest.raises(ChildFailed) as caught:
        run_child("ithax.model.data_child", [], b"", LIMITS)
    assert (caught.value.reason, caught.value.details) == ("start", NO_THREAD)
    [child] = children
    assert child.returncode == ENDED
    assert child.stdin and child.stdout and child.stderr
    assert child.stdin.closed and child.stdout.closed and child.stderr.closed
    assert len(picked) == failing and not any(thread.is_alive() for thread in picked)
    assert not bounded_child._running


def test_a_read_that_is_interrupted_leaves_no_child(monkeypatch: pytest.MonkeyPatch) -> None:
    """Whatever ends the wait, not only a failure of the child, ends the child, closes its
    pipes (an open one is a ``ResourceWarning``) and gives its turn to the next."""
    children: list[subprocess.Popen[bytes]] = []

    def interrupted(child: subprocess.Popen[bytes], *_: object) -> bytes:
        children.append(child)
        raise KeyboardInterrupt

    monkeypatch.setattr(bounded_child, "_answer", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run_child("ithax.model.data_child", [], b"", LIMITS)
    [child] = children
    assert child.returncode == ENDED
    assert child.stdin and child.stdout and child.stderr
    assert child.stdin.closed and child.stdout.closed and child.stderr.closed
    assert not bounded_child._running


@posix_only("these are the limits of the module resource")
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


@posix_only("these are the limits of the module resource")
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


@posix_only("these are the limits of the module resource")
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


@posix_only("these are the limits of the module resource")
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


@posix_only("these are the limits of the module resource")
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


@posix_only("it takes os.killpg away")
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


class Gated:
    """Children that start, then answer their module's name once ``release``d."""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.folder = folder
        self.ends: dict[str, bytes | Exception] = {}
        self.readers: dict[str, threading.Thread] = {}
        # $3 is the module: ``python -I -m <module>``.
        body = f'touch {folder}/$3.started; read _ < {folder}/$3.gate; printf "$3"'
        fake(folder, monkeypatch, body)

    def read(self, name: str) -> None:
        """Starts a thread that asks for the child ``name``."""
        os.mkfifo(self.folder / f"{name}.gate")

        def ask() -> None:
            try:
                self.ends[name] = run_child(name, [], b"", ChildLimits(2**31, 60.0, 1000))
            except Exception as end:
                self.ends[name] = end

        self.readers[name] = threading.Thread(target=ask, daemon=True)
        self.readers[name].start()

    def started(self, name: str) -> bool:
        return (self.folder / f"{name}.started").exists()

    def release(self, name: str) -> bytes | Exception:
        """Lets the child ``name`` answer; what its reader got."""
        with (self.folder / f"{name}.gate").open("w"):  # opens once the child reads it
            pass
        return self.end(name)

    def end(self, name: str) -> bytes | Exception:
        self.readers[name].join(20)
        return self.ends[name]


def until(true: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 20
    while not true():
        assert time.monotonic() < deadline, "it did not come true"
        time.sleep(0.01)  # sleep: between two looks


@pytest.fixture
def gated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Gated]:
    yield Gated(tmp_path, monkeypatch)
    end_children(10.0)


def test_no_more_children_run_at_once_than_are_allowed_and_the_rest_take_turns(
    gated: Gated,
) -> None:
    """#655: each child may take 4 GiB, so what a project folder asks for at once is bounded.
    The turns go in the order they were asked for."""
    allow_children(2)
    for place, name in enumerate(("a", "b", "c", "d")):
        gated.read(name)
        if place < 2:
            until(lambda: gated.started(name))  # noqa: B023
        else:
            until(lambda: len(bounded_child._line) == place - 1)  # noqa: B023
    assert len(bounded_child._running) == 2
    assert gated.release("b") == b"b"
    until(lambda: gated.started("c"))
    assert not gated.started("d") and len(bounded_child._line) == 1
    assert gated.release("a") == b"a"
    until(lambda: gated.started("d"))
    assert [gated.release("d"), gated.release("c")] == [b"d", b"c"]
    assert not bounded_child._running and not bounded_child._line


def test_a_read_whose_turn_does_not_come_is_child_failed(
    gated: Gated, monkeypatch: pytest.MonkeyPatch
) -> None:
    allow_children(1)
    gated.read("a")
    until(lambda: gated.started("a"))
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.01)
    with pytest.raises(ChildFailed) as caught:
        run_child("late", [], b"", LIMITS)
    assert caught.value.reason == "busy"
    assert not gated.started("late") and not bounded_child._line
    assert gated.release("a") == b"a"


def test_a_read_past_the_longest_line_is_refused_at_once(
    gated: Gated, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each read that waits holds one of the threads that serve requests."""
    allow_children(1)
    monkeypatch.setattr(bounded_child, "MOST_WAITING", 1)
    for name in ("a", "b"):
        gated.read(name)
        until(lambda: gated.started("a"))
    until(lambda: len(bounded_child._line) == 1)
    with pytest.raises(ChildFailed) as caught:
        run_child("late", [], b"", LIMITS)
    assert caught.value.reason == "busy"
    assert [gated.release("a"), gated.release("b")] == [b"a", b"b"]


def test_a_stop_lets_go_of_the_reads_that_wait(gated: Gated) -> None:
    """Even where another service in this process allows children again at once."""
    allow_children(1)
    gated.read("a")
    until(lambda: gated.started("a"))
    for place, name in enumerate(("b", "c"), start=1):
        gated.read(name)
        until(lambda: len(bounded_child._line) == place)  # noqa: B023
    assert end_children(10.0)
    allow_children()
    for name in ("b", "c"):
        assert isinstance(gated.end(name), ChildrenEnded)
        assert not gated.started(name)
    assert isinstance(gated.end("a"), ChildrenEnded | ChildFailed)


@pytest.mark.parametrize("end", ["exit", "time", "start", "answer", "thread"])
def test_every_end_of_a_child_gives_its_turn_to_the_next(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str
) -> None:
    allow_children(1)
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.0)
    bodies = {"exit": "exit 3", "time": "sleep 30", "answer": "head -c 5000 /dev/zero"}
    started: list[subprocess.Popen[bytes]] = []
    with monkeypatch.context() as patched:
        fake(tmp_path, patched, bodies.get(end, "sleep 30"))
        if end == "start":
            patched.setattr(sys, "executable", "/nonexistent/python")
        if end == "thread":  # the machine has no thread left to read the child's answer

            def no_thread(_self: threading.Thread) -> None:
                started.extend(bounded_child._running)
                raise RuntimeError("can't start new thread")

            patched.setattr(threading.Thread, "start", no_thread)
        with pytest.raises(ChildFailed):
            run_child("any", [], b"", ChildLimits(2**31, 0.5 if end == "time" else 20.0, 1000))
    assert all(child.returncode is not None for child in started)
    assert len(started) == (end == "thread")
    fake(tmp_path, monkeypatch, "printf 'answer'")
    assert run_child("any", [], b"", LIMITS) == b"answer"


@pytest.mark.parametrize(
    ("gib", "count"),
    [(None, 1), (2, 1), (7.7, 1), (12, 1), (15.5, 2), (23.4, 3), (31.2, 4), (512, MOST_CHILDREN)],
)
def test_the_children_at_once_follow_the_machine_s_memory(gib: float | None, count: int) -> None:
    """At most half of it for children of 4 GiB, and always one."""
    memory = None if gib is None else int(gib * 2**30)
    assert children_for(memory, 4 * 2**30) == count


class OwnReads:
    """Reads this process makes itself (``own_turn``), each held until ``go`` is set."""

    def __init__(self) -> None:
        self.go = threading.Event()
        self.order: list[int] = []
        self.ends: dict[int, Exception | None] = {}
        self.most = 0
        self._readers: list[threading.Thread] = []
        self._inside = 0

    def read(self) -> None:
        def ask(number: int) -> None:
            try:
                with own_turn():
                    self._inside += 1
                    self.most = max(self.most, self._inside)
                    self.order.append(number)
                    self.go.wait(20)
                    self._inside -= 1
                self.ends[number] = None
            except Exception as end:
                self.ends[number] = end

        reader = threading.Thread(target=ask, args=(len(self._readers),), daemon=True)
        self._readers.append(reader)
        reader.start()

    def ended(self) -> dict[int, Exception | None]:
        for reader in self._readers:
            reader.join(20)
        return self.ends


@pytest.fixture
def own_reads() -> Iterator[OwnReads]:
    reads = OwnReads()
    yield reads
    reads.go.set()
    reads.ended()


def test_the_reads_this_process_makes_itself_go_one_at_a_time_in_order(
    own_reads: OwnReads,
) -> None:
    """Review of PR #708: a CSV is decoded in the service, so each read takes its memory."""
    own_reads.read()
    until(lambda: own_reads.order == [0])
    for waiting in (1, 2, 3):
        own_reads.read()
        until(lambda: len(bounded_child._own_line) == waiting)  # noqa: B023
    own_reads.go.set()
    assert own_reads.ended() == dict.fromkeys(range(4))
    assert own_reads.order == [0, 1, 2, 3] and own_reads.most == 1
    assert not bounded_child._reading and not bounded_child._own_line


def test_a_child_s_turn_and_a_read_of_this_process_do_not_wait_for_each_other(
    gated: Gated,
) -> None:
    """So neither can hold what the other waits for, and a slow workbook delays no CSV."""
    allow_children(1)
    gated.read("a")
    until(lambda: gated.started("a"))
    with own_turn():
        assert gated.release("a") == b"a"
        gated.read("b")
        until(lambda: gated.started("b"))
    with own_turn():
        assert gated.release("b") == b"b"


def test_a_read_of_this_process_whose_turn_does_not_come_is_child_failed(
    gated: Gated, own_reads: OwnReads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After its wait, or at once when as many reads wait as may, in both lines together. A
    read whose turn is free never waits, so it is not refused for the other line's length."""
    allow_children(1)
    gated.read("a")
    until(lambda: gated.started("a"))
    monkeypatch.setattr(bounded_child, "MOST_WAITING", 1)
    gated.read("b")
    until(lambda: len(bounded_child._line) == 1)
    own_reads.read()
    until(lambda: own_reads.order == [0])
    with pytest.raises(ChildFailed, match="busy") as caught, own_turn():
        pass
    assert "wait already" in caught.value.details
    monkeypatch.setattr(bounded_child, "MOST_WAITING", 2)
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.01)
    with pytest.raises(ChildFailed, match="busy") as caught, own_turn():
        pass
    assert "no turn within" in caught.value.details
    assert [gated.release("a"), gated.release("b")] == [b"a", b"b"]


def test_a_stop_lets_go_of_the_reads_of_this_process_that_wait(own_reads: OwnReads) -> None:
    own_reads.read()
    until(lambda: own_reads.order == [0])
    own_reads.read()
    until(lambda: len(bounded_child._own_line) == 1)
    assert end_children(10.0)
    until(lambda: 1 in own_reads.ends)
    assert isinstance(own_reads.ends[1], ChildrenEnded)
    with pytest.raises(ChildrenEnded), own_turn():
        pass
    own_reads.go.set()
    assert own_reads.ended()[0] is None  # the read that ran is not ended


def test_a_read_of_this_process_that_fails_gives_its_turn_to_the_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.0)
    with pytest.raises(MemoryError), own_turn():
        raise MemoryError
    with own_turn():
        pass
