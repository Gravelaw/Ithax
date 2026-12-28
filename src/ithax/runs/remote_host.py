"""The remote host's side of the ``remote`` run target (spec 1 "Run targets"; M22, #433).

The service reaches a host with the system's ``ssh`` and runs this module there, as
``python -m ithax.runs.remote_host <command>``
(``docs/decisions/2026-12-06-remote-target-readings.md``). Every folder is a path on the
host; ``~`` is the remote user's home, and a relative path is taken from the folder ``ssh``
starts in (the home folder).

- ``check``: prints ``{"product_version", "code_sha256", "engines", "cores"}`` as one JSON line:
  this host's Ithax version and the digest of its code, its installed
  engine adapters with their versions, and its processor count. The service compares the
  versions and the digest with its own before it creates a run.
- ``run <folder> [--workers N] [--grace S] [--lease L] [--deadline D]``: reads one archive
  from standard input, the length in bytes as decimal digits and a newline, then a tar
  archive of that length holding ``manifest.json`` and ``engine/``, and extracts it into
  ``<folder>``, which must not exist yet. It then runs ``python -m ithax.runs.worker
  <folder>/engine --workers N``, whose progress and issue lines and exit status pass through
  unchanged, in a process group of its own. It stops the worker when standard input ends
  (the service cancelled the run, or the connection or the service went), when standard
  input stays silent for longer than ``L`` seconds (default 60; the service writes a line
  every few seconds, so a connection that dropped without closing is noticed), when ``D``
  seconds have passed since it started (the service's time limit plus a margin; default 8
  days), or when this process gets SIGTERM, SIGINT or SIGHUP: it creates ``CANCEL`` in
  ``engine/``, gives the worker ``S`` seconds (default 5, the cancel grace) and then kills
  it. Every numeric option is checked (``NUMBER_OPTIONS``) before anything is received. The
  worker's group is ended whenever the worker
  ends, so nothing an engine started outlives the run. Unless the worker finished (status 0),
  nobody fetches its results, so ``run`` removes the ``<folder>`` it made (#666).
- ``send <folder>``: writes ``<folder>/engine/`` to standard output as a tar archive whose
  members are under ``engine/``, then removes ``<folder>``.
- ``remove <folder>``: removes ``<folder>`` and everything in it, if it exists; status 1 when
  something of it stays.

Archives are extracted with ``tarfile``'s ``data`` filter, which refuses absolute paths,
``..``, links that leave the folder and device files. Exit statuses: the worker's own for
``run`` (``EXIT_USAGE``, 2, when the archive or the folder cannot be used, and then nothing
of the run is left there), 0 for the other
commands, and 2 when their arguments or folders cannot be used.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import io
import os
import re
import signal
import subprocess
import sys
import tarfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, TextIO

import ithax
from ithax.code_digest import code_sha256
from ithax.files import remove_tree
from ithax.runs.exit_codes import CANCEL_FILE, EXIT_DONE, EXIT_ERROR, EXIT_USAGE
from ithax.runs.groups import end_group
from ithax.strict_json import json_text, real_in, whole_in

if TYPE_CHECKING:
    from ithax.engines.adapter import EngineAdapter

__all__ = [
    "ARCHIVE_LIMIT",
    "CANCEL_GRACE_S",
    "EXIT_KILLED",
    "KILL_WAIT_S",
    "LEASE_S",
    "MAX_DEADLINE_S",
    "MAX_HEADER_BYTES",
    "MAX_MEMBER_DEPTH",
    "NUMBER_OPTIONS",
    "STOP_SIGNALS",
    "check_line",
    "layout_problem",
    "main",
    "member_problem",
    "pack",
    "read_archive",
    "run_worker",
    "unpack",
]

#: The largest archive ``run`` accepts: 4 GiB.
ARCHIVE_LIMIT = 2**32
#: The most of an archive that may be headers: names, sizes and extended headers, which
#: ``tarfile`` holds in memory while the files' contents go to disk (#561). A member takes at
#: least 512 bytes, so it also bounds how many there are: 10,922 as ``pack`` writes them.
MAX_HEADER_BYTES = 16 * 2**20
#: The most names in a member's path, ``engine`` and its own included: ``shutil`` and ``tarfile``
#: walk what was unpacked by calling themselves once a level (review of #721). The product's
#: engines write at most a few.
MAX_MEMBER_DEPTH = 32
#: How long a cancelled worker may take to stop before its group is ended (spec 1's
#: cancel grace).
CANCEL_GRACE_S = 5.0
#: How long the group's members may take to end after SIGTERM, and after SIGKILL.
KILL_WAIT_S = 2.0
#: How long ``run``'s input may stay silent before the run is stopped: the service writes a
#: line at least every few seconds while it runs (the review of #448).
LEASE_S = 60.0
#: The longest ``--grace`` or ``--lease``: a day (finite, so every wait ends).
MAX_WAIT_S = 24 * 3600.0  # unit factor: a constant
#: The longest ``--deadline``: 8 days, beyond the service's longest time limit (7 days).
MAX_DEADLINE_S = 8 * 24 * 3600.0  # unit factor: a constant
#: The most ``--workers``.
MAX_WORKERS = 1024


@dataclass(frozen=True)
class _NumberRule:
    """A numeric option of ``run``: whole or not, its bounds, its default and its words."""

    whole: bool
    minimum: float
    maximum: float
    above_minimum: bool
    default: str
    words: str


#: Every numeric option of ``run``, each checked by ``strict_json`` before anything starts.
NUMBER_OPTIONS: Mapping[str, _NumberRule] = {
    "workers": _NumberRule(
        True, 1, MAX_WORKERS, False, "1", f"a whole number from 1 to {MAX_WORKERS}"
    ),
    "grace": _NumberRule(False, 0.0, MAX_WAIT_S, False, "5", "seconds from 0 to a day"),
    "lease": _NumberRule(False, 0.0, MAX_WAIT_S, True, "60", "seconds above 0, at most a day"),
    "deadline": _NumberRule(
        False, 0.0, MAX_DEADLINE_S, True, str(MAX_DEADLINE_S), "seconds above 0, at most 8 days"
    ),
}


#: The only spellings a numeric option takes (the review of #453): ASCII digits, an optional
#: fraction and exponent, no sign, space or other script's digits, at most 32 characters.
_WHOLE_TEXT = re.compile(r"[0-9]{1,18}")
_REAL_TEXT = re.compile(r"(?=.{1,32}\Z)[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]{1,3})?")


def _number(name: str, text: str) -> float | None:
    """The value of numeric option ``name`` given as ``text``, or ``None`` when it is not
    spelled as ``_WHOLE_TEXT`` or ``_REAL_TEXT`` or is not within the option's bounds
    (``strict_json.whole_in`` and ``real_in``). Only these spellings reach a conversion, so
    no text makes it raise."""
    rule = NUMBER_OPTIONS[name]
    if rule.whole:
        if not _WHOLE_TEXT.fullmatch(text):
            return None
        found = whole_in(int(text), int(rule.minimum), int(rule.maximum))
        return None if found is None else float(found)
    if not _REAL_TEXT.fullmatch(text):
        return None
    return real_in(float(text), rule.minimum, rule.maximum, above_minimum=rule.above_minimum)


#: How often ``run`` looks at the worker and at its input.
POLL_S = 0.05
#: The exit status of ``run`` when its worker outlived SIGKILL (128 + 9, as a shell says).
EXIT_KILLED = 137
#: The most digits of an archive's length.
_LENGTH_DIGITS = 12


def check_line(adapters: Mapping[str, EngineAdapter] | None = None) -> str:
    """The ``check`` command's line: this host's Ithax version and code, engines and
    cores."""
    # Only here: run, send and remove need no engine, and loading the model layer was most of
    # their start, against a removal's 5 s (#574).
    from ithax.engines.registry import installed_adapters

    found = installed_adapters() if adapters is None else adapters
    report = {
        "product_version": ithax.__version__,
        "code_sha256": code_sha256(),
        "engines": {name: adapter.version for name, adapter in sorted(found.items())},
        "cores": os.cpu_count() or 1,
    }
    return json_text(report, ascii_only=True)


def read_archive(stream: BinaryIO) -> bytes:
    """One archive from ``stream``: its length as decimal digits and a newline, then that
    many bytes. Raises ``ValueError`` for a length that cannot be used or a short archive."""
    header = stream.readline(_LENGTH_DIGITS + 1)
    digits = header.rstrip(b"\n")
    if not header.endswith(b"\n") or not digits.isdigit():
        raise ValueError("the archive's length is not a whole number on a line of its own")
    length = int(digits)
    if length > ARCHIVE_LIMIT:
        raise ValueError(f"the archive is longer than {ARCHIVE_LIMIT:,} bytes")
    data = stream.read(length)
    if len(data) != length:
        raise ValueError(f"the archive ended after {len(data):,} of {length:,} bytes")
    return data


def member_problem(member: tarfile.TarInfo) -> str | None:
    """Why a member of a run's archive is refused, or ``None``: only files and folders,
    under a relative name of printable text that names no ``..`` and decodes from UTF-8
    (the review of #453), of at most ``MAX_MEMBER_DEPTH`` names. Stricter than ``tarfile``'s
    ``data`` filter, which would rewrite an absolute name into the folder and take links, so
    nothing is ever rewritten."""
    name = member.name
    if not (member.isfile() or member.isdir()):
        return f"{name!r} is neither a file nor a folder"
    if member.issparse():  # it can state any size, whatever the archive's own (#561)
        return f"{name!r} is a sparse file"
    if not name or name.startswith("/") or ".." in name.split("/"):
        return f"{name!r} is not a plain relative name"
    if not name.isprintable() or any("\udc80" <= char <= "\udcff" for char in name):
        return f"{name!r} is not printable UTF-8 text"
    if name.count("/") >= MAX_MEMBER_DEPTH:
        return f"{name!r} is nested deeper than {MAX_MEMBER_DEPTH} names"
    return None


def _strict(member: tarfile.TarInfo, path: str) -> tarfile.TarInfo:
    """The extraction filter: ``member_problem``, then ``tarfile``'s ``data`` filter."""
    problem = member_problem(member)
    if problem is not None:
        raise tarfile.FilterError(problem)
    return tarfile.data_filter(member, path)


def _span_problem(member: tarfile.TarInfo, following: int) -> str | None:
    """Why the size of ``member`` is refused, or ``None``: what it states is what the archive
    holds between its header and the next one, at ``following``, and nothing for a folder.
    An extended header can state another size in several ways (``size``,
    ``GNU.sparse.realsize``), so the numbers are judged, not the keys (review of #721)."""
    blocks = -(-member.size // tarfile.BLOCKSIZE)
    if member.size < 0 or member.offset_data + blocks * tarfile.BLOCKSIZE != following:
        return f"{member.name!r} states a size that is not its own in the archive"
    return None


def _for_every_member(block: bytes) -> bool:
    """Whether ``block`` is a global extended header, by its type and its checksum."""
    if len(block) != tarfile.BLOCKSIZE or block[156:157] != tarfile.XGLTYPE:
        return False
    try:
        tarfile.TarInfo.frombuf(block, "utf-8", "surrogateescape")
    except tarfile.HeaderError:  # text of a longer header that only looks like one
        return False
    return True


class _HeaderReads(io.BufferedIOBase):
    """``file`` as ``tarfile`` reads it: until ``whole`` is set, at most ``MAX_HEADER_BYTES``
    are read, a read that would pass them is refused before it is made, and so is a header
    that speaks for every member: ``tarfile`` copies it into each, and ``pack`` writes none.
    ``go_on`` is called before every read."""

    def __init__(self, file: BinaryIO, go_on: Callable[[], None]) -> None:
        self._file = file
        self._go_on = go_on
        self._left = MAX_HEADER_BYTES
        self.whole = False

    def read(self, size: int | None = -1, /) -> bytes:
        self._go_on()
        if not self.whole:
            if size is None or size < 0 or size > self._left:
                raise tarfile.ReadError(f"its headers take more than {MAX_HEADER_BYTES:,} bytes")
            self._left -= size
        data = self._file.read(-1 if size is None else size)
        if not self.whole and _for_every_member(data):
            raise tarfile.ReadError("it has a header for every member")
        return data

    def seek(self, offset: int, whence: int = io.SEEK_SET, /) -> int:
        return self._file.seek(offset, whence)

    def tell(self) -> int:
        return self._file.tell()


def _no_stop() -> None:
    """``unpack``'s ``go_on`` when nothing stops it."""


def unpack(file: BinaryIO, folder: Path, go_on: Callable[[], None] = _no_stop) -> None:
    """Extracts the uncompressed tar archive ``file`` into ``folder``, every member through
    ``member_problem`` and ``tarfile``'s ``data`` filter. Every header is read first, within
    ``MAX_HEADER_BYTES``, and nothing is written when one is refused. Each member's data is
    its own (``_span_problem``), so what is written is no larger than the archive, whose own
    size the caller bounds. ``go_on`` is called before every read and every member, and stops
    the work by raising. Raises when it cannot: a hostile archive can make ``tarfile`` raise
    many kinds of exception (``_receive`` takes them all)."""
    reads = _HeaderReads(file, go_on)

    def checked(member: tarfile.TarInfo, path: str) -> tarfile.TarInfo:
        go_on()
        return _strict(member, path)

    with tarfile.open(fileobj=reads, mode="r:") as archive:
        end = 0
        for member in archive:  # bound: MAX_HEADER_BYTES
            end = archive.offset
            problem = member_problem(member) or _span_problem(member, end)
            if problem is not None:
                raise tarfile.FilterError(problem)
        # ``tarfile`` takes a header it cannot read, after the first, as the archive's end.
        reads.seek(end)
        if reads.read(tarfile.BLOCKSIZE) != bytes(tarfile.BLOCKSIZE):
            raise tarfile.ReadError("it does not end after its last member")
        reads.whole = True
        archive.extractall(folder, filter=checked)


def pack(members: Mapping[str, Path]) -> bytes:
    """A tar archive of each path (a file, or a folder with everything in it) under its
    name."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:") as archive:
        for name, path in members.items():
            archive.add(path, arcname=name)
    return buffer.getvalue()


def _host_folder(text: str) -> Path:
    return Path(os.path.expanduser(text))


#: The signals that stop a run as the end of its input does.
STOP_SIGNALS = tuple(
    getattr(signal, name) for name in ("SIGTERM", "SIGINT", "SIGHUP") if hasattr(signal, name)
)


class _Stop:
    """Every way a remote run is told to stop, in one place (the review of #453): the end
    of its input (a cancel, a closed connection or a stopped service), its input silent for
    longer than ``lease_s`` (a connection dropped without being closed, which sshd may never
    notice), the run's own deadline (``deadline_s`` from the start: the service's time limit
    plus a margin, so a service that is wedged but still writing cannot keep a run going),
    and SIGTERM, SIGINT or SIGHUP to this process. Each sets ``event`` with a ``reason``, a
    signal at the next ``due``; ``run_worker`` then cancels the worker and ends its group."""

    def __init__(
        self,
        lease_s: float,
        deadline_s: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.event = threading.Event()
        self.reason = ""
        self._caught = ""
        self._lease_s = lease_s
        self._clock = clock
        self._heard = clock()
        self._deadline_s = deadline_s or MAX_DEADLINE_S
        self._ends = self._heard + self._deadline_s

    def set(self, reason: str) -> None:
        if not self.event.is_set():
            self.reason = reason
            self.event.set()

    def due(self) -> bool:
        """Whether the run must stop: told to, by a signal, its input silent past the lease,
        or past its deadline."""
        now = self._clock()
        if self._caught:
            self.set(self._caught)
        elif now > self._ends:
            self.set(f"the deadline of {self._deadline_s:g} s passed")
        elif now - self._heard > self._lease_s:
            self.set(f"no input for {self._lease_s:g} s")
        return self.event.is_set()

    def watch(self, stream: BinaryIO) -> threading.Thread:
        """A thread that reads ``stream`` to its end; each read renews the lease. A stream
        with a file descriptor is read through it, without the buffered stream's lock, which
        a thread still reading would hold while the interpreter shuts down."""
        thread = threading.Thread(
            target=self._drain, args=(stream,), name="ithax-remote-input", daemon=True
        )
        thread.start()
        return thread

    def _drain(self, stream: BinaryIO) -> None:
        with contextlib.suppress(OSError, ValueError):  # a closed stream is an end too
            try:
                descriptor = stream.fileno()
            except (OSError, ValueError):  # no descriptor: an in-memory stream
                read: Callable[[], bytes] = functools.partial(stream.read, 4096)
            else:
                read = functools.partial(os.read, descriptor, 4096)
            while read():  # bound: the stream's end
                self._heard = self._clock()
        self.set("the input ended")

    @contextlib.contextmanager
    def on_signals(self) -> Iterator[None]:
        """While inside, ``STOP_SIGNALS`` set the stop instead of ending this process,
        whose worker would outlive it; the previous handlers come back after."""
        previous: dict[int, Any] = {}
        try:
            for number in STOP_SIGNALS:
                with contextlib.suppress(ValueError):  # not the main thread: none to set
                    previous[number] = signal.signal(number, self._on_signal)
            yield
        finally:
            for number, handler in previous.items():
                signal.signal(number, handler)

    def _on_signal(self, number: int, _frame: object) -> None:
        # Not ``set``: this runs on the thread that waits for ``event``, maybe while that holds
        # the event's lock, which it would then wait for without end.
        self._caught = f"signal {signal.Signals(number).name}"


def _start_worker(engine: Path, workers: int) -> subprocess.Popen[bytes]:
    """The command-line worker, leading a process group of its own where there are any."""
    command = [sys.executable, "-m", "ithax.runs.worker", str(engine), "--workers", str(workers)]
    if hasattr(os, "setpgid"):
        return subprocess.Popen(command, process_group=0)
    return subprocess.Popen(command)  # pragma: no cover - Windows has no process groups


def run_worker(
    engine: Path,
    workers: int,
    grace_s: float,
    stream: BinaryIO,
    log: Callable[[str], None],
    lease_s: float = LEASE_S,
    deadline_s: float = 0.0,
) -> int:
    """Runs the worker in ``engine`` until it ends; a stop (``_Stop``: the end of
    ``stream``, ``stream`` silent for ``lease_s``, ``deadline_s`` from the start (0: the
    longest, ``MAX_DEADLINE_S``), or a stop signal) cancels it. Returns its exit status, 128
    plus the signal's number for a worker a signal ended."""
    stop = _Stop(lease_s, deadline_s)
    with stop.on_signals():
        worker = _start_worker(engine, workers)
        try:  # nothing between: whatever fails from here on ends the worker (#698)
            stop.watch(stream)
            while worker.poll() is None:  # bound: the worker's end; a stop ends it
                if stop.event.wait(POLL_S) or stop.due():
                    log(f"stopping the worker: {stop.reason}")
                    _cancel(worker, engine, grace_s)
                    break
            return _status(worker.returncode)
        finally:
            end_group(worker.pid, KILL_WAIT_S, KILL_WAIT_S, log)
            worker.poll()  # reaps one that ``end_group`` ended


def _cancel(worker: subprocess.Popen[bytes], engine: Path, grace_s: float) -> None:
    """The input ended: ``CANCEL``, then ``grace_s`` for the worker to stop, then SIGKILL
    and a bounded wait."""
    # A workdir that went away cannot stop the stop: the worker is killed after the grace.
    with contextlib.suppress(OSError):
        (engine / CANCEL_FILE).touch()
    try:
        worker.wait(grace_s)
    except subprocess.TimeoutExpired:
        worker.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):  # left to end_group's report
            worker.wait(KILL_WAIT_S)


def _status(code: int | None) -> int:
    if code is None:  # it outlived SIGKILL: no status to pass on
        return EXIT_KILLED
    return 128 - code if code < 0 else code


def layout_problem(folder: Path) -> str | None:
    """What makes a received run unusable, or ``None``: ``engine/`` must be a folder and
    ``manifest.json`` a file, neither a link (the review of #453)."""
    engine, manifest = folder / "engine", folder / "manifest.json"
    if engine.is_symlink() or not engine.is_dir():
        return "it holds no engine/ folder"
    if manifest.is_symlink() or not manifest.is_file():
        return "it holds no manifest.json file"
    return None


def _receive(stdin: BinaryIO, folder: Path) -> str | None:
    """Reads the run's archive from ``stdin`` into ``folder``, which must not exist, and
    checks its layout; what went wrong, or ``None``. A folder made here is removed again
    when anything is wrong, so nothing of an unusable run is left and nothing starts."""
    made = False
    problem: str | None = "it was not received"
    try:
        data = read_archive(stdin)
        folder.mkdir(parents=True)
        made = True
        unpack(io.BytesIO(data), folder)
        problem = layout_problem(folder)
    # Broad on purpose (the review of #453): the archive is hostile input, and tarfile
    # raises ValueError, KeyError, OSError, EOFError, UnicodeError and its own errors for
    # one; whatever it raises is the refusal. KeyboardInterrupt and SystemExit pass.
    except Exception as refused:
        problem = f"{type(refused).__name__}: {refused}"
    finally:
        left = made and problem is not None and not remove_tree(folder)
    if left:  # not status 2, which says that nothing of the run is here
        raise OSError(f"{folder} could not be removed, after: {problem}")
    return problem


def _run(arguments: argparse.Namespace, stdin: BinaryIO, err: TextIO) -> int:
    folder = _host_folder(arguments.folder)
    numbers = {name: _number(name, getattr(arguments, name)) for name in NUMBER_OPTIONS}
    refused = [name for name, value in numbers.items() if value is None]
    if refused:
        for name in refused:
            print(f"--{name} must be {NUMBER_OPTIONS[name].words}", file=err)
        return EXIT_USAGE
    workers, grace, lease, deadline = (numbers[name] for name in NUMBER_OPTIONS)
    assert workers is not None and grace is not None and lease is not None
    assert deadline is not None
    problem = _receive(stdin, folder)
    if problem is not None:
        print(f"cannot receive the run into {folder}: {problem}", file=err)
        return EXIT_USAGE
    log = functools.partial(print, file=err, flush=True)
    engine = folder / "engine"
    status = EXIT_ERROR
    try:
        status = run_worker(engine, int(workers), grace, stdin, log, lease, deadline)
    finally:
        # Nobody fetches the results of a run that did not finish, and the service may be gone.
        if status != EXIT_DONE and not remove_tree(folder):
            status = EXIT_ERROR if status == EXIT_USAGE else status  # 2: nothing is left here
            log(f"{folder} could not be removed")
    return status


def _send(arguments: argparse.Namespace, stdout: BinaryIO, err: TextIO) -> int:
    folder = _host_folder(arguments.folder)
    if not (folder / "engine").is_dir():
        print(f"{folder / 'engine'} is not a folder", file=err)
        return EXIT_USAGE
    stdout.write(pack({"engine": folder / "engine"}))
    stdout.flush()
    if not remove_tree(folder):  # the service then asks for its removal
        raise OSError(f"{folder} could not be removed")
    return 0


def _remove(arguments: argparse.Namespace, err: TextIO) -> int:
    folder = _host_folder(arguments.folder)
    if remove_tree(folder):
        return 0
    print(f"{folder} could not be removed", file=err)
    return EXIT_ERROR


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ithax.runs.remote_host",
        description="The remote host's side of Ithax's remote run target.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="print this host's Ithax version, engines and cores")
    run = commands.add_parser("run", help="receive a run on standard input and run it")
    run.add_argument("folder")
    for name, rule in NUMBER_OPTIONS.items():
        # Text, checked by _number: argparse's float() takes nan and inf (review of #453).
        run.add_argument(f"--{name}", default=rule.default, help=rule.words)
    commands.add_parser("send", help="write engine/ to standard output").add_argument("folder")
    commands.add_parser("remove", help="remove a run's folder").add_argument("folder")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None,
    stderr: TextIO | None = None,
    adapters: Mapping[str, EngineAdapter] | None = None,
) -> int:
    """``python -m ithax.runs.remote_host``; returns the exit status. The streams default
    to the process's own, and ``adapters`` to the installed adapters."""
    into = sys.stdin.buffer if stdin is None else stdin
    out = sys.stdout.buffer if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    arguments = _parser().parse_args(argv)
    if arguments.command == "check":
        out.write((check_line(adapters) + "\n").encode("ascii"))
        out.flush()
        return 0
    if arguments.command == "run":
        return _run(arguments, into, err)
    if arguments.command == "send":
        return _send(arguments, out, err)
    return _remove(arguments, err)


if __name__ == "__main__":
    raise SystemExit(main())
