"""``python -m ithax.launcher``: find or start the engine service and open the interface
(spec 3 "Service rules", Launcher; AKS-119, owner to confirm).

Until the desktop shell exists (M11) this is how the interface reaches the service:

1. read ``service.json`` in the configuration folder and probe the service it names
   (``ithax.service.discovery.probe``), as a second start of the service does;
2. when nothing answers, also when the file is left from a service that has gone, start
   ``python -m ithax.service`` detached from the launcher (a new session on Linux and macOS,
   a new process group without a console on Windows), its output appended to
   ``service.log`` in the configuration folder. A ``service.log`` larger than
   ``MAX_LOG_BYTES`` is first renamed ``service.log.1``, replacing an earlier one
   (``rotate_log``; #571), unless a service holds ``service.lock``;
   One that answers but is another build's, as after an upgrade, is stopped first when it is
   idle; a busy one is named on the standard error, and nothing is opened
   (``ithax.service_protocol.replace_other_build``; #815);
3. wait up to ``READY_WAIT_S`` for ``service.json`` to name a service that answers;
4. open ``http://127.0.0.1:<port>/v1/ui/#code=<code>`` in the default browser, or with
   ``--print-url`` print ``.../v1/ui/#token=<token>``, for scripts and tests. Every user of
   the computer can read the address a browser was started with, so that one holds a
   one-time code which the page gives back for the token (``ithax.service.page_codes``; #832).

The exit status is 0 once the address is opened or printed, and 1 when no service answered
in time or another build's is busy. ``--config-dir``, ``--data-dir``, ``--ui-dir`` and
``--idle-minutes`` are passed to a service the launcher starts. The page takes either from the
fragment, which a browser never sends to the service (``ui/src/api/token.ts``).
"""

from __future__ import annotations

import argparse
import contextlib
import subprocess
import sys
import time
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, TextIO

from ithax.build import this_build
from ithax.file_lock import RunLock, take_lock
from ithax.files import move
from ithax.service_protocol import (
    SERVICE_LOCK,
    ServiceInfo,
    canonical,
    default_config_dir,
    page_code,
    probe,
    read_service_file,
    replace_other_build,
)

__all__ = [
    "LOG_FILE",
    "MAX_LOG_BYTES",
    "PREVIOUS_LOG_FILE",
    "READY_WAIT_S",
    "ROTATION_WAIT_S",
    "detach_options",
    "interface_url",
    "main",
    "rotate_log",
    "running_service",
    "service_command",
    "start_service",
    "wait_until_ready",
]

#: The service's output, appended, in the configuration folder.
LOG_FILE = "service.log"
#: The log before the last rotation, beside ``LOG_FILE``.
PREVIOUS_LOG_FILE = LOG_FILE + ".1"
#: The size past which a start rotates the log (spec 3 "Launcher"; proposed).
MAX_LOG_BYTES = 8 * 2**20
#: How long a start with a log to rotate waits for ``service.lock`` (proposed): another
#: launcher holds it only while it looks at the log's size and renames it.
ROTATION_WAIT_S = 0.5

#: How long the launcher waits for a service it started to answer: six times spec 3's
#: proposed "ready within 5 seconds", for a slow first start on the low tier.
READY_WAIT_S = 30.0

_POLL_S = 0.1
_LOCK_POLL_S = 0.02

# Windows process creation flags (``subprocess`` defines them only on Windows).
_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200


def interface_url(info: ServiceInfo) -> str:
    """The interface's address on the service ``info`` names, its token in the fragment."""
    return f"http://127.0.0.1:{info.port}/v1/ui/#token={info.token}"


def _opens(info: ServiceInfo, opener: Callable[[str], bool]) -> bool:
    """Whether ``opener`` opened the interface. Its address is on a command line, so it holds a
    one-time code and never the token (module docstring); with no code nothing is opened."""
    code = page_code(info)
    return code is not None and opener(f"http://127.0.0.1:{info.port}/v1/ui/#code={code}")


def running_service(config_dir: Path) -> ServiceInfo | None:
    """The service ``service.json`` names, when it answers; ``None`` otherwise."""
    info = read_service_file(config_dir)
    return info if info is not None and probe(info) else None


def service_command(
    config_dir: Path, data_dir: Path | None, ui_dir: Path | None, idle_minutes: float | None
) -> list[str]:
    """The command that starts the service with the launcher's options."""
    command = [sys.executable, "-m", "ithax.service", "--config-dir", str(config_dir)]
    if data_dir is not None:
        command += ["--data-dir", str(data_dir)]
    if ui_dir is not None:
        command += ["--ui-dir", str(ui_dir)]
    if idle_minutes is not None:
        command += ["--idle-minutes", str(idle_minutes)]
    return command


def detach_options(platform: str) -> dict[str, Any]:
    """The ``subprocess.Popen`` options that detach the service from the launcher, so it
    outlives the launcher and its terminal."""
    if platform == "win32":
        return {"creationflags": _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


#: The services this process started, which are meant to outlive it (``detach_options``).
#: Each handle is kept so that it is never collected while its service runs, which Python
#: reports as a ``ResourceWarning`` ("subprocess ... is still running"); the service is
#: reaped by whoever outlives this process (#99, retrospective P20).
DETACHED: list[subprocess.Popen[bytes]] = []


def _lock_soon(path: Path) -> RunLock:
    """The lock on ``path``, tried again for ``ROTATION_WAIT_S`` while another holds it;
    ``BlockingIOError`` after that."""
    deadline = time.monotonic() + ROTATION_WAIT_S
    while True:  # bound: deadline, ROTATION_WAIT_S
        try:
            return take_lock(path)
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise
        time.sleep(_LOCK_POLL_S)


def rotate_log(log: Path) -> None:
    """Rename ``log`` to ``PREVIOUS_LOG_FILE`` beside it, replacing an earlier one, when it
    is larger than ``MAX_LOG_BYTES``. Only while holding the service lock, which is free
    again on return, since a service that holds it may be writing this file (review of PR
    #663). Another launcher holds it only for its own rotation, which this waits for, so
    that the file opened next is the new one; a lock still held after ``ROTATION_WAIT_S`` is
    a service's, and the log is appended to. So is a log that cannot be looked at or moved:
    rotation never stops a service from starting."""
    with contextlib.suppress(OSError):  # a held lock is one: ``BlockingIOError``
        if log.stat().st_size <= MAX_LOG_BYTES:
            return
        lock = _lock_soon(log.with_name(SERVICE_LOCK))
        try:
            if log.stat().st_size > MAX_LOG_BYTES:  # another launcher may have moved it
                # A move of the file as it is, not a write: nothing to flush.
                move(log, log.with_name(PREVIOUS_LOG_FILE))
        finally:
            lock.release()


def start_service(command: Sequence[str], log: Path) -> subprocess.Popen[bytes]:
    """Start ``command`` detached, its output appended to ``log``; its handle is kept in
    ``DETACHED``."""
    with log.open("ab") as output:
        process = subprocess.Popen(
            list(command),
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            close_fds=True,
            **detach_options(sys.platform),
        )
    DETACHED.append(process)
    return process


def wait_until_ready(
    config_dir: Path, process: subprocess.Popen[bytes], timeout_s: float
) -> ServiceInfo | None:
    """The service that answers once ``service.json`` names it, or ``None`` when none does
    within ``timeout_s`` seconds or ``process`` fails first. A start that exits with status
    0 found another service starting, so waiting goes on until the time is up."""
    deadline = time.monotonic() + timeout_s
    while True:  # bound: deadline, timeout_s
        found = running_service(config_dir)
        if found is not None:
            return found
        failed = process.poll() not in (None, 0)
        if failed or time.monotonic() >= deadline:
            return None
        time.sleep(_POLL_S)


def _own_service(
    config_dir: Path, arguments: argparse.Namespace, err: TextIO
) -> ServiceInfo | None:
    """The service of this build that answers, found or started; ``None`` once ``err`` says why
    there is none. What answers after a start is compared too: another build may have been
    started at the same moment, and its service was the first (#815)."""
    log = config_dir / LOG_FILE
    replaced = 0
    while True:  # bound: MOST_REPLACED, past which replace_other_build gives a reason
        info = running_service(config_dir)
        if info is None:
            config_dir.mkdir(parents=True, exist_ok=True)
            rotate_log(log)
            command = service_command(
                config_dir,
                None if arguments.data_dir is None else canonical(arguments.data_dir),
                None if arguments.ui_dir is None else canonical(arguments.ui_dir),
                arguments.idle_minutes,
            )
            info = wait_until_ready(config_dir, start_service(command, log), READY_WAIT_S)
        if info is None:
            print(
                f"The engine service did not answer within {READY_WAIT_S:g} s; its log is {log}.",
                file=err,
            )
            return None
        if info.build == this_build():
            return info
        why = replace_other_build(config_dir, info, tries=replaced)
        if why is not None:
            print(why, file=err)
            return None
        replaced += 1


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m ithax.launcher",
        description="Open the Ithax interface, starting the engine service if needed.",
    )
    parser.add_argument("--config-dir", type=Path, help="the configuration folder")
    parser.add_argument("--data-dir", type=Path, help="the user data folder, for a new service")
    parser.add_argument("--ui-dir", type=Path, help="the built interface, for a new service")
    parser.add_argument(
        "--idle-minutes",
        type=float,
        help="the idle limit of a new service, 0 for never (default: its setting)",
    )
    parser.add_argument(
        "--print-url",
        action="store_true",
        help="print the interface's address, with its token, instead of opening a browser",
    )
    arguments = parser.parse_args(argv)
    if arguments.idle_minutes is not None and not arguments.idle_minutes >= 0:
        parser.error("--idle-minutes must be 0 (never) or above")
    return arguments


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO | None = None,
    err: TextIO | None = None,
    opener: Callable[[str], bool] = webbrowser.open,
) -> int:
    """Open or print the interface's address; return the exit status. ``out`` and ``err``
    default to the standard streams; ``opener`` opens an address in a browser."""
    arguments = _arguments(argv)
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    config_dir = canonical(arguments.config_dir or default_config_dir())
    info = _own_service(config_dir, arguments, err)
    if info is None:
        return 1
    url = interface_url(info)
    if arguments.print_url:
        print(url, file=out)
    elif _opens(info, opener):
        print(
            f"Opened the interface at http://127.0.0.1:{info.port}/v1/ui/\n"
            "If its page cannot connect, run this again with --print-url, copy the address that "
            "it prints and paste it into the address bar of your browser.",
            file=out,
        )
    else:
        print(f"No browser could be opened. Open this address: {url}", file=out)
    return 0
