"""The remote host's side of the ``remote`` run target (spec 1 "Run targets"; M22, #433).

The service reaches a host with the system's ``ssh`` and runs this module there, as
``python -m ithax.runs.remote_host <command>``
(``docs/decisions/2026-12-06-remote-target-readings.md``). Every folder is a path on the
host; ``~`` is the remote user's home, and a relative path is taken from the folder ``ssh``
starts in (the home folder).

- ``check``: prints ``{"product_version", "engines", "cores"}`` as one JSON line: this
  host's Ithax version, its installed engine adapters with their versions, and its
  processor count. The service compares the versions with its own before it creates a run.
- ``run <folder> [--workers N] [--grace S]``: reads one archive from standard input, the
  length in bytes as decimal digits and a newline, then a tar archive of that length
  holding ``manifest.json`` and ``engine/``, and extracts it into ``<folder>``, which must
  not exist yet. It then runs ``python -m ithax.runs.worker <folder>/engine --workers N``,
  whose progress and issue lines and exit status pass through unchanged, in a process group
  of its own. When standard input ends while the worker runs (the service cancelled the run,
  or the connection or the service went), it creates ``CANCEL`` in ``engine/``, gives the
  worker ``S`` seconds (default 5, the cancel grace) and then ends the worker's group. The
  group is ended whenever the worker ends, so nothing an engine started outlives the run.
- ``send <folder>``: writes ``<folder>/engine/`` to standard output as a tar archive whose
  members are under ``engine/``, then removes ``<folder>``.
- ``remove <folder>``: removes ``<folder>`` and everything in it, if it exists.

Archives are extracted with ``tarfile``'s ``data`` filter, which refuses absolute paths,
``..``, links that leave the folder and device files. Exit statuses: the worker's own for
``run`` (``EXIT_USAGE``, 2, when the archive or the folder cannot be used), 0 for the other
commands, and 2 when their arguments or folders cannot be used.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import io
import os
import shutil
import subprocess
import sys
import tarfile
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import BinaryIO, TextIO

import ithax
from ithax.engines.adapter import EngineAdapter
from ithax.engines.registry import installed_adapters
from ithax.runs.groups import end_group
from ithax.runs.worker import CANCEL_FILE, EXIT_USAGE
from ithax.strict_json import json_text

__all__ = [
    "ARCHIVE_LIMIT",
    "CANCEL_GRACE_S",
    "EXIT_KILLED",
    "KILL_WAIT_S",
    "check_line",
    "main",
    "pack",
    "read_archive",
    "run_worker",
    "unpack",
]

#: The largest archive ``run`` accepts: 4 GiB.
ARCHIVE_LIMIT = 2**32
#: How long a cancelled worker may take to stop before its group is ended (spec 1's
#: cancel grace).
CANCEL_GRACE_S = 5.0
#: How long the group's members may take to end after SIGTERM, and after SIGKILL.
KILL_WAIT_S = 2.0
#: How often ``run`` looks at the worker and at its input.
POLL_S = 0.05
#: The exit status of ``run`` when its worker outlived SIGKILL (128 + 9, as a shell says).
EXIT_KILLED = 137
#: The most digits of an archive's length.
_LENGTH_DIGITS = 12


def check_line(adapters: Mapping[str, EngineAdapter] | None = None) -> str:
    """The ``check`` command's line: this host's Ithax version, engines and cores."""
    found = installed_adapters() if adapters is None else adapters
    report = {
        "product_version": ithax.__version__,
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
        raise ValueError(f"the archive is longer than {ARCHIVE_LIMIT} bytes")
    data = stream.read(length)
    if len(data) != length:
        raise ValueError(f"the archive ended after {len(data)} of {length} bytes")
    return data


def unpack(data: bytes, folder: Path) -> None:
    """Extracts the tar archive ``data`` into ``folder`` (``tarfile``'s ``data`` filter);
    ``tarfile.TarError`` or ``OSError`` when it cannot."""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        archive.extractall(folder, filter="data")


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


def _watch_input(stream: BinaryIO, ended: threading.Event) -> threading.Thread:
    """A thread that sets ``ended`` once ``stream`` reaches its end."""

    def drain() -> None:
        with contextlib.suppress(OSError, ValueError):  # a closed stream is an end too
            while stream.read(4096):  # bound: the stream's end
                pass
        ended.set()

    thread = threading.Thread(target=drain, name="ithax-remote-input", daemon=True)
    thread.start()
    return thread


def _start_worker(engine: Path, workers: int) -> subprocess.Popen[bytes]:
    """The command-line worker, leading a process group of its own where there are any."""
    command = [sys.executable, "-m", "ithax.runs.worker", str(engine), "--workers", str(workers)]
    if hasattr(os, "setpgid"):
        return subprocess.Popen(command, process_group=0)
    return subprocess.Popen(command)  # pragma: no cover - Windows has no process groups


def run_worker(
    engine: Path, workers: int, grace_s: float, stream: BinaryIO, log: Callable[[str], None]
) -> int:
    """Runs the worker in ``engine`` until it ends; an end of ``stream`` cancels it. Returns
    its exit status, 128 plus the signal's number for a worker a signal ended."""
    worker = _start_worker(engine, workers)
    ended = threading.Event()
    _watch_input(stream, ended)
    try:
        while worker.poll() is None:  # bound: the worker's end; an end of input stops it
            if ended.wait(POLL_S):
                _cancel(worker, engine, grace_s)
                break
        return _status(worker.returncode)
    finally:
        end_group(worker.pid, KILL_WAIT_S, KILL_WAIT_S, log)


def _cancel(worker: subprocess.Popen[bytes], engine: Path, grace_s: float) -> None:
    """The input ended: ``CANCEL``, then ``grace_s`` for the worker to stop, then SIGKILL
    and a bounded wait."""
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


def _run(arguments: argparse.Namespace, stdin: BinaryIO, err: TextIO) -> int:
    folder = _host_folder(arguments.folder)
    if arguments.workers < 1 or arguments.grace < 0:
        print("--workers must be 1 or more and --grace 0 or more", file=err)
        return EXIT_USAGE
    try:
        data = read_archive(stdin)
        folder.mkdir(parents=True)
        unpack(data, folder)
    except (ValueError, OSError, tarfile.TarError) as problem:
        print(f"cannot receive the run into {folder}: {problem}", file=err)
        return EXIT_USAGE

    log = functools.partial(print, file=err, flush=True)
    return run_worker(folder / "engine", arguments.workers, arguments.grace, stdin, log)


def _send(arguments: argparse.Namespace, stdout: BinaryIO, err: TextIO) -> int:
    folder = _host_folder(arguments.folder)
    if not (folder / "engine").is_dir():
        print(f"{folder / 'engine'} is not a folder", file=err)
        return EXIT_USAGE
    stdout.write(pack({"engine": folder / "engine"}))
    stdout.flush()
    shutil.rmtree(folder)
    return 0


def _remove(arguments: argparse.Namespace) -> int:
    shutil.rmtree(_host_folder(arguments.folder), ignore_errors=True)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ithax.runs.remote_host",
        description="The remote host's side of Ithax's remote run target.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="print this host's Ithax version, engines and cores")
    run = commands.add_parser("run", help="receive a run on standard input and run it")
    run.add_argument("folder")
    run.add_argument("--workers", type=int, default=1)
    run.add_argument("--grace", type=float, default=CANCEL_GRACE_S)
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
    return _remove(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
