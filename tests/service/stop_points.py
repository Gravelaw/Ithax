"""Signals a service process sends itself at a named point of its start or stop, so a test of
two signals does not depend on when the second one arrives (#703). ``gated_service.py``
installs them from ``ITHAX_TEST_SIGNAL_AT``, ``<point>=<signal number>``, and, with
``ITHAX_TEST_CLOSE_MARKER`` set, makes the close of the event loop write that file and wait,
as it does for a request's thread that never returns.
"""

import asyncio
import os
import threading
from pathlib import Path
from typing import Any

import uvicorn

from ithax.runs.lock import RunLock
from ithax.service import main as service_main
from ithax.service.run_service import RunService

SIGNAL_VARIABLE = "ITHAX_TEST_SIGNAL_AT"
CLOSE_VARIABLE = "ITHAX_TEST_CLOSE_MARKER"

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
    point, _, number = os.environ.get(SIGNAL_VARIABLE, "").partition("=")
    if point:
        _signal_at(point, int(number))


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
