"""Research trials leave no process behind (review of #303; ``AGENTS.md``: "A process,
worker or lock left behind after a stop, cancel or failure" is P1).

The spec 6 and 7 trial scripts start engines through one helper,
``docs/research/trial_children.py``. This test checks that no trial script starts a
process another way (``subprocess`` and its functions, ``os.system``, ``os.popen``, the
``os.exec*``, ``os.spawn*``, ``os.posix_spawn*`` and ``os.fork*`` families, ``os.wait4``,
``pty``, ``multiprocessing``), and that the helper stops and reaps every child when its
driver gets SIGTERM, when a deadline passes, and when one child fails. A blocking launch
is in the class too (review of #303, fourth finding): SIGTERM to the driver alone never
reached the engine of a plain ``subprocess.run``. No trial is a shell script, for the same
reason (fifth finding)."""

import importlib.util
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT / "docs" / "research"
HELPER = RESEARCH / "trial_children.py"
TRIALS = [RESEARCH / "spec-6-trials", RESEARCH / "spec-7-trials"]
OTHER_WAYS = re.compile(
    r"\bsubprocess\b|\bPopen\b|\bcheck_(?:output|call)\b|\bos\.(?:system|popen|fork\w*|exec\w*"
    r"|spawn\w*|posix_spawn\w*|wait4)\b|\bpty\b|\bmultiprocessing\b"
)
TIMEOUT_S = 30.0


def helper() -> ModuleType:
    spec = importlib.util.spec_from_file_location("trial_children", HELPER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["trial_children"] = module
    spec.loader.exec_module(module)
    return module


def wait_until(condition: Callable[[], object], timeout_s: float = TIMEOUT_S) -> None:
    end = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.02)


def alive(pid: int) -> bool:
    """True while ``pid`` runs; a zombie waiting for its new parent to reap it has ended."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


SHELLS = {".sh", ".bash", ".zsh", ".ksh"}


def shell_scripts(folder: Path) -> list[Path]:
    """Files a shell would run: a shell suffix, or a ``#!`` line naming no Python."""
    found = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if path.suffix in SHELLS:
            found.append(path)
        elif path.suffix != ".py":
            with path.open("rb") as handle:
                first = handle.readline(200)
            if first.startswith(b"#!") and b"python" not in first:
                found.append(path)
    return found


def test_no_trial_is_a_shell_script() -> None:
    """A shell driver passes no stop on to what it started (review of #303, fifth finding)."""
    found = [str(path.relative_to(ROOT)) for folder in TRIALS for path in shell_scripts(folder)]
    assert not found, f"write these in Python through docs/research/trial_children.py: {found}"


def test_the_shell_check_finds_a_script(tmp_path: Path) -> None:
    (tmp_path / "run.sh").write_text("ccx -i job\n")
    (tmp_path / "run").write_text("#!/usr/bin/env bash\nccx -i job\n")
    (tmp_path / "trial.py").write_text("#!/usr/bin/env python3\n")
    (tmp_path / "output.txt").write_text("#! not a script, but a shell would run it\n")
    assert [p.name for p in shell_scripts(tmp_path)] == ["output.txt", "run", "run.sh"]


def test_no_trial_starts_a_process_outside_the_helper() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for folder in TRIALS
        for path in sorted(folder.rglob("*.py"))
        for n, line in enumerate(path.read_text("utf-8").splitlines(), 1)
        if OTHER_WAYS.search(line)
    ]
    assert not found, f"start these through docs/research/trial_children.py: {found}"


@pytest.mark.parametrize(
    "line",
    [
        "p = subprocess.Popen(cmd)",
        "subprocess.run(cmd, check=True)",
        "import subprocess",
        "from subprocess import check_output",
        "out = check_output(cmd)",
        "os.system('ccx -i job')",
        "os.popen('ccx -v').read()",
        "os.execvp('ccx', args)",
        "os.spawnlp(os.P_WAIT, 'ccx', 'ccx')",
        "os.posix_spawnp('ccx', args, env)",
        "os.forkpty()",
        "import pty",
        "from multiprocessing import Pool",
    ],
)
def test_the_check_finds_every_other_way(line: str) -> None:
    assert OTHER_WAYS.search(line)


def test_the_check_passes_the_helper() -> None:
    assert not OTHER_WAYS.search("done = run_supervised(cmd, 600.0, cwd=folder, check=True)")


DRIVER = """
import sys
sys.path.insert(0, {research!r})
from trial_children import Child, supervise
supervise([Child(["sh", "-c", c]) for c in {commands!r}], **{options!r})
"""
SLEEPER = "echo $$ > {pid}; exec sleep 300"
# Traps SIGTERM, notes it in a file and keeps running, so only SIGKILL ends it; the note
# tells the test that cleanup has begun.
STAYER = "trap 'echo term >> {note}' TERM; echo $$ > {pid}; while :; do sleep 0.1; done"


def start_driver(tmp_path: Path, commands: list[str], **options: float) -> subprocess.Popen[bytes]:
    script = tmp_path / "driver.py"
    options.setdefault("deadline_s", 600.0)
    script.write_text(
        DRIVER.format(research=str(RESEARCH), commands=commands, options=options), "utf-8"
    )
    return subprocess.Popen([sys.executable, str(script)], start_new_session=True)


def written(path: Path) -> bool:
    return path.exists() and path.read_text().strip() != ""


def check_none_left(driver: subprocess.Popen[bytes], pid_files: list[Path], status: int) -> None:
    """The driver ends with ``status``, and no child whose pid file exists outlives it."""
    try:
        assert driver.wait(timeout=TIMEOUT_S) == status
        children = [int(p.read_text()) for p in pid_files if written(p)]
        wait_until(lambda: not any(alive(pid) for pid in children), timeout_s=5.0)
    finally:
        if driver.poll() is None:
            os.killpg(driver.pid, signal.SIGKILL)
            driver.wait()


BLOCKING_DRIVER = """
import sys
sys.path.insert(0, {research!r})
from trial_children import run_supervised
run_supervised(["sh", "-c", {command!r}], 600.0)
"""


def test_a_terminated_driver_of_a_blocking_run_leaves_no_child(tmp_path: Path) -> None:
    """SIGTERM to the driver alone, not its group, while a blocking engine stand-in runs."""
    pid = tmp_path / "engine.pid"
    script = tmp_path / "blocking.py"
    command = SLEEPER.format(pid=pid)
    script.write_text(BLOCKING_DRIVER.format(research=str(RESEARCH), command=command), "utf-8")
    driver = subprocess.Popen([sys.executable, str(script)], start_new_session=True)
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, [pid], -signal.SIGTERM)


def test_a_terminated_driver_leaves_no_child(tmp_path: Path) -> None:
    pids = [tmp_path / f"pid.{n}" for n in (1, 2)]
    driver = start_driver(tmp_path, [SLEEPER.format(pid=p) for p in pids])
    wait_until(lambda: all(written(p) for p in pids))
    assert all(alive(int(p.read_text())) for p in pids)
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, pids, -signal.SIGTERM)


def test_a_hangup_leaves_no_child(tmp_path: Path) -> None:
    pid = tmp_path / "pid"
    driver = start_driver(tmp_path, [SLEEPER.format(pid=pid)])
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGHUP)
    check_none_left(driver, [pid], -signal.SIGHUP)


def test_a_second_sigterm_during_cleanup_still_kills(tmp_path: Path) -> None:
    pid, note = tmp_path / "pid", tmp_path / "note"
    driver = start_driver(tmp_path, [STAYER.format(pid=pid, note=note)], grace_s=3.0)
    wait_until(lambda: written(pid))
    driver.send_signal(signal.SIGTERM)
    wait_until(lambda: written(note))  # cleanup has sent SIGTERM; it is in its grace period
    driver.send_signal(signal.SIGTERM)
    check_none_left(driver, [pid], -signal.SIGTERM)


def test_a_signal_during_deadline_cleanup_still_kills(tmp_path: Path) -> None:
    pid, note = tmp_path / "pid", tmp_path / "note"
    command = STAYER.format(pid=pid, note=note)
    driver = start_driver(tmp_path, [command], deadline_s=0.5, grace_s=3.0)
    wait_until(lambda: written(note))  # the deadline passed and cleanup began
    driver.send_signal(signal.SIGINT)
    check_none_left(driver, [pid], -signal.SIGINT)  # Python ends an uncaught Ctrl-C by SIGINT


def test_a_signal_during_spawn_leaves_no_child(tmp_path: Path) -> None:
    pids = [tmp_path / f"pid.{n}" for n in range(4)]
    first = f"echo $$ > {pids[0]}; kill -TERM $PPID; exec sleep 300"
    commands = [first] + [SLEEPER.format(pid=p) for p in pids[1:]]
    driver = start_driver(tmp_path, commands)
    check_none_left(driver, pids, -signal.SIGTERM)


def test_a_deadline_stops_and_reaps_every_child() -> None:
    tc = helper()
    outcomes = tc.supervise([tc.Child(["sleep", "300"]) for _ in range(2)], deadline_s=0.2)
    assert [o.returncode for o in outcomes] == [-signal.SIGTERM, -signal.SIGTERM]
    assert all(o.stopped for o in outcomes)


def test_a_failing_child_stops_its_peer() -> None:
    tc = helper()
    outcomes = tc.supervise(
        [tc.Child(["sh", "-c", "exit 3"]), tc.Child(["sleep", "300"])], deadline_s=60.0
    )
    assert outcomes[0].returncode == 3
    assert outcomes[1].returncode == -signal.SIGTERM
    assert outcomes[1].stopped


def test_children_that_finish_are_reported_as_they_ended(tmp_path: Path) -> None:
    tc = helper()
    log = tmp_path / "log.echo"
    outcome = tc.run_one(tc.Child(["sh", "-c", "echo hello"], log=log), deadline_s=60.0)
    assert (outcome.returncode, outcome.stopped) == (0, False)
    assert log.read_text() == "hello\n"


# The leader exits on SIGTERM; its child ignores SIGTERM (an ignored signal stays ignored
# across exec), so only a SIGKILL to the whole group ends it (review of #303).
STUBBORN = 'sh -c "trap \\"\\" TERM; echo \\$\\$ > {}; exec sleep 300" & wait'


def test_a_descendant_that_ignores_sigterm_is_killed(tmp_path: Path) -> None:
    tc = helper()
    pid_file = tmp_path / "pid"
    child = tc.Child(["sh", "-c", STUBBORN.format(pid_file)])
    outcomes = tc.supervise([child], deadline_s=2.0, grace_s=0.5)
    descendant = int(pid_file.read_text())
    try:
        assert outcomes[0].stopped
        wait_until(lambda: not alive(descendant), timeout_s=5.0)
    finally:
        if alive(descendant):
            os.kill(descendant, signal.SIGKILL)


def test_an_error_in_cleanup_still_sends_sigkill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc = helper()
    pid, note = tmp_path / "pid", tmp_path / "note"
    real = tc._signal_groups

    def failing(groups: list[int], sig: int) -> None:
        if sig == signal.SIGTERM:
            raise PermissionError("cleanup failed")
        real(groups, sig)

    monkeypatch.setattr(tc, "_signal_groups", failing)
    child = tc.Child(["sh", "-c", STAYER.format(pid=pid, note=note)])
    with pytest.raises(PermissionError):
        tc.supervise([child], deadline_s=1.0)
    wait_until(lambda: not alive(int(pid.read_text())), timeout_s=5.0)


def test_a_child_that_cannot_be_reaped_is_reported_not_waited_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc = helper()
    pid = tmp_path / "pid"
    monkeypatch.setattr(tc, "_poll", lambda runs: None)  # as uninterruptible sleep looks
    child = tc.Child(["sh", "-c", SLEEPER.format(pid=pid)])
    start = time.monotonic()
    outcomes = tc.supervise([child], deadline_s=0.3, grace_s=0.2, kill_wait_s=0.5)
    assert time.monotonic() - start < 5.0
    assert outcomes[0].stopped
    assert outcomes[0].returncode == -signal.SIGKILL
    os.waitpid(int(pid.read_text()), 0)  # reap the killed child the test hid from the helper
