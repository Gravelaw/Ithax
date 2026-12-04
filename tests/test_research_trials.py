"""Research trials leave no process behind (review of #303; ``AGENTS.md``: "A process,
worker or lock left behind after a stop, cancel or failure" is P1).

The spec 6 and 7 trial scripts start engines through one helper,
``docs/research/trial_children.py``. This test checks that no trial script starts a
process another way (``Popen``, ``os.fork``, ``os.wait4``, ``multiprocessing``), and that
the helper stops and reaps every child when its driver gets SIGTERM, when a deadline
passes, and when one child fails. Blocking ``subprocess.run`` calls are not in this class:
the child is the driver's only work and a terminal's Ctrl-C reaches both."""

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

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT / "docs" / "research"
HELPER = RESEARCH / "trial_children.py"
TRIALS = [RESEARCH / "spec-6-trials", RESEARCH / "spec-7-trials"]
OTHER_WAYS = re.compile(r"\bPopen\b|\bos\.fork\b|\bos\.wait4\b|\bmultiprocessing\b")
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


def test_no_trial_starts_a_process_outside_the_helper() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{n}"
        for folder in TRIALS
        for path in sorted(folder.rglob("*.py"))
        for n, line in enumerate(path.read_text("utf-8").splitlines(), 1)
        if OTHER_WAYS.search(line)
    ]
    assert not found, f"start these through docs/research/trial_children.py: {found}"


def test_the_check_finds_a_popen() -> None:
    assert OTHER_WAYS.search("p = subprocess.Popen(cmd)")
    assert not OTHER_WAYS.search("subprocess.run(cmd, check=True)")


DRIVER = """
import sys
sys.path.insert(0, {research!r})
from trial_children import Child, supervise
sleeper = "echo $$ > {{}}; exec sleep 300"
supervise([Child(["sh", "-c", sleeper.format(p)]) for p in {pids!r}], deadline_s=600.0)
"""


def test_a_terminated_driver_leaves_no_child(tmp_path: Path) -> None:
    pid_files = [str(tmp_path / f"pid.{n}") for n in (1, 2)]
    script = tmp_path / "driver.py"
    script.write_text(DRIVER.format(research=str(RESEARCH), pids=pid_files), "utf-8")
    driver = subprocess.Popen([sys.executable, str(script)], start_new_session=True)
    try:
        wait_until(lambda: all(Path(p).exists() and Path(p).read_text().strip() for p in pid_files))
        children = [int(Path(p).read_text()) for p in pid_files]
        assert all(alive(pid) for pid in children)
        driver.send_signal(signal.SIGTERM)
        driver.wait(timeout=TIMEOUT_S)
        assert not any(alive(pid) for pid in children)
    finally:
        if driver.poll() is None:
            os.killpg(driver.pid, signal.SIGKILL)
            driver.wait()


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
