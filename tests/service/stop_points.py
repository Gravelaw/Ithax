"""Signals a service process sends itself at a named point of its start or stop, so a test of
two signals does not depend on when the second one arrives (#703). ``gated_service.py``
installs them from ``ITHAX_TEST_SIGNAL_AT``, ``<point>=<signal number>``, and, with
``ITHAX_TEST_CLOSE_MARKER`` set, makes the close of the event loop write that file and wait,
as it does for a request's thread that never returns.

Three more stand in for a mount that no longer answers: ``ITHAX_TEST_BLOCK_READS`` names a
folder, where each request for a model leaves a file and then never returns;
``ITHAX_TEST_HANG_AT``, ``<point>=<file>``, writes the file and never passes that point; and
``ITHAX_TEST_STOP_LIMIT`` replaces the seconds a stop may take (``STOP_LIMIT_S``), and with
twice as many the seconds until a signal acts by itself (``LET_GO_AFTER_S``).
"""

import asyncio
import os
import threading
import uuid
from pathlib import Path
from typing import Any, NoReturn

import uvicorn

from ithax.runs.lock import RunLock
from ithax.service import main as service_main
from ithax.service.model_store import ModelStore
from ithax.service.run_service import RunService

SIGNAL_VARIABLE = "ITHAX_TEST_SIGNAL_AT"
CLOSE_VARIABLE = "ITHAX_TEST_CLOSE_MARKER"
READS_VARIABLE = "ITHAX_TEST_BLOCK_READS"
HANG_VARIABLE = "ITHAX_TEST_HANG_AT"
LIMIT_VARIABLE = "ITHAX_TEST_STOP_LIMIT"

#: Each point, in the order a service passes them: what is called there, and whether the
#: signal comes after the call and not before it.
POINTS: dict[str, tuple[Any, str, bool]] = {
    "the file is written": (service_main, "write_service_file", True),
    "the runs start": (RunService, "start", False),
    "the connections close": (uvicorn.Server, "shutdown", False),
    "the runs stop": (RunService, "stop", False),
    "the children end": (service_main, "_end_children", False),
    "the file is removed": (service_main, "remove_service_file", False),
    "the loop closes": (asyncio.Runner, "close", False),
    "the lock is released": (RunLock, "release", False),
}


def install() -> None:
    marker = os.environ.get(CLOSE_VARIABLE)
    if marker:

        def never_closes(_runner: asyncio.Runner) -> None:
            Path(marker).touch()
            threading.Event().wait(120)  # a signal's own action ends it; a caught one does not

        asyncio.Runner.close = never_closes  # type: ignore[assignment, method-assign]
    reads = os.environ.get(READS_VARIABLE)
    if reads:
        ModelStore.read = lambda *_: _hang(  # type: ignore[method-assign]
            Path(reads) / uuid.uuid4().hex
        )
    point, _, file = os.environ.get(HANG_VARIABLE, "").partition("=")
    if point:
        _hang_at(point, Path(file))
    limit = os.environ.get(LIMIT_VARIABLE)
    if limit:
        vars(service_main).update(STOP_LIMIT_S=float(limit), LET_GO_AFTER_S=2 * float(limit))
    point, _, number = os.environ.get(SIGNAL_VARIABLE, "").partition("=")
    if point:
        _signal_at(point, int(number))


def _hang(marker: Path) -> NoReturn:
    marker.touch()
    while True:  # bound: none; the test's signals, or its kill, end the process
        threading.Event().wait()


def _hang_at(point: str, marker: Path) -> None:
    owner, name, after = POINTS[point]
    original = getattr(owner, name)

    def hangs(*arguments: Any, **options: Any) -> Any:
        if after:
            original(*arguments, **options)
        _hang(marker)

    setattr(owner, name, hangs)


def _signal_at(point: str, number: int) -> None:
    owner, name, after = POINTS[point]
    original = getattr(owner, name)

    def signalled(*arguments: Any, **options: Any) -> Any:
        if not after:
            os.kill(os.getpid(), number)
            return original(*arguments, **options)
        result = original(*arguments, **options)
        os.kill(os.getpid(), number)
        return result

    setattr(owner, name, signalled)
