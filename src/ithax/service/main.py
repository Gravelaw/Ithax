"""``python -m ithax.service``: start the engine service (spec 3 "Service rules").

A service holds an exclusive lock on ``service.lock`` in the configuration folder for its
whole life, so two starts can never both serve (review of PR #34). A start that cannot
take the lock is a second start: it reads ``service.json`` and probes the service it
names; once that answers it prints the port and exits with status 0 (one service per
user). It waits up to ``STARTUP_WAIT_S`` for a service that is still starting, and exits
with status 1 if none answers by then. A start that takes the lock binds
``127.0.0.1`` on a port the operating system chooses, draws a token, writes
``service.json`` (mode 0600) and serves with uvicorn until stopped or idle; on exit it
removes the file if the file still names this service. The idle time is ``--idle-minutes``
when given, and otherwise ``idle_timeout_minutes`` in ``settings.json``, read once at the
start (default 30; a value that cannot be used is logged as W220 and the default used;
spec 3 "Lifetime", owner decision B5, AKS-141).

A signal that stops the service (``SIGTERM``, ``SIGINT``, and ``SIGHUP`` unless it is
ignored, #337) is caught by ``SignalServer`` from before ``service.json`` is written until
uvicorn has shut down, the decode children have ended and the file is removed (#703), so a
second one at any moment leaves none of them behind. From then on a signal ends the process
at once: what is left, closing the event loop, can wait for a thread without limit.
``main`` raises the caught signals again once the lock is released, so the exit status
still says how the service was stopped (AKS-119).

The graceful shutdown is bounded (#158): uvicorn waits at most ``GRACEFUL_SHUTDOWN_S`` for
open connections and requests, then cancels them and logs how many, so no client keeps a
stopped service alive. The first stop signal also arms ``faulthandler``: a service still
running ``DUMP_AFTER_S`` later writes every thread's traceback to its standard error, which
the launcher keeps in ``service.log``.

Everything else that runs while the signals are caught is bounded in one place,
``SignalServer.serve``, and not wait by wait (review of PR #722): the start and the stop each
have ``STOP_LIMIT_S`` from the first signal or the stop's beginning, after which the service
gives up what it waits for, cleans up and ends. No timeout of the event loop reaches a call
that holds the main thread, so a signal that comes ``LET_GO_AFTER_S`` after that beginning
cleans up and ends the process itself.

However it stops, once open requests have ended or been cancelled the service ends the decode
children that still run, each with its session, lets no other start, and waits at most
``CHILDREN_WAIT_S`` for them (#638): only Linux ends a child with its parent. That comes before
the wait for its runs, since a chain reads its members' data in such a child (#687).

Options: ``--config-dir`` and ``--data-dir`` replace the per-user folders; ``--ui-dir``
names the built interface the service serves at ``/v1/ui/`` (default
``ithax.service.config.default_ui_dir``); ``--templates-dir`` the template packages it
serves at ``/v1/templates`` (default ``ithax.service.config.default_templates_dir``;
AKS-122).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import faulthandler
import functools
import logging
import math
import os
import signal
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from types import FrameType
from typing import Any, TextIO

import uvicorn
from uvicorn.server import HANDLED_SIGNALS

from ithax.model.bounded_child import allow_children, children_for, end_children
from ithax.model.data_files import READER_MEMORY_BYTES
from ithax.runs.lock import RunLock, take_lock
from ithax.service.app import create_app
from ithax.service.config import (
    ServiceConfig,
    default_config_dir,
    default_data_dir,
    default_templates_dir,
    default_ui_dir,
    new_token,
)
from ithax.service.discovery import (
    ServiceInfo,
    probe,
    read_service_file,
    remove_service_file,
    write_service_file,
)
from ithax.service.hardware import physical_memory
from ithax.service.idle_settings import read_idle_settings
from ithax.service.logs import logging_to_stderr
from ithax.service.paths import canonical
from ithax.service.projects_store import utc_now
from ithax.service.run_service import STOP_WAIT_S
from ithax.service.run_table import TABLE_LIMITS
from ithax.service_protocol import (
    LOCAL_ADDRESS,
    SERVICE_LOCK,
    STARTUP_WAIT_S,
)

__all__ = [
    "CHILDREN_WAIT_S",
    "DUMP_AFTER_S",
    "GRACEFUL_SHUTDOWN_S",
    "LET_GO_AFTER_S",
    "LOCAL_ADDRESS",
    "SERVICE_LOCK",
    "STARTUP_WAIT_S",
    "STOP_LIMIT_S",
    "SignalServer",
    "bind_local",
    "main",
    "raise_again",
]


#: How long a stopped service waits for open connections and requests (#158).
GRACEFUL_SHUTDOWN_S = 5

#: How long after a stop signal a service still running writes every thread's traceback
#: (#158): past the graceful shutdown, and before the 30 s a stopping test waits.
DUMP_AFTER_S = 20.0

#: How long a stopped service waits for the decode children it ended (#638).
CHILDREN_WAIT_S = 5.0

#: How long a stop may take on the event loop, whatever it waits for: its own waits, for
#: requests, decode children and runs, and 5 s more for the steps between them (PR #722).
STOP_LIMIT_S = GRACEFUL_SHUTDOWN_S + CHILDREN_WAIT_S + STOP_WAIT_S + 5.0

#: How long after a stop began a signal is no longer held but ends the process: past the
#: stop's limit and the clean-up after it, which waits ``CHILDREN_WAIT_S`` (PR #722).
LET_GO_AFTER_S = STOP_LIMIT_S + 2 * CHILDREN_WAIT_S

#: The memory a decode child may take, the most of any kind: how many run at once (#655).
CHILD_MEMORY_BYTES = max(READER_MEMORY_BYTES, TABLE_LIMITS.memory_bytes)

_POLL_S = 0.1

_log = logging.getLogger(__name__)


class SignalServer(uvicorn.Server):
    """uvicorn's server, except that the stop signals are caught from ``take_signals`` until
    ``finish`` has called ``clean_up``, and are kept in ``caught_signals`` for ``main`` to
    raise again (AKS-119, #703)."""

    def __init__(self, config: uvicorn.Config, clean_up: Callable[[], None] = lambda: None) -> None:
        super().__init__(config)
        self._clean_up: Callable[[], None] | None = clean_up
        self._previous: dict[int, Any] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._limit: asyncio.Timeout | None = None
        self._let_go_at = math.inf

    @property
    def caught_signals(self) -> list[int]:
        return self._captured_signals

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        if time.monotonic() >= self._let_go_at:
            # The main thread is held where no timeout reaches, so the stop ends here.
            self.finish()
            raise_again([sig])
            return
        if not self.should_exit:
            # The first stop signal: show where a stop that does not end is stuck (#158).
            faulthandler.dump_traceback_later(DUMP_AFTER_S, exit=False)
        super().handle_exit(sig, frame)
        if self._let_go_at == math.inf:
            self._let_go_at = time.monotonic() + LET_GO_AFTER_S
            if self._loop is not None:  # else ``serve`` sets the limit as it begins
                self._loop.call_soon_threadsafe(self._limit_stop)

    def _limit_stop(self) -> None:
        """Gives what runs on the event loop ``STOP_LIMIT_S`` from now."""
        self._let_go_at = time.monotonic() + LET_GO_AFTER_S
        if self._loop is not None and self._limit is not None and not self._limit.expired():
            self._limit.reschedule(self._loop.time() + STOP_LIMIT_S)

    async def serve(self, sockets: list[socket.socket] | None = None) -> None:
        """uvicorn's, with a limit on all of it once the service is to stop."""
        with self.capture_signals():
            try:
                async with asyncio.timeout(None) as limit:
                    self._limit = limit
                    self._loop = asyncio.get_running_loop()
                    if self.should_exit:
                        self._limit_stop()
                    await self._serve(sockets)
            except TimeoutError:
                if not limit.expired():
                    raise
                _log.error("The service was still stopping after %g s; it ends now.", STOP_LIMIT_S)
            finally:
                self._loop = None

    def take_signals(self) -> None:
        """Catches the stop signals: uvicorn's own, and SIGHUP, which it does not handle, as
        SIGTERM (#337). SIGHUP is left as it is when it is ignored (``nohup``: the service was
        asked to outlive its terminal); every one is off the main thread, where no handler
        can be set."""
        if self._previous or threading.current_thread() is not threading.main_thread():
            return
        sighup = getattr(signal, "SIGHUP", None)
        for number in HANDLED_SIGNALS:
            self._previous[number] = signal.signal(number, self.handle_exit)
        if sighup is not None and signal.getsignal(sighup) != signal.SIG_IGN:
            self._previous[sighup] = signal.signal(sighup, self.handle_exit)

    def finish(self) -> None:
        """Cleans up, once, then gives the signals back to their handlers before."""
        clean_up, self._clean_up = self._clean_up, None
        try:
            if clean_up is not None:
                clean_up()
        finally:
            while self._previous:  # bound: one turn a signal taken
                signal.signal(*self._previous.popitem())

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        """Around uvicorn's serving, in place of its own, which raises the signals again."""
        self.take_signals()
        try:
            yield
        finally:
            self.finish()

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._limit_stop()
        await super().shutdown(sockets)
        if self.force_exit:
            # A second SIGINT skips the wait for requests, and uvicorn with it the cancel that
            # ends that wait: the threads' turns they hold are given back only by it.
            tasks = list(self.server_state.tasks)
            if tasks:
                _log.error("Cancel %d open request(s): a second SIGINT came.", len(tasks))
            for task in tasks:
                task.cancel()
            # It does not skip the application's own stop, which ends its runs: uvicorn would
            # leave it to the event loop's close.
            await self.lifespan.shutdown()


def raise_again(signals: Sequence[int]) -> None:
    """Raise ``signals`` again, the last caught first, as uvicorn does. SIGINT takes the
    system's action, as SIGTERM does: the ``KeyboardInterrupt`` Python makes of it would wait,
    as the interpreter ends, for a request's thread that never returns (PR #722)."""
    for caught in reversed(signals):
        if signal.getsignal(caught) is signal.default_int_handler:
            signal.signal(caught, signal.SIG_DFL)
        signal.raise_signal(caught)


def bind_local() -> socket.socket:
    """A TCP socket bound to ``127.0.0.1`` on a port the operating system chose, already
    listening, so that connections made before serving starts wait in its backlog."""
    # Named as TCP, or asyncio leaves its connections to hold back an answer's body until the
    # head is acknowledged, about 40 ms (``_set_nodelay``; #590). On Windows asyncio makes the
    # socket of a connection itself and does not name it; that one takes the option below from
    # this socket.
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.bind((LOCAL_ADDRESS, 0))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    return sock


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m ithax.service", description="Start the Ithax engine service."
    )
    parser.add_argument("--config-dir", type=Path, help="the configuration folder")
    parser.add_argument("--data-dir", type=Path, help="the user data folder")
    parser.add_argument(
        "--idle-minutes",
        type=float,
        help="exit after this many idle minutes, 0 for never (default: idle_timeout_minutes "
        "in settings.json, 30 when unset)",
    )
    parser.add_argument(
        "--ui-dir",
        type=Path,
        help="the built interface to serve at /v1/ui/ (default: the checkout's ui/dist, else "
        "share/ithax/ui under the Python prefix, else the package's own)",
    )
    parser.add_argument(
        "--templates-dir",
        type=Path,
        help="the template packages to serve at /v1/templates (default: the checkout's "
        "templates, else share/ithax/templates under the Python prefix, else the package's own)",
    )
    arguments = parser.parse_args(argv)
    if arguments.idle_minutes is not None and not arguments.idle_minutes >= 0:
        parser.error("--idle-minutes must be 0 (never) or above")
    return arguments


def idle_timeout_s(idle_minutes: float | None, config_dir: Path) -> float:
    """The idle timeout the service takes, in seconds: ``--idle-minutes`` when given, else
    ``idle_timeout_minutes`` of the settings; 0 from either is "never", an infinite timeout
    (#87; owner decision D8)."""
    if idle_minutes is None:
        return read_idle_settings(config_dir).timeout_s
    if idle_minutes == 0:
        return math.inf
    return idle_minutes * 60  # unit factor: whole minutes, a setting


def _own_or_find(config_dir: Path, out: TextIO, err: TextIO) -> RunLock | int:
    """The service lock, or the exit status of a second start: 0 when the service
    holding the lock answers, 1 when none answers within ``STARTUP_WAIT_S``."""
    deadline = time.monotonic() + STARTUP_WAIT_S
    while True:  # bound: deadline, STARTUP_WAIT_S
        try:
            return take_lock(config_dir / SERVICE_LOCK)
        except BlockingIOError:
            pass
        running = read_service_file(config_dir)
        if running is not None and probe(running):
            print(
                f"An Ithax service is already running on {LOCAL_ADDRESS}:{running.port}.", file=out
            )
            return 0
        if time.monotonic() >= deadline:
            print(
                f"Another Ithax service holds {config_dir / SERVICE_LOCK} but did not answer "
                f"within {STARTUP_WAIT_S:g} s.",
                file=err,
            )
            return 1
        time.sleep(_POLL_S)


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    """Start the service, or exit if one already answers; return the exit status.
    ``out`` and ``err`` default to the standard streams."""
    arguments = _arguments(argv)
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    config_dir = canonical(arguments.config_dir or default_config_dir())
    data_dir = canonical(arguments.data_dir or default_data_dir())
    config_dir.mkdir(parents=True, exist_ok=True)
    ui_dir = canonical(arguments.ui_dir or default_ui_dir())
    templates_dir = canonical(arguments.templates_dir or default_templates_dir())
    owned = _own_or_find(config_dir, out, err)
    if isinstance(owned, int):
        return owned
    try:
        # Read once the lock is taken: a second start serves nothing and needs no idle time.
        with logging_to_stderr():
            timeout_s = idle_timeout_s(arguments.idle_minutes, config_dir)
            caught = _serve(config_dir, data_dir, ui_dir, templates_dir, timeout_s, out)
    finally:
        owned.release()
    raise_again(caught)
    return 0


def _end_children() -> None:
    if not end_children(CHILDREN_WAIT_S):
        _log.warning("Decode children were still ending when the service stopped.")


def _clean_up(config_dir: Path, info: ServiceInfo) -> None:
    """What a stopped service leaves nothing of, whatever signal comes meanwhile (#703)."""
    try:
        _end_children()  # again: a start that failed skips the application's shutdown
    finally:
        remove_service_file(config_dir, info)


def _serve(
    config_dir: Path,
    data_dir: Path,
    ui_dir: Path,
    templates_dir: Path,
    idle_timeout_s: float,
    out: TextIO,
) -> list[int]:
    """Bind, write ``service.json``, serve until stopped or idle, remove the file; return
    the signals that stopped the service, if any."""
    servers: list[uvicorn.Server] = []
    # A service stopped before in this process ended them.
    allow_children(children_for(physical_memory(), CHILD_MEMORY_BYTES))

    def stop() -> None:
        for server in servers:
            server.should_exit = True

    with bind_local() as sock:
        port = sock.getsockname()[1]
        config = ServiceConfig(
            config_dir=config_dir,
            data_dir=data_dir,
            port=port,
            token=new_token(),
            ui_dir=ui_dir,
            templates_dir=templates_dir,
            idle_timeout_s=idle_timeout_s,
            idle_check_s=min(10.0, idle_timeout_s / 4),
            on_idle=stop,
            on_stopping=_end_children,
        )
        build = config.build
        info = ServiceInfo(port, config.token, os.getpid(), utc_now(), build.version, build.commit)
        server = SignalServer(
            uvicorn.Config(
                create_app(config),
                ws="websockets-sansio",
                lifespan="on",
                log_config=None,  # its messages go where the service's own do (#829)
                log_level="warning",
                timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_S,
                proxy_headers=False,
                server_header=False,
            ),
            functools.partial(_clean_up, config_dir, info),
        )
        servers.append(server)
        server.take_signals()
        try:
            write_service_file(config_dir, info)
            print(f"{utc_now()} Ithax service on {LOCAL_ADDRESS}:{port}", file=out, flush=True)
            server.run(sockets=[sock])
        finally:
            server.finish()  # for a server that did not get as far as serving
            # Stopped: nothing is left to show (#158).
            faulthandler.cancel_dump_traceback_later()
    return server.caught_signals
