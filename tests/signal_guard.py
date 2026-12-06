"""A pytest plugin for every test (#482), loaded by `-p signal_guard` in pyproject.toml:
process-wide signal state is checked around each test."""

import signal
from collections.abc import Iterator

import pytest

#: The signals whose handlers a test must leave as it found them.
GUARDED = tuple(
    getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)
)


def _state() -> tuple[tuple[object, ...], frozenset[int]]:
    handlers = tuple(signal.getsignal(number) for number in GUARDED)
    blocked = (
        frozenset(signal.pthread_sigmask(signal.SIG_BLOCK, []))
        if hasattr(signal, "pthread_sigmask")
        else frozenset()
    )
    return handlers, blocked


def _restore(state: tuple[tuple[object, ...], frozenset[int]]) -> None:
    handlers, blocked = state
    for number, handler in zip(GUARDED, handlers, strict=True):
        signal.signal(number, handler)  # type: ignore[arg-type]
    if hasattr(signal, "pthread_sigmask"):
        signal.pthread_sigmask(signal.SIG_SETMASK, blocked)


@pytest.fixture(autouse=True)
def signal_state_is_left_as_found(request: pytest.FixtureRequest) -> Iterator[None]:
    """The review of #482: a test that changes a handler of SIGINT, SIGTERM or SIGHUP, or
    the signal mask, in the test process (calling a worker's ``child_main`` in process, for
    one) would leave the runner unable to stop cleanly. Each is restored after the test,
    and the test fails unless it is marked ``changes_signals``."""
    before = _state()
    yield
    after = _state()
    _restore(before)
    if after != before and request.node.get_closest_marker("changes_signals") is None:
        pytest.fail(
            "the test changed process-wide signal state (a handler of SIGINT, SIGTERM or "
            "SIGHUP, or the signal mask) and did not restore it; restore it, or mark the "
            "test changes_signals",
            pytrace=False,
        )
