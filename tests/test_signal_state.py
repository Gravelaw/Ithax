"""The autouse fixture of ``tests/signal_guard.py`` (#482): it records and restores the handlers
of SIGINT, SIGTERM and SIGHUP and the signal mask, and fails a test that changes them
unless the test is marked ``changes_signals``."""

import signal

import pytest

from signal_guard import _restore, _state


def test_the_state_sees_a_handler_and_the_mask_and_restores_both() -> None:
    before = _state()
    previous = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGHUP})
    try:
        changed = _state()
        assert changed != before
        assert signal.SIGHUP in changed[1]
    finally:
        _restore(before)
    assert _state() == before
    assert signal.getsignal(signal.SIGTERM) == previous


@pytest.mark.changes_signals
def test_a_marked_test_may_change_a_handler_and_it_is_restored() -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
