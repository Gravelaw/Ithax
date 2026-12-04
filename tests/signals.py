"""Signal dispositions for the fault-injection tests (#246).

An ignored signal stays ignored across ``exec`` and ``spawn``, so under ``nohup`` (or any
parent that ignores SIGHUP) every process a test starts would ignore SIGHUP, and a test of
what SIGHUP does would test nothing (review of PR #335). ``default_sighup`` gives the test,
and so every process it starts, SIGHUP's default action, and restores the disposition after.
"""

import signal
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def default_sighup() -> Iterator[None]:
    """SIGHUP's default action in this process, and so in the processes it starts, for the
    duration of the block."""
    previous = signal.signal(signal.SIGHUP, signal.SIG_DFL)
    try:
        yield
    finally:
        signal.signal(signal.SIGHUP, previous)
