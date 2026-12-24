"""The input each fuzz worker is trying, kept in a file, so that a worker that dies leaves it
(#566). Hypothesis prints a failing example when a test raises; an abort in a C library or a
kill for memory ends the process first, and the input with it.

With ``FUZZ_INPUTS`` set to a folder (``.github/workflows/fuzz.yml``), each worker writes the
input to ``<folder>/<worker>.txt`` before it tries it, replacing the one before: the test's id
on the first line, then the input. ``scripts/fuzz_report.py`` shows the file of a worker that
crashed when the id is the crashed test's: a test that keeps nothing leaves another's there.
Without ``FUZZ_INPUTS``, nothing is done.
"""

import functools
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

#: The most characters of an input that are kept.
MAX_INPUT = 20_000


def keep(value: object) -> None:
    """Writes ``value`` as this worker's current input, with the test that tries it."""
    folder = os.environ.get("FUZZ_INPUTS")
    if folder:
        worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
        # pytest sets it to "<test id> (call)".
        test = os.environ.get("PYTEST_CURRENT_TEST", "").rpartition(" (")[0]
        text = f"{test}\n{repr(value)[:MAX_INPUT]}"
        # Not atomic_write: a process's own end loses nothing written, and this is each example.
        (Path(folder) / f"{worker}.txt").write_text(text, encoding="utf-8")


def keeping(test: Callable[..., Any]) -> Callable[..., Any]:
    """``test``, a Hypothesis test's inner function, with its arguments kept before each call."""

    @functools.wraps(test)
    def kept(*args: Any, **kwargs: Any) -> Any:
        keep(kwargs or args)
        return test(*args, **kwargs)

    return kept
