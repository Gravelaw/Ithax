"""The bounds on a part of the weekly mutation run (#769): ``scripts/mutation_run.py`` tries each
change in one part, stops at its time limit, and lets no process take the machine's memory."""

import json
import os
import resource
import shlex
import signal
import subprocess
import sys
import threading
import time
from fnmatch import fnmatch
from pathlib import Path

import pytest

from processes import process_ended

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import mutation_run  # noqa: E402

GIB = 1024**3
ALL = range(1, len(mutation_run.PARTS) + 1)


@pytest.mark.parametrize("number", [*range(1, 31), 99, 100, 1234])
def test_each_change_is_in_one_part(number: int) -> None:
    # mutmut 3.8.1 takes a change when `fnmatch` matches its name with a pattern.
    name = f"ithax.model.edits.xǁBatchǁadd__mutmut_{number}"
    tried = [
        part
        for part in ALL
        if any(fnmatch(name, pattern) for pattern in mutation_run.patterns(part))
    ]
    assert tried == [mutation_run.part_of(name)]


def _run(command: list[str], **limits: float) -> tuple[int, str]:
    limits = {"seconds": 60, "data_bytes": GIB} | limits
    with mutation_run.Stops() as stops:
        return mutation_run.run(command, stops=stops, **limits)  # type: ignore[arg-type]


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


#: Holds ever more memory; exits with 7 when it is refused more.
GROWS = """
held = []
try:
    while True:
        held.append(bytearray(2**20))
except MemoryError:
    raise SystemExit(7)
"""


def test_a_process_that_grows_without_end_gets_a_memory_error() -> None:
    # As the changes to `MigrationRegistry._path` do, which append in a loop that never ends.
    limit = GIB // 4
    assert _run(_python(GROWS), data_bytes=limit) == (7, "finished")
    # A process that a test starts has the limit too.
    started = f"import subprocess\nraise SystemExit(subprocess.call({_python(GROWS)!r}))"
    assert _run(_python(started), data_bytes=limit) == (7, "finished")
    # This process keeps its own limit.
    assert resource.getrlimit(resource.RLIMIT_DATA)[0] != limit


#: Says that it is ready, by a file, then waits; ``{0}`` is what it does on SIGINT.
WAITING = """
import pathlib, signal, subprocess, sys, threading
left = subprocess.Popen([sys.executable, "-c", "import signal; signal.pause()"])
signal.signal(signal.SIGINT, {0})
pathlib.Path(sys.argv[1]).write_text(str(left.pid))
while True:
    signal.pause()
"""


@pytest.mark.parametrize(
    ("on_interrupt", "grace", "status"),
    [("lambda *_: sys.exit(1)", 60.0, 1), ("signal.SIG_IGN", 0.2, -signal.SIGKILL)],
)
def test_a_run_past_its_time_is_stopped_with_all_it_started(
    tmp_path: Path, on_interrupt: str, grace: float, status: int
) -> None:
    ready = tmp_path / "ready"
    command = [*_python(WAITING.format(on_interrupt)), str(ready)]
    for seconds in (1, 4, 16, 64):  # until the command had the time to start
        done = _run(command, seconds=seconds, grace=grace)
        if ready.exists():
            break
    assert done == (status, "limit")
    # The kernel ends what SIGKILL was sent to a moment later.
    deadline = time.monotonic() + 30
    while not process_ended(left := int(ready.read_text())):
        assert time.monotonic() < deadline, f"{left} outlived the run"
        time.sleep(0.01)


#: Is slow to stop, as mutmut can be: on SIGINT it says so, and ends once told by the test.
SLOW = """
import os, pathlib, signal, sys
def stop(*_):
    pathlib.Path(sys.argv[1]).write_text("stopping")
    pathlib.Path(sys.argv[2]).read_text()
    os._exit(1)
signal.signal(signal.SIGINT, stop)
pathlib.Path(sys.argv[1]).write_text("ready")
while True:
    signal.pause()
"""


def test_a_cancelled_job_stops_the_run_and_a_second_signal_loses_nothing(tmp_path: Path) -> None:
    # A runner sends SIGINT to the step's process and SIGTERM 7.5 s later (review of #769).
    says, goes = tmp_path / "says", tmp_path / "goes"
    os.mkfifo(says)
    os.mkfifo(goes)
    output = tmp_path / "run.json"
    script = shlex.join([sys.executable, str(ROOT / "scripts" / "mutation_run.py")])
    mutmut = shlex.join([*_python(SLOW), str(says), str(goes)])
    options = ["--part", "1", "--minutes", "5", "--output", str(output), "--mutmut", mutmut]
    # The step's shell, which `exec` replaces.
    step = subprocess.Popen(["bash", "-e", "-c", f"exec {script} {shlex.join(options)}"])
    try:
        assert says.read_text() == "ready"
        step.send_signal(signal.SIGINT)
        assert says.read_text() == "stopping"
        step.send_signal(signal.SIGTERM)
        goes.write_text("go")
        assert step.wait(timeout=60) == 0
    finally:
        step.kill()
        step.wait(timeout=60)
    record = json.loads(output.read_text(encoding="utf-8"))
    assert (record["status"], record["ended"]) == (1, "cancelled")


def test_a_cancelled_run_is_killed_before_the_runner_would(tmp_path: Path) -> None:
    assert mutation_run.POLL_S + mutation_run.CANCEL_GRACE_S < 7.5
    ready = tmp_path / "ready"
    os.mkfifo(ready)

    def cancel() -> None:
        ready.read_text()
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=cancel, daemon=True).start()
    before = signal.getsignal(signal.SIGTERM)
    command = [*_python(WAITING.format("signal.SIG_IGN")), str(ready)]
    assert _run(command, grace=0.2) == (-signal.SIGKILL, "cancelled")
    assert signal.getsignal(signal.SIGTERM) is before


@pytest.mark.parametrize(
    ("status", "ended", "expected"),
    [
        (0, "finished", 0),
        (1, "limit", 0),
        (1, "cancelled", 0),
        (1, "finished", 1),
        (-9, "finished", 137),
    ],
)
def test_only_a_run_finished_or_cut_short_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int, ended: str, expected: int
) -> None:
    # Run 47279855811 was cut at its limit and returned 1 (#372).
    monkeypatch.setattr(mutation_run, "run", lambda *_, **__: (status, ended))
    output = tmp_path / "run.json"
    assert mutation_run.main(["--part", "1", "--minutes", "1", "--output", str(output)]) == expected
    record = json.loads(output.read_text(encoding="utf-8"))
    assert (record["status"], record["ended"]) == (status, ended)


def test_the_command_gives_mutmut_the_part_s_changes(tmp_path: Path) -> None:
    says = tmp_path / "says.py"
    says.write_text(
        "import json, pathlib, sys\n"
        "pathlib.Path(__file__).with_name('said').write_text(json.dumps(sys.argv[1:]))\n",
        encoding="utf-8",
    )
    arguments = ["--part", "2", "--minutes", "1", "--output", str(tmp_path / "run.json")]
    mutmut = shlex.join([sys.executable, str(says)])
    assert mutation_run.main([*arguments, "--mutmut", mutmut]) == 0
    said = json.loads((tmp_path / "said").read_text(encoding="utf-8"))
    assert said == ["run", "--max-children", "4", *mutation_run.patterns(2)]


def test_the_step_is_put_into_a_group_with_a_memory_limit(tmp_path: Path) -> None:
    group = tmp_path / "mutation"  # an ordinary folder: what is written, not what a kernel does
    assert mutation_run.limit_step(group, become_root=())
    assert (group / "memory.max").read_text() == f"{mutation_run.STEP_GIB * GIB}\n"
    assert (group / "memory.swap.max").read_text() == "0\n"
    assert (group / "cgroup.procs").read_text() == f"{os.getpid()}\n"
    assert mutation_run.group_memory(group) == {}
    (group / "memory.peak").write_text("12345\n")
    (group / "memory.events").write_text("low 0\nmax 9\noom 2\noom_kill 2\noom_group_kill 0\n")
    assert mutation_run.group_memory(group) == {"peak_bytes": 12345, "killed": 2}


def test_a_group_that_cannot_be_made_is_said_and_the_run_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "file").write_text("")
    assert not mutation_run.limit_step(tmp_path / "file" / "group", become_root=())
    assert "::warning::the step has no memory limit" in capsys.readouterr().out
    assert not mutation_run.limit_step(tmp_path / "group", become_root=("no-such-sudo",))


def test_the_limits_together_leave_the_runner_its_memory() -> None:
    # A hosted runner has 16 GiB; a healthy run's own process held 3.6 GiB of data.
    assert mutation_run.STEP_GIB <= 14
    assert 4 <= mutation_run.PROCESS_GIB < mutation_run.STEP_GIB
    assert subprocess.run(["sh", "-n", "-c", mutation_run.MAKE_GROUP], check=False).returncode == 0
