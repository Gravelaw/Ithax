"""The ``remote`` run target's side on this machine (spec 1 "Run targets"; M22, #433).

A remote run is a ``LocalRun`` whose ``run`` step goes to another machine over SSH
(``docs/decisions/2026-12-06-remote-target-readings.md``): ``validate``, ``translate`` and
``collect`` stay here, so the target is engine-neutral. Each call of ``run`` (one per run,
one per candidate evaluation of a search) sends the run's ``manifest.json`` and the workdir
to ``<folder>/<run_id>/<n>/`` on the host through ``python -m ithax.runs.remote_host run``,
reads the worker's progress and issue lines on the same connection, and on success brings
``engine/`` back with ``send``, which removes the host's folder; otherwise the folder is
removed with ``remove``. Each folder is written down until the host says that it is gone
(``ithax.runs.host_folders``); what an earlier run left is removed before the next one starts.

``ssh`` is the system's OpenSSH client (``docs/decisions/2026-12-06-remote-target-through-
openssh.md``), run without prompts (``BatchMode``) and with strict host keys. A cancel, the
time limit (E192, counted here) or a lost service closes the run connection's standard
input, which the host reads as "stop": it creates ``CANCEL``, gives the worker the cancel
grace and ends it. The memory limit is not enforced on the host (#617), only
on the run's driver here (``ithax.runs.drive_child``), and ``log.txt`` says so.
An SSH failure (``ssh``'s status 255) or a transfer that fails is E190, with ``ssh``'s
standard error in ``log.txt``.

Before a remote run is created, ``RemoteTarget.check`` runs ``remote_host check`` on the
host: E172 when ``ssh`` cannot be started or fails, the host's answer cannot be read, or its
Ithax version or the run engine's version differ from this machine's.
"""

from __future__ import annotations

import contextlib
import io
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, TYPE_CHECKING, BinaryIO, TypeVar

import ithax
from ithax.code_digest import code_sha256
from ithax.engines.adapter import EngineAdapter
from ithax.files import move, remove, remove_tree
from ithax.model.issues import Issue
from ithax.runs.host_folders import HostFolders
from ithax.runs.limits import limit_exceeded
from ithax.runs.live import read_live
from ithax.runs.remote_host import ARCHIVE_LIMIT, MAX_WORKERS, pack, unpack
from ithax.runs.run_child import RECEIVED_ARCHIVE, RECEIVED_FOLDER
from ithax.runs.states import JobState
from ithax.runs.targets import LocalRun, engine_error, limit_issue
from ithax.runs.worker import EXIT_DONE, EXIT_ISSUE, EXIT_USAGE
from ithax.strict_json import is_whole, read_json, real_in

if TYPE_CHECKING:
    from ithax.runs.targets import LocalRunArguments

__all__ = [
    "CHECK_TIMEOUT_S",
    "SSH_FAILED",
    "TRANSFER_TIMEOUT_S",
    "HostAnswer",
    "RemoteHost",
    "RemoteRun",
    "RemoteTarget",
    "Ssh",
    "host_problem",
]

#: How long the check before a run may take.
CHECK_TIMEOUT_S = 30.0
#: How long bringing the results back, or removing the host's folder, may take.
TRANSFER_TIMEOUT_S = 600.0
#: How long removing the host's folder may take, and removing all that earlier runs left.
REMOVE_TIMEOUT_S = 30.0
#: How long it may take when the run is being stopped, before its kill: a stop ends within
#: the cancel grace, three kill graces (``_Connection.end``), this, and two more kill graces
#: (the removal's kill and its readers; ``stop_bound_s``; spec 1).
REMOVE_WHEN_STOPPED_S = 5.0
#: ``ssh``'s exit status when SSH itself failed (``ssh(1)``, "EXIT STATUS").
SSH_FAILED = 255
#: How much of ``ssh``'s standard error is kept for ``log.txt``.
STDERR_KEPT = 64 * 1024
#: The most a host may answer to ``check`` or ``remove``, a line in all (#561).
MAX_ANSWER_BYTES = 2**20
#: The longest line of a run's that is read as one, and how many may wait to be followed: a
#: report from a child here has the same bounds (``ithax.runs.channel``).
MAX_LINE_BYTES = 2**20
MAX_LINES_WAITING = 100
#: How often the run connection's input gets a line while the run runs: well inside the
#: host's lease (``ithax.runs.remote_host.LEASE_S``, 60 s).
HEARTBEAT_S = 5.0
#: How long past the time limit the host stops a run by itself, should this side not.
DEADLINE_MARGIN_S = 60.0
#: How long a killed ssh may take to be reaped.
KILL_WAIT_S = 5.0
#: The name of a run connection's writer thread.
SENDER = "ithax-remote-send"
#: The name of every thread that reads an ssh child's output or standard error.
READER = "ithax-remote-read"
#: The most the run connection's writer writes at once.
WRITE_CHUNK = 64 * 1024
#: How often the run connection is looked at.
POLL_S = 0.1

# An SSH destination ([user@]host, an alias of ~/.ssh/config, or an ssh:// URI) never
# starts with "-", which ssh would read as an option; a Python command is a path or a name.
_DESTINATION = re.compile(r"[A-Za-z0-9_.@:\[\]%/][A-Za-z0-9_.@:\[\]%/-]*")
_PYTHON = re.compile(r"[A-Za-z0-9_./~+-]+")

_T = TypeVar("_T")


def host_problem(destination: object, python: object, folder: object) -> str | None:
    """Why a remote host's settings cannot be used, or ``None``: the destination and the
    Python command are spelled so that neither ``ssh`` nor the host's shell reads them as
    anything else, and the folder is text without a line break."""
    if not isinstance(destination, str) or not _DESTINATION.fullmatch(destination):
        return "the destination is not an SSH destination such as user@host"
    if not isinstance(python, str) or not _PYTHON.fullmatch(python):
        return "the Python command is not a path or a program name"
    if not isinstance(folder, str) or not folder or "\n" in folder or "\0" in folder:
        return "the folder is not a path"
    if folder.startswith("-"):  # the host's argument parser would read it as an option
        return "the folder starts with '-'"
    return None


@dataclass(frozen=True)
class RemoteHost:
    """Where remote runs go: an SSH ``destination``, the ``python`` that runs Ithax there, and
    the ``folder`` on the host that holds the runs while they run."""

    destination: str
    python: str = "python3"
    folder: str = "ithax-runs"


@dataclass(frozen=True)
class Ssh:
    """How ``ssh`` is run: the ``program`` (the system's ``ssh``; tests give a stand-in),
    any extra ``options``, and the connect timeout."""

    program: tuple[str, ...] = ("ssh",)
    options: tuple[str, ...] = ()
    connect_timeout_s: int = 10

    def command(self, host: RemoteHost, arguments: Sequence[str]) -> list[str]:
        """The command that runs ``python -m ithax.runs.remote_host <arguments>`` on
        ``host``; the arguments are quoted for the host's shell."""
        remote = " ".join(
            [host.python, "-m", "ithax.runs.remote_host", *map(shlex.quote, arguments)]
        )
        settings = (
            "BatchMode=yes",
            "StrictHostKeyChecking=yes",
            f"ConnectTimeout={self.connect_timeout_s}",
            "ServerAliveInterval=15",
            "ServerAliveCountMax=4",
        )
        options = [word for setting in settings for word in ("-o", setting)]
        return [*self.program, *options, *self.options, "--", host.destination, remote]


def _unreachable(why: str, *, requested: bool = False) -> Issue:
    """E172 at the field that chose the target: the request's ``target`` when ``requested``,
    otherwise the file's ``run.target`` (spec 1 "Manifest values"; the review of #481). It
    does not name the host: the MCP server passes issues on to an assistant, which is not
    shown the SSH destination (spec 4 "MCP tools")."""
    return Issue(
        code="E172",
        component=None,
        path="/target" if requested else "/run/target",
        message=f"The remote host cannot run this model: {why}.",
        hint="Check that 'ssh' to the 'destination' of 'remote' in the settings works without "
        "a prompt, and that the host has this version of Ithax and of the engine installed. "
        "After a change to 'remote', restart the engine service, which reads it when it starts.",
    )


@dataclass(frozen=True)
class HostAnswer:
    """What a host answers to ``check``: why it can run nothing, or its processors, at most what
    ``remote_host run`` takes (``MAX_WORKERS``), and the version of each engine there."""

    problem: str | None = None
    cores: int = 1
    engines: Mapping[str, object] = field(default_factory=dict)

    def lacks(self, adapter: EngineAdapter) -> str | None:
        """Why the host cannot run ``adapter``'s runs."""
        found = self.engines.get(adapter.name)
        if found == adapter.version:
            return None
        return f"its engine '{adapter.name}' is {found!s}, not {adapter.version}"


class HostChecks:
    """The checks of hosts that a service is making, so that its stop ends their ``ssh``,
    which would outlive it (review of #591)."""

    def __init__(self) -> None:
        self._turn = threading.Condition()
        self._running = 0
        self._ended = False

    @property
    def running(self) -> int:
        return self._running

    def reason(self) -> str | None:
        """Why a check stops, for ``_supervise``."""
        return "the service is stopping" if self._ended else None

    @contextlib.contextmanager
    def one(self) -> Iterator[None]:
        """Holds one check: ``end`` waits for it."""
        with self._turn:
            self._running += 1
        try:
            yield
        finally:
            with self._turn:
                self._running -= 1
                self._turn.notify_all()

    def end(self, wait_s: float) -> bool:
        """Stops every check and those that come after, and waits up to ``wait_s`` until
        none runs: whether none does."""
        with self._turn:
            self._ended = True
            return self._turn.wait_for(lambda: self._running == 0, wait_s)


class RemoteTarget:
    """The remote host runs go to (``host``), the folders made on it (``folders``), how it is
    reached (``ssh``) and what ends its checks (``checks``)."""

    def __init__(
        self,
        host: RemoteHost,
        folders: HostFolders,
        ssh: Ssh | None = None,
        checks: HostChecks | None = None,
    ) -> None:
        self.host = host
        self.folders = folders
        self.checks = HostChecks() if checks is None else checks
        self.ssh = Ssh() if ssh is None else ssh

    def check(self, adapter: EngineAdapter, *, requested: bool = False) -> tuple[Issue | None, int]:
        """E172 when the host cannot run ``adapter``'s runs, at ``/target`` when the request
        chose the target (``requested``), and the host's processor count (the remote run's
        ``workers``)."""
        found = self.look()
        why = found.problem or found.lacks(adapter)
        if why is not None:
            return _unreachable(why, requested=requested), 1
        return None, found.cores

    def look(self) -> HostAnswer:
        """What the host answers to ``check``, within ``CHECK_TIMEOUT_S``."""
        if (ended := self.checks.reason()) is not None:
            return HostAnswer(ended)
        command = self.ssh.command(self.host, ["check"])
        try:
            answer = _Output(io.BytesIO(), MAX_ANSWER_BYTES)
            with self.checks.one():
                status, reason, _ = _run_to_end(
                    command, answer, limit_s=CHECK_TIMEOUT_S, stop=self.checks.reason
                )
        except (_NotStarted, RuntimeError):  # ``RuntimeError``: no thread to read it with
            return HostAnswer("ssh could not be started")
        if answer.problem is not None:
            return HostAnswer(answer.problem)
        if reason is not None:
            stopped = self.checks.reason()
            return HostAnswer("it did not answer in time" if stopped is None else stopped)
        if status == SSH_FAILED:
            return HostAnswer("ssh could not connect or log in")
        answer.file.seek(0)
        return _read_answer(status or 0, answer.file.read())

    def new_run(self, workers: int, *, local: LocalRunArguments) -> RemoteRun:
        """A remote run of ``workers`` workers, created ``queued`` like a ``LocalRun``."""
        return RemoteRun(self, workers, local)


def _read_answer(status: int, output: bytes) -> HostAnswer:
    """What the output of the host's ``check`` says."""
    try:
        answer = read_json(output) if status == 0 else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get("engines"), dict):
        return HostAnswer("Ithax did not answer there")
    if answer.get("product_version") != ithax.__version__:
        return HostAnswer(
            f"it has Ithax {answer.get('product_version')!s}, not {ithax.__version__}"
        )
    if answer.get("code_sha256") != code_sha256():
        # Every build between two releases has one version (#1019).
        build = "an older build" if "code_sha256" not in answer else "another build"
        return HostAnswer(
            f"it has {build} of Ithax {ithax.__version__}; install the same one on both"
        )
    cores = answer.get("cores")
    usable = min(cores, MAX_WORKERS) if is_whole(cores) and cores >= 1 else 1
    return HostAnswer(None, usable, answer["engines"])


def _start(
    command: list[str], setup: Callable[[subprocess.Popen[bytes]], _T], *, stdin: bool = False
) -> _T:
    """The one place an ``ssh`` child starts (``tests/test_conventions.py`` checks it); its
    output and standard error are pipes, its input one too when ``stdin``. ``setup`` gives
    each output pipe its reader (``_own``) and starts whatever else watches the child; it
    runs under the child's ownership (the review of #481): should it raise, the child is
    killed and reaped and its input closed before the error goes on. ``_NotStarted`` when
    the child cannot be started."""
    # Its own process group, so a stop ends what ssh starts too: a ProxyCommand, or the
    # ``ssh -W`` of a ProxyJump (``_kill``; the review of #481).
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            process_group=0 if os.name == "posix" else None,
        )
    except OSError as problem:
        raise _NotStarted from problem
    try:
        return setup(process)
    except BaseException:
        _supervise(process, limit_s=0.0)  # nothing may outlive a failed setup
        if process.stdin is not None:
            process.stdin.close()  # the output pipes are their readers' (``_own``)
        raise


def _supervise(
    process: subprocess.Popen[bytes],
    *,
    limit_s: float,
    stop: Callable[[], str | None] = lambda: None,
    kill_wait_s: float = KILL_WAIT_S,
) -> tuple[int | None, str | None]:
    """The one place an ``ssh`` child is waited for (the review of #481): it is looked at
    every ``POLL_S`` until it ends, ``stop`` names a reason (a cancel, the time limit) or
    ``limit_s`` passes (``"timeout"``). However the wait ends, an exception from ``stop``
    included (second review of #686), a child that has not ended is killed and reaped within
    ``kill_wait_s`` before anything goes on. Its status (``None`` if it outlived even that)
    and the reason it was stopped, if any."""
    ends = time.monotonic() + limit_s
    reason: str | None = None
    try:
        while reason is None and process.poll() is None:  # bound: limit_s
            reason = stop() or ("timeout" if time.monotonic() >= ends else None)
            if reason is None:
                with contextlib.suppress(subprocess.TimeoutExpired):  # the next look
                    process.wait(min(POLL_S, max(ends - time.monotonic(), 0.0)))
    finally:
        if process.returncode is None:
            _kill(process)
            with contextlib.suppress(subprocess.TimeoutExpired):  # reported as no status
                process.wait(kill_wait_s)
    return process.returncode, reason


class _Output:
    """Where the output of an ``ssh`` child goes: into ``file``, at most ``limit`` bytes.
    ``problem`` says why it is not whole: more came, or the file could not take it; ``whole``
    is set once all of it is in."""

    def __init__(self, file: BinaryIO, limit: int) -> None:
        self.file = file
        self.problem: str | None = None
        self.failure: Exception | None = None
        self.whole = False
        self._limit = limit

    def read(self, stream: IO[bytes]) -> None:
        """Reads ``stream`` to its end, or to the first problem, then closes it."""
        left = self._limit
        with stream:
            try:
                while chunk := stream.read(WRITE_CHUNK):  # bound: the limit, or the child's end
                    left -= len(chunk)
                    if left < 0:
                        self.problem = f"it sent more than {self._limit:,} bytes"
                        return
                    self.file.write(chunk)
                self.whole = True
            except (OSError, ValueError) as failed:
                self.failure = failed
                self.problem = f"what it sent could not be kept: {failed}"


def _run_to_end(
    command: list[str],
    output: _Output,
    *,
    limit_s: float,
    stop: Callable[[], str | None] = lambda: None,
    kill_wait_s: float = KILL_WAIT_S,
) -> tuple[int | None, str | None, bytes]:
    """The one way an ``ssh`` child whose whole output is wanted runs: started, supervised
    (``_supervise``) and its readers joined within ``kill_wait_s``, by any way out. Its
    status, the reason it was stopped, if any, and the end of its standard error. A problem
    with ``output`` stops it, and is the reason even when the child ended first."""
    process, errors, readers = _start(command, lambda process: _collect(process, output))
    try:
        status, reason = _supervise(
            process,
            limit_s=limit_s,
            stop=lambda: output.problem or stop(),
            kill_wait_s=kill_wait_s,
        )
    finally:
        _join_all(readers, kill_wait_s)
    return status, reason or output.problem, bytes(errors)


def _kill(process: subprocess.Popen[bytes]) -> None:
    """The one way an ``ssh`` child is stopped (``tests/test_conventions.py`` checks it):
    SIGKILL to its whole process group (``_start``), so a proxy it started goes with it."""
    if os.name != "posix":
        process.kill()
        return
    with contextlib.suppress(ProcessLookupError, PermissionError):  # the group has ended
        os.killpg(process.pid, signal.SIGKILL)


def _join_all(threads: Sequence[threading.Thread], within_s: float) -> None:
    """Joins ``threads``, all within ``within_s`` together."""
    ends = time.monotonic() + within_s
    for thread in threads:
        thread.join(max(ends - time.monotonic(), 0.0))


def _collect(
    process: subprocess.Popen[bytes], output: _Output
) -> tuple[subprocess.Popen[bytes], bytearray, list[threading.Thread]]:
    """A ``setup`` for ``_start``: threads that read the child's output into ``output`` and
    keep the end of its standard error."""
    errors = bytearray()
    readers = [
        _own(process.stdout, process.stderr, output.read),
        _own(process.stderr, None, _keep_end, errors),
    ]
    return process, errors, readers


def _own(
    stream: IO[bytes] | None,
    unowned: IO[bytes] | None,
    reader: Callable[..., None],
    *arguments: object,
) -> threading.Thread:
    """Starts ``reader`` on ``stream``, which it then owns and closes at its end. Should the
    thread not start, ``stream`` and the pipe that no reader owns yet (``unowned``) are
    closed here, so every output pipe of a child always has one owner (the review of #481)."""
    try:
        return _thread(reader, stream, *arguments, name=READER)
    except BaseException:
        for pipe in filter(None, (stream, unowned)):
            pipe.close()
        raise


class _Connection:
    """One ``remote_host run`` connection: its lines in ``lines``, its standard error kept,
    and its standard input open until ``stop``.

    The input is written through a descriptor of its own, in chunks, with no lock held
    while a chunk is written: a host that does not read blocks only the writer, never
    ``stop`` (the review of #481). ``stop`` closes the input at once when the writer is
    between writes, and otherwise when its write ends; killing ``ssh`` (the grace kill, or
    ``end``) ends a write that would never end."""

    def __init__(self, command: list[str], archive: bytes) -> None:
        framed = str(len(archive)).encode("ascii") + b"\n" + archive  # before ssh starts
        self.lines: queue.Queue[bytes | None] = queue.Queue(MAX_LINES_WAITING)
        self._unfollowed = threading.Event()  # nobody takes a line any more
        self.stderr = bytearray()
        self._state = threading.Lock()  # held only to read or change the three below
        self._writing = False
        self._input_open = False
        self._stopped = threading.Event()
        self._threads: list[threading.Thread] = []
        self.process = _start(command, lambda process: self._setup(process, framed), stdin=True)

    def _setup(self, process: subprocess.Popen[bytes], framed: bytes) -> subprocess.Popen[bytes]:
        """``_start``'s ``setup``: the readers, then this connection's own descriptor of the
        input, then the writer. Should any step raise, the writer is told to stop and the
        descriptor closed; ``_start`` kills ``ssh``, which ends the readers."""
        self.process = process
        try:
            self._threads.append(_own(process.stdout, process.stderr, self._read_lines))
            self._threads.append(_own(process.stderr, None, _keep_end, self.stderr))
            stdin = process.stdin
            assert stdin is not None
            self._input = os.dup(stdin.fileno())  # this connection's own; the file is closed
            self._input_open = True
            stdin.close()
            self._threads.append(_thread(self._send, framed, name=SENDER))
        except BaseException:
            self._unfollowed.set()
            self.stop()
            raise
        return process

    def _send(self, framed: bytes) -> None:
        """Writes the archive, then a line every ``HEARTBEAT_S`` until ``stop``: the
        host's lease (``remote_host``'s ``--lease``) stops a run whose input goes silent."""
        payload = framed
        while self._write(payload):  # bound: stop(), or the connection's end fails a write
            if self._stopped.wait(HEARTBEAT_S):  # wait: stop() or the next heartbeat
                break
            payload = b"\n"
        self._close_input()

    def _write(self, data: bytes) -> bool:
        """Writes ``data`` in chunks; ``False`` once stopped or when a write fails."""
        view = memoryview(data)
        while view:  # bound: the data's length; a failed write ends it
            with self._state:
                if self._stopped.is_set() or not self._input_open:
                    return False
                self._writing = True
            try:
                written = os.write(self._input, view[:WRITE_CHUNK])
            except OSError:  # the connection ended: the host or ssh has gone
                written = 0
            finally:
                with self._state:
                    self._writing = False
            if not written:
                return False
            view = view[written:]
        return True

    def _close_input(self) -> None:
        with self._state:
            if self._input_open and not self._writing:
                self._input_open = False
                os.close(self._input)

    def _read_lines(self, stdout: IO[bytes]) -> None:
        """Reads the lines to the connection's end, then closes standard output: only this
        thread closes it, so no read is ever cut under it (the review of #481). A line
        longer than ``MAX_LINE_BYTES`` comes in pieces, each a line that says nothing; a
        host that sends faster than its lines are followed waits (#561)."""
        with stdout, contextlib.suppress(OSError, ValueError):
            for line in iter(lambda: stdout.readline(MAX_LINE_BYTES), b""):
                self._leave(line)
        self._leave(None)

    def _leave(self, line: bytes | None) -> None:
        """Leaves ``line`` to be followed, once there is room; drops it after ``end``."""
        while not self._unfollowed.is_set():  # bound: the follower takes one, or ``end``
            with contextlib.suppress(queue.Full):
                self.lines.put(line, timeout=POLL_S)
                return

    def stop(self) -> None:
        """Closes standard input, so the host cancels the worker; never waits for a write
        in progress, whose end (or ``ssh``'s) closes it instead."""
        self._stopped.set()
        self._close_input()

    def end(self, wait_s: float) -> int | None:
        """Waits ``wait_s`` for the connection's end, then kills ``ssh`` and reaps it within
        ``wait_s``, then joins its threads within ``wait_s``: at most three times ``wait_s``
        in all. Its status."""
        self._unfollowed.set()
        status, _ = _supervise(self.process, limit_s=wait_s, kill_wait_s=wait_s)
        self.stop()
        _join_all(self._threads, wait_s)
        self._close_input()  # the writer has ended with ssh, if it was mid-write
        return status  # the readers close their own streams

    def error_text(self) -> str:
        return self.stderr.decode("utf-8", errors="replace")


def _keep_end(stream: IO[bytes], kept: bytearray) -> None:
    """Reads ``stream`` to its end, keeping its last ``STDERR_KEPT`` bytes, then closes it."""
    with stream, contextlib.suppress(OSError, ValueError):
        for chunk in iter(lambda: stream.read(4096), b""):  # bound: the child's end
            kept.extend(chunk)
            del kept[:-STDERR_KEPT]


def _thread(
    target: Callable[..., None], *arguments: object, name: str | None = None
) -> threading.Thread:
    thread = threading.Thread(target=target, args=arguments, daemon=True, name=name)
    thread.start()
    return thread


class _NotStarted(Exception):
    """``ssh`` could not be started, so nothing exists on the host."""


class _HostRun:
    """One call of ``run`` on the host: the ``ssh`` connection, which creates the host's
    folder, and that folder (reviews of #481). Used only as the context expression of a
    ``with`` (``tests/test_conventions.py`` checks it), so ownership starts where ``ssh``
    does: leaving the block by any way ends the connection (stop, kill, then ``end`` within
    the kill grace) unless ``end`` already did, and removes the host's folder unless the host
    has said that nothing of the run is there (``gone``: the results were sent back, or it
    refused the run), the removal's own failure only logged."""

    def __init__(self, run: RemoteRun, folder: str, command: list[str], archive: bytes) -> None:
        self._run = run
        self.folder = folder
        self.gone = False
        self._ended = False
        run.use_host_folder(folder)
        try:
            self.connection = _Connection(command, archive)
        except _NotStarted:  # nothing exists on the host
            run.leave_host_folder(folder)
            raise
        except BaseException:  # ssh had started, and is gone: the host may hold the folder
            run.remove_host_folder(folder)
            raise

    def __enter__(self) -> _HostRun:
        return self

    def __exit__(self, *raised: object) -> None:
        try:
            if not self._ended:
                self.connection.stop()
                _kill(self.connection.process)
                self.connection.end(self._run.kill_grace_s)
        finally:
            if self.gone:
                self._run.leave_host_folder(self.folder)
            else:
                self._run.remove_host_folder(self.folder)

    def end(self) -> int | None:
        """Waits for the connection's end (``_Connection.end``); its status."""
        self._ended = True
        return self.connection.end(self._run.kill_grace_s)


class _Stopped(Exception):
    """The run must stop (``reason``: ``"cancel"`` or ``"time"``) while its results are
    brought back."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _move(source: str, target: str) -> None:
    """Puts a received file in the workdir, which is in the same run folder: a rename takes
    no time or space, however large the file (review of #721)."""
    move(Path(source), Path(target))


class RemoteRun(LocalRun):
    """A run whose ``run`` step goes to the remote host; otherwise a ``LocalRun``."""

    _runs_here = False

    def __init__(self, remote: RemoteTarget, workers: int, local: LocalRunArguments) -> None:
        self._remote = remote
        self._workers = workers
        self._calls = 0
        super().__init__(*local)
        self.log(
            f"remote host {remote.host.destination}, {workers} worker(s); the memory limit "
            "is not enforced on the host, only on the run's driver on this machine"
        )

    def manifest_target(self) -> str:
        return "remote"

    def manifest_host(self) -> str:
        return self._remote.host.destination

    def run_workers(self) -> int:
        return self._workers

    def execute(self) -> JobState:
        """``LocalRun.execute``, once what earlier runs left on the host is removed: while the
        run is ``queued``, so that its time limit has not begun and a cancel ends it at once."""
        if self.state == "queued":
            self._remove_leftovers()
        return super().execute()

    def _remove_leftovers(self) -> None:
        """Removes the folders that earlier runs left on this host, all within
        ``REMOVE_TIMEOUT_S`` and the graces of the last one. What still stays is tried again
        by the next run; nothing that fails here fails this one."""
        ends = time.monotonic() + REMOVE_TIMEOUT_S
        try:
            for folder in self._remote.folders.leftovers(self._remote.host.destination):
                left = ends - time.monotonic()
                if left <= 0 or self._cancel.is_set():
                    return
                why = self._ask_to_remove(
                    folder, left, lambda: "cancelled" if self._cancel.is_set() else None
                )
                if why is None:
                    self.leave_host_folder(folder)
                    self.log(f"removed the remote folder {folder}, which an earlier run left")
                else:
                    self.log(f"the remote folder {folder} of an earlier run stays: {why}")
        except Exception as problem:  # broad: this run does not depend on it
            self.log(f"the remote folders of earlier runs were not removed: {problem!r}")

    def _host_folder(self) -> str:
        return f"{self._remote.host.folder.rstrip('/')}/{self.run_id}/{self._calls}"

    def _run_worker(self, workdir: Path) -> tuple[Issue, str] | None:
        """``run`` in ``workdir`` on the host: the issue and the details for ``log.txt``
        when it failed, otherwise ``None`` (finished, with ``workdir`` holding the results,
        or cancelled)."""
        self._calls += 1
        folder = self._host_folder()
        archive = pack({"manifest.json": self.folder / "manifest.json", "engine": workdir})
        arguments = ["run", folder, "--workers", str(self._workers)]
        arguments += ["--grace", str(self._target.cancel_grace_s)]
        # The host's own bound (review of #453): what is left of the time limit plus a margin.
        left = self._target.limits.time_s - (time.monotonic() - self._started_at)
        arguments += ["--deadline", f"{max(left, 0.0) + DEADLINE_MARGIN_S:.3f}"]
        command = self._remote.ssh.command(self._remote.host, arguments)
        try:
            with _HostRun(self, folder, command, archive) as host:
                self.log(f"remote worker started in {folder}")
                return self._through(host, workdir)
        except _NotStarted:
            return engine_error(self._adapter.name), "ssh could not be started"

    def _through(self, host: _HostRun, workdir: Path) -> tuple[Issue, str] | None:
        """Follows the connection to its end and brings the results back when the worker
        finished; the failure, if any. ``host`` ends the connection and removes the host's
        folder on every way out."""
        connection = host.connection
        try:
            issue, exceeded = self._follow(connection)
        except BaseException:
            self._cancel.set()  # the run stops; _HostRun ends ssh and the host's worker
            raise
        status = host.end()
        # The host refused the run and holds nothing of it; a folder of that name is another's.
        host.gone = status == EXIT_USAGE
        # Before the log says that it ended, as for a worker here (``_in_worker_with``).
        failure = self._outcome(status, issue, exceeded, connection.error_text())
        self.log(f"remote worker ended, exit status {status}")
        if failure is None and status == EXIT_DONE and not self._cancel.is_set():
            failure, host.gone = self._fetch(host.folder, workdir)
        return failure

    def _follow(self, connection: _Connection) -> tuple[Issue | None, str | None]:
        """Reads the connection's lines until it ends; the issue line's issue, if any, and
        the limit exceeded. A cancel or the limit closes its input, and after the grace
        ``ssh`` is ended."""
        issue: Issue | None = None
        stopped_at: float | None = None
        exceeded: str | None = None
        while True:  # bound: the connection's end; a stop ends ssh after the grace
            try:
                line = connection.lines.get(timeout=POLL_S)
            except queue.Empty:
                line = b""
            if line is None:
                return issue, exceeded
            issue = self._read_line(line) or issue
            self._each_round()
            clock = time.monotonic()
            if exceeded is None and stopped_at is None:
                elapsed = clock - self._started_at
                exceeded = limit_exceeded(self._target.limits, elapsed_s=elapsed, memory_bytes=None)
            self._driver_lost()  # which sets the token when it is
            if stopped_at is None and (exceeded is not None or self._cancel.is_set()):
                self.log(
                    "stopping the remote worker"
                    + (f": {exceeded} limit exceeded" if exceeded else "")
                )
                self._cancel.set()
                connection.stop()
                stopped_at = clock
            if stopped_at is not None and clock - stopped_at > self._target.cancel_grace_s:
                _kill(connection.process)

    def _read_line(self, line: bytes) -> Issue | None:
        """A progress line is reported; an issue line's issue is returned. A line that holds
        neither is left out."""
        try:
            data = read_json(line) if line.strip() else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return None
        if data.get("type") == "progress":
            fraction, message = real_in(data.get("fraction"), 0.0, 1.0), data.get("message")
            if fraction is not None and isinstance(message, str):  # the review of #481
                self._report_progress(fraction, message, read_live(data.get("live")))
            return None
        return Issue.from_found(data.get("issue")) if data.get("type") == "issue" else None

    def _outcome(
        self, status: int | None, issue: Issue | None, exceeded: str | None, errors: str
    ) -> tuple[Issue, str] | None:
        """What the connection's end means: as ``LocalRun._failure`` for a local worker."""
        engine = self._adapter.name
        if self._driver_failure is not None:
            return self._driver_failure
        if exceeded is not None:
            return limit_issue(exceeded, self._target.limits), f"{exceeded} limit exceeded"
        if status == EXIT_ISSUE and issue is not None:
            return issue, f"run stopped with {issue.code}:\n{errors}"
        if status == EXIT_DONE or self._cancel.is_set():
            return None  # finished, or cancelled: whatever ended the connection
        if status == SSH_FAILED:
            return engine_error(engine), "the SSH connection failed:\n" + errors
        return engine_error(engine), f"the remote worker ended with status {status}:\n{errors}"

    def _fetch(self, folder: str, workdir: Path) -> tuple[tuple[Issue, str] | None, bool]:
        """Brings ``engine/`` back into ``workdir``: E190 when it cannot, and whether the
        host sent it (``send`` removes the host's folder once it has)."""
        command = self._remote.ssh.command(self._remote.host, ["send", folder])
        sent = False
        # On disk, not in memory: it may be as large as ``ARCHIVE_LIMIT`` (#561).
        archive = self.folder / RECEIVED_ARCHIVE
        try:
            status, errors = self._download(command, archive)
            if status != 0:
                raise OSError(f"status {status}: " + errors.decode("utf-8", errors="replace"))
            sent = True
            self._place(archive, workdir)
        except _Stopped as stopped:
            self._cancel.set()  # the run is stopping: what follows is bounded as a stop
            self.log(f"bringing the results back was stopped: {stopped.reason}")
            if stopped.reason == "time":
                return (limit_issue("time", self._target.limits), "time limit exceeded"), sent
            return None, sent  # a cancel: the run ends cancelled
        except Exception as problem:
            return (self._error(), f"bringing the results back failed: {problem!r}"), sent
        finally:
            with contextlib.suppress(OSError):  # as ``remove_tree`` does
                remove(archive)
        self.log("remote results received")
        return None, True

    def _place(self, archive: Path, workdir: Path) -> None:
        """Unpacks ``archive`` and moves its ``engine/`` into ``workdir``. Raises ``_Stopped``
        between two reads or two files once the run must stop."""
        received = self.folder / RECEIVED_FOLDER

        def go_on() -> None:
            reason = self._stop_reason()
            if reason is not None:
                raise _Stopped(reason)

        def move(source: str, target: str) -> None:
            go_on()
            _move(source, target)

        try:
            with archive.open("rb") as file:
                unpack(file, received, go_on)
            shutil.copytree(received / "engine", workdir, dirs_exist_ok=True, copy_function=move)
        finally:  # nothing of a failed transfer stays in the run folder
            remove_tree(received)

    def _download(self, command: list[str], archive: Path) -> tuple[int, bytes]:
        """Runs ``send`` into ``archive``, supervised like the run itself (the review of #481):
        its status and standard error. Raises ``_Stopped`` when a cancel or the time limit
        stopped it, ssh then killed and reaped within the kill grace. A download
        longer than ``TRANSFER_TIMEOUT_S`` raises ``TimeoutError``, and one larger than
        ``ARCHIVE_LIMIT``, or that the disk does not take, ``OSError``."""
        with archive.open("wb") as file:
            output = _Output(file, ARCHIVE_LIMIT)
            status, reason, errors = _run_to_end(
                command,
                output,
                limit_s=TRANSFER_TIMEOUT_S,
                stop=self._stop_reason,
                kill_wait_s=self._target.kill_grace_s,
            )
        if output.problem is not None and reason == output.problem:
            raise OSError(output.problem) from output.failure
        if reason == "timeout":
            raise TimeoutError(f"the download took more than {TRANSFER_TIMEOUT_S:g} s")
        if reason is not None:
            raise _Stopped(reason)
        if not output.whole:  # an archive cut between two files would unpack
            raise OSError("ssh ended, and its output did not")
        return status or 0, errors

    def _stop_reason(self) -> str | None:
        """Why the run must stop now, if it must: ``"time"`` or ``"cancel"``."""
        elapsed = time.monotonic() - self._started_at
        if limit_exceeded(self._target.limits, elapsed_s=elapsed, memory_bytes=None):
            return "time"
        return "cancel" if self._driver_lost() or self._cancel.is_set() else None

    def _stopping_for(self, budget_s: float) -> Callable[[], str | None]:
        """A ``stop`` for ``_supervise`` that names a reason once a cancel or the time limit
        has stood for ``budget_s``: a stop that comes during a removal shortens it to what a
        stopped run's removal gets (the review of #481)."""
        since: list[float] = []

        def stop() -> str | None:
            if self._stop_reason() is None:
                return None
            since[:1] = since[:1] or [time.monotonic()]
            spent = time.monotonic() - since[0]
            return f"stopped for {budget_s:g} s" if spent >= budget_s else None

        return stop

    def stop_bound_s(self) -> float:
        """How long a remote run may take to end once stopped (a cancel or the time limit):
        the cancel grace, three kill graces (the connection), ``REMOVE_WHEN_STOPPED_S`` and two
        more (the removal's kill and its readers)."""
        target = self._target
        return target.cancel_grace_s + 5 * target.kill_grace_s + REMOVE_WHEN_STOPPED_S

    @property
    def kill_grace_s(self) -> float:
        """How long the connection may take to end once told to."""
        return self._target.kill_grace_s

    def use_host_folder(self, folder: str) -> None:
        """Writes ``folder`` down before the host makes it (``HostFolders``)."""
        self._remote.folders.use(self._remote.host.destination, folder)

    def leave_host_folder(self, folder: str) -> None:
        """Nothing of a run is in ``folder`` on the host any more."""
        self._remote.folders.leave(folder, removed=True)

    def remove_host_folder(self, folder: str) -> None:
        """``_remove``, for ``_HostRun``."""
        self._remove(folder)

    def _remove(self, folder: str) -> None:
        """Removes the host's folder, as far as the host can be reached within
        ``REMOVE_TIMEOUT_S``, or ``REMOVE_WHEN_STOPPED_S`` when the run is being stopped (a
        cancel, the time limit, a failure here), then a kill grace for its kill and one for
        its readers, so a stop's time stays bounded; a failure is logged, never raised, so it
        hides no error of the run's own, and the next run on this host tries again."""
        stopping = self._cancel.is_set()
        limit = REMOVE_WHEN_STOPPED_S if stopping else REMOVE_TIMEOUT_S
        stop = (lambda: None) if stopping else self._stopping_for(REMOVE_WHEN_STOPPED_S)
        try:
            why = self._ask_to_remove(folder, limit, stop)
        except Exception as problem:  # broad: the run's own outcome or error must stand
            why = repr(problem)
        self._remote.folders.leave(folder, removed=why is None)
        if why is not None:
            self.log(
                f"the remote folder {folder} was not removed: {why}\n"
                "the next run on this host removes it"
            )

    def _ask_to_remove(
        self, folder: str, limit_s: float, stop: Callable[[], str | None]
    ) -> str | None:
        """Asks the host to remove ``folder``; why it is not known to be gone, or ``None``."""
        command = self._remote.ssh.command(self._remote.host, ["remove", folder])
        ignored = _Output(io.BytesIO(), MAX_ANSWER_BYTES)
        grace = self._target.kill_grace_s
        status, reason, errors = _run_to_end(
            command, ignored, limit_s=limit_s, stop=stop, kill_wait_s=grace
        )
        if reason is None and status != 0:
            return f"status {status}: " + errors.decode("utf-8", errors="replace").strip()
        return reason
