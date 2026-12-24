"""Supervise the engine processes a research trial starts, so none outlives the trial.

Used by every spec 6 and 7 trial script that starts a process (review of #303: a
terminated driver left both preCICE participants running, and a blocking
``subprocess.run`` passed no stop on to its engine; ``AGENTS.md`` treats a process left
behind after a stop as P1). ``supervise`` runs children side by side; ``run_supervised``
is the blocking form with captured output. ``tests/test_research_trials.py`` checks that
no trial script starts a process any other way, and that no child outlives its driver in
each case below.

Each child starts in its own session (its own process group), so a stop reaches the
engine and anything it started (mpirun, a shell). ``supervise`` waits for every child
with a deadline. On the deadline, on a child that fails while ``stop_all_on_failure`` is
set, or on SIGTERM, SIGINT or SIGHUP to the driver, it sends SIGTERM to every group, waits
``grace_s``, sends SIGKILL to every group, whether or not its leader has ended, and reaps
them all.

Stop signals never interrupt the code: the handler only records the first one, and the
wait loop and the spawn loop check it, so a signal during a spawn, or a second signal
during cleanup, cannot leave a child unrecorded or skip the SIGKILL (review of #303,
third finding). After cleanup, a driver stopped by a signal ends with that signal's
status. A signal that arrives before ``supervise`` starts finds no child to leave behind.
A process that does not end after SIGKILL (uninterruptible sleep) is waited for at most
``kill_wait_s`` and then reported, never waited on forever. A trial is a script run by
hand, never product code.

Nesting: a supervised child may itself be a driver that supervises engines (review of
#303, sixth finding: ``run_open_reader.py`` runs ``trial_taylor.py``). Its engines sit in
their own sessions, which the parent's SIGKILL to the child's group does not reach, so the
inner cleanup must finish first. Each supervisor puts its grace in the children's
environment as ``ITHAX_TRIAL_GRACE_S``; a supervisor that finds it there caps its own grace
and its kill wait at a quarter of it each. The inner one then sends SIGKILL to its engines
at a quarter of the parent's grace after the parent's SIGTERM, and has reaped them or
given up by half of it, before the parent's SIGKILL; the rule holds at every depth.

Arguments: a child often runs in another folder than its driver, so a relative path given
to the driver would name the wrong file there (review of #303, seventh finding). Drivers
read their command line and environment only through ``path_arg``, ``path_args``,
``command_arg``, ``command_args``, ``text_arg``, ``has_flag``, ``flag_value``, ``env_path``,
``env_command`` and ``env_text``. The path readers make every path absolute when it is
read, without resolving symbolic links (a venv's ``python`` must stay the venv's).
"""

from __future__ import annotations

import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import IO


@dataclass
class Child:
    """One command to start: its arguments, folder, environment and log file."""

    cmd: Sequence[str]
    cwd: Path | None = None
    env: Mapping[str, str] | None = None
    log: Path | None = None
    err: Path | None = None  # stderr's own file; without it stderr goes to ``log``


@dataclass
class Outcome:
    """How a child ended: exit code (negative for a signal), peak RSS in MB, wall time;
    whether the supervisor stopped it while it ran, and whether that was for the deadline.
    Read whether it succeeded through ``succeeded`` and print its end through
    ``exit_status``, never from ``returncode`` alone (review of #303, eleventh finding: a
    child that traps SIGTERM and exits 0 after the deadline is not a finished run)."""

    cmd: str
    returncode: int
    maxrss_mb: float
    wall_s: float
    stopped: bool = False
    timed_out: bool = False


@dataclass
class _Running:
    child: Child
    proc: subprocess.Popen[bytes]
    started: float
    log: IO[bytes] | None = None
    outcome: Outcome | None = field(default=None)


STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
GRACE_ENV = "ITHAX_TRIAL_GRACE_S"


def _nested_limit(seconds: float) -> float:
    """``seconds``, capped at a quarter of the parent supervisor's grace when there is one."""
    try:
        parent = float(os.environ[GRACE_ENV])
    except (KeyError, ValueError):
        return seconds
    return min(seconds, parent / 4) if parent > 0 else seconds


class _StopRequest:
    """The first stop signal the driver received, if any; recorded, never raised."""

    def __init__(self) -> None:
        self.signum: int | None = None

    def handler(self, signum: int, _frame: FrameType | None) -> None:
        if self.signum is None:
            self.signum = signum


@contextmanager
def _stop_on_signals() -> Iterator[_StopRequest]:
    """Records stop signals while children run; afterwards restores the old handlers and,
    if a signal came, delivers it again so the driver ends with that signal's status."""
    request = _StopRequest()
    previous = {s: signal.signal(s, request.handler) for s in STOP_SIGNALS}
    try:
        yield request
    finally:
        for s, h in previous.items():
            signal.signal(s, h)
    if request.signum is not None:
        signal.raise_signal(request.signum)


def _reap(run: _Running, status: int, usage: resource.struct_rusage, stopped: bool) -> None:
    run.proc.returncode = os.waitstatus_to_exitcode(status)  # reaped here, not by Popen
    run.outcome = Outcome(
        " ".join(run.child.cmd),
        run.proc.returncode,
        usage.ru_maxrss / 1024.0,
        time.perf_counter() - run.started,
        stopped,
    )
    if run.log is not None:
        run.log.close()


def _poll(runs: list[_Running]) -> None:
    for run in runs:
        if run.outcome is None:
            pid, status, usage = os.wait4(run.proc.pid, os.WNOHANG)
            if pid:
                _reap(run, status, usage, stopped=False)


def _signal_groups(groups: Sequence[int], sig: int) -> None:
    for group in groups:
        try:
            os.killpg(group, sig)
        except ProcessLookupError:  # every process of that group has ended
            pass


def _wait_for(runs: list[_Running], seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end and any(r.outcome is None for r in runs):
        _poll(runs)
        time.sleep(0.02)
    _poll(runs)


def _stop_all(runs: list[_Running], grace_s: float, kill_wait_s: float) -> None:
    """SIGTERM every group, wait ``grace_s`` for the leaders, SIGKILL every group, reap.

    Groups are tracked apart from their leaders: a leader that exits on SIGTERM can leave
    a descendant that ignores it, so every group gets SIGKILL whether or not its leader
    has been reaped. The SIGKILL step runs even if the SIGTERM step fails, and a leader
    still not reaped ``kill_wait_s`` after SIGKILL is reported, not waited on forever."""
    groups = [r.proc.pid for r in runs]  # each child leads its own session and group
    running = [r for r in runs if r.outcome is None]  # these are stopped, whatever they exit
    try:
        _signal_groups(groups, signal.SIGTERM)
        _wait_for(runs, grace_s)
    finally:
        _signal_groups(groups, signal.SIGKILL)
        _wait_for(runs, kill_wait_s)
        for run in runs:
            if run.outcome is None:  # uninterruptible sleep: report it, do not hang
                run.proc.returncode = -signal.SIGKILL  # sent; Popen must not wait on it
                run.outcome = Outcome(" ".join(run.child.cmd), -signal.SIGKILL, 0.0, 0.0, True)
                pid = run.proc.pid
                print(f"trial_children: pid {pid} not reaped {kill_wait_s} s after SIGKILL")
            elif run.outcome.returncode < 0 or run in running:
                run.outcome.stopped = True


def _start(child: Child, grace_s: float) -> _Running:
    env = dict(child.env if child.env is not None else os.environ)
    env[GRACE_ENV] = repr(grace_s)  # a nested supervisor finishes its cleanup first
    log = open(child.log, "wb") if child.log else None
    err = open(child.err, "wb") if child.err else None
    try:
        proc = subprocess.Popen(
            list(child.cmd),
            cwd=child.cwd,
            env=env,
            stdout=log if log else None,
            stderr=err if err else (subprocess.STDOUT if log else None),
            start_new_session=True,
        )
    finally:
        if err is not None:  # the child holds its own copy
            err.close()
    return _Running(child, proc, time.perf_counter(), log)


def supervise(
    children: Sequence[Child],
    deadline_s: float,
    *,
    stop_all_on_failure: bool = True,
    grace_s: float = 5.0,
    kill_wait_s: float = 10.0,
    check: bool = True,
) -> list[Outcome]:
    """Start every child, wait for all of them within ``deadline_s``, and return how each ended.

    Nothing started here is left running when this returns. A stop signal ends the driver
    with that signal's status once every child is stopped and reaped. With ``check`` (the
    default), a child that did not end with exit 0 raises ``TrialFailed`` once all are
    reaped, so no result is read from a failed run (review of #303, tenth finding); a caller
    that expects a failure passes ``check=False`` with an ``# exit:`` comment saying why."""
    grace_s, kill_wait_s = _nested_limit(grace_s), _nested_limit(kill_wait_s)
    runs: list[_Running] = []
    with _stop_on_signals() as request:
        try:
            for child in children:
                if request.signum is not None:
                    break
                runs.append(_start(child, grace_s))
            end = time.monotonic() + deadline_s
            late: list[_Running] = []
            while any(r.outcome is None for r in runs) and request.signum is None:
                _poll(runs)
                if time.monotonic() > end:
                    late = [r for r in runs if r.outcome is None]  # recorded before any signal
                    break
                if stop_all_on_failure and any(
                    r.outcome is not None and not succeeded(r.outcome) for r in runs
                ):
                    break
                time.sleep(0.05)
        finally:
            _stop_all(runs, grace_s, kill_wait_s)
    for run in late:
        if run.outcome is not None:
            run.outcome.timed_out = True
    outcomes = [r.outcome for r in runs if r.outcome is not None]
    failures = [r for r in runs if r.outcome is not None and not succeeded(r.outcome)]
    if check and failures:
        run = min(failures, key=lambda r: r.outcome is not None and r.outcome.stopped)
        assert run.outcome is not None
        tail = _tail(run.child.log) if run.child.log else ""
        raise _failure(run.outcome, list(run.child.cmd), tail, "")
    return outcomes


def succeeded(result: Outcome | Completed) -> bool:
    """The one test of a finished run: exit 0, not stopped by the supervisor, not timed out."""
    o = result.outcome if isinstance(result, Completed) else result
    return o.returncode == 0 and not o.stopped and not o.timed_out


def exit_status(result: Outcome | Completed) -> str:
    """How a run ended, for a trial's output: its exit code, and the deadline if it hit it."""
    o = result.outcome if isinstance(result, Completed) else result
    return f"{o.returncode} after the deadline" if o.timed_out else str(o.returncode)


def _failure(o: Outcome, cmd: list[str], out: str, err: str) -> TrialFailed:
    kind = TrialTimedOut if o.timed_out else TrialFailed
    return kind(o.returncode, cmd, out, err)


def run_one(child: Child, deadline_s: float, *, check: bool = True) -> Outcome:
    """``supervise`` for a single child."""
    return supervise([child], deadline_s, check=check)[0]


class TrialFailed(subprocess.CalledProcessError):
    """A child that did not succeed (``succeeded``); its message carries the end of its
    output."""

    def __str__(self) -> str:
        tail = "\n".join(f"{self.output or ''}\n{self.stderr or ''}".strip().splitlines()[-20:])
        return f"{super().__str__()}\n{tail}" if tail else super().__str__()


class TrialTimedOut(TrialFailed):
    """A child still running at the deadline, whatever its exit code once stopped."""

    def __str__(self) -> str:
        return f"timed out; {super().__str__()}"


def _tail(path: Path) -> str:
    return "\n".join(_text(path).splitlines()[-20:])


def fresh_folder(path: Path) -> Path:
    """``path`` emptied and created, so nothing read from it can come from an earlier run."""
    shutil.rmtree(path, ignore_errors=True)  # noqa: TID251 (imports nothing from ithax)
    path.mkdir(parents=True)
    return path


def remove_outputs(folder: Path, *names: str) -> None:
    """Remove an engine's output files from ``folder`` before it runs there again."""
    for name in names:
        (folder / name).unlink(missing_ok=True)


@dataclass
class Completed:
    """A blocking run's result: how it ended, and its output as text."""

    outcome: Outcome
    stdout: str
    stderr: str

    @property
    def returncode(self) -> int:
        return self.outcome.returncode


def run_supervised(
    cmd: Sequence[str],
    deadline_s: float,
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
    merge_stderr: bool = False,
) -> Completed:
    """Run one command to its end, as ``subprocess.run`` with captured text output would,
    but under ``supervise``: its own process group, a deadline, and stop signals to the
    driver passed on to it (review of #303, fourth finding). With ``check`` (the default), a
    non-zero end raises ``TrialFailed`` with the end of the output. With ``merge_stderr``,
    stderr goes to stdout in the order written, as a shell's ``2>&1`` would, and ``stderr``
    is empty."""
    with tempfile.TemporaryDirectory(prefix="trial-") as folder:
        out, err = Path(folder) / "stdout", Path(folder) / "stderr"
        child = Child(cmd, cwd, env, out, None if merge_stderr else err)
        outcome = run_one(child, deadline_s, check=False)  # exit: checked below, with the output
        done = Completed(outcome, _text(out), _text(err))
    if check and not succeeded(done):
        raise _failure(done.outcome, list(cmd), done.stdout, done.stderr)
    return done


def _text(path: Path) -> str:
    return path.read_bytes().decode(errors="replace") if path.exists() else ""


def _absolute(value: str) -> Path:
    return Path(os.path.abspath(value))  # absolute, symbolic links kept


def path_arg(index: int) -> Path:
    """Command-line argument ``index`` as an absolute path."""
    return _absolute(sys.argv[index])


def path_args(start: int = 1) -> list[Path]:
    """The command-line arguments from ``start`` on, each as an absolute path."""
    return [_absolute(value) for value in sys.argv[start:]]


def _command(value: str) -> str:
    """A program: a bare name is looked up on PATH; anything with a slash is made absolute."""
    return str(_absolute(value)) if os.sep in value else value


def command_arg(index: int) -> str:
    """Command-line argument ``index`` as a program to run."""
    return _command(sys.argv[index])


def command_args(start: int = 1) -> list[str]:
    """The command-line arguments from ``start`` on, each as a program to run."""
    return [_command(value) for value in sys.argv[start:]]


def text_arg(index: int, default: str | None = None) -> str:
    """Command-line argument ``index`` as plain text (a label or a role), never a path."""
    if index < len(sys.argv):
        return sys.argv[index]
    if default is None:
        raise SystemExit(f"missing argument {index}")
    return default


def has_flag(name: str) -> bool:
    return name in sys.argv[1:]


def flag_value(name: str, default: str) -> str:
    """The text after ``name`` on the command line, or ``default`` without the flag."""
    args = sys.argv[1:]
    return args[args.index(name) + 1] if name in args else default


def env_path(name: str, default: str | None = None) -> Path:
    """Environment variable ``name`` (or ``default``) as an absolute path."""
    value = os.environ.get(name, default)
    if value is None:
        raise SystemExit(f"set {name}")
    return _absolute(value)


def env_command(name: str) -> str | None:
    """Environment variable ``name`` as a program to run, or ``None`` when unset."""
    value = os.environ.get(name)
    return _command(value) if value else None


def env_text(name: str, default: str = "") -> str:
    """Environment variable ``name`` as plain text, never a path."""
    return os.environ.get(name, default)
