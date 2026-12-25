"""The pipe between the service and a run's child (#565): whatever the child does with it, the
service goes on watching the run's limits and its cancel."""

import gc
import multiprocessing
import time
from collections.abc import Iterator
from multiprocessing.synchronize import SemLock
from pathlib import Path

import pytest
from dummy_adapters import STEP_RECORD, CutBodyAdapter, CutHeaderAdapter, DummyAdapter
from stuck_import_adapter import ON_IMPORT, StuckImportAdapter
from test_local_target import (
    coffee_shop,
    error_of,
    execute_in_thread,
    file_bytes,
    log_text,
    target,
    wait_for,
)

from ithax.runs import channel
from ithax.runs.channel import ChildLink, receive_task, send
from ithax.runs.limits import Limits
from ithax.runs.reports import Report, UnreadableReport
from ithax.runs.targets import LocalRun
from platforms import posix_only


def stopped(run: LocalRun, how: str, reached: Path) -> None:
    """Executes ``run`` and ends it once ``reached`` exists: by its limit, which is set to
    pass by itself, or by a cancel. It must end soon after."""
    thread = execute_in_thread(run)
    wait_for(reached.exists)
    since = time.monotonic()
    if how == "cancel":
        assert run.cancel()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert time.monotonic() - since < 15, log_text(run)
    if how == "cancel":
        assert run.state == "cancelled"
    else:
        assert run.state == "failed" and error_of(run)["code"] == "E192"


def limits_for(how: str) -> Limits:
    return Limits(time_s=4 if how == "limit" else 600, memory_bytes=None)


@posix_only("a pipe on Windows carries whole messages")
@pytest.mark.parametrize("how", ["limit", "cancel"])
@pytest.mark.parametrize("adapter", [CutHeaderAdapter, CutBodyAdapter])
def test_a_message_the_worker_does_not_finish_holds_up_no_stop(
    tmp_path: Path, adapter: type[DummyAdapter], how: str
) -> None:
    """Review of #680, P1-1: the service's read waited for the rest of the message."""
    local = target(
        tmp_path, adapter(), limits=limits_for(how), cancel_grace_s=0.3, limit_grace_s=0.3
    )
    run = local.create(file_bytes(coffee_shop()), "base")
    stopped(run, how, run.engine_folder / STEP_RECORD.format("collect"))


def semaphores() -> list[SemLock]:
    return [item for item in gc.get_objects() if isinstance(item, SemLock)]


@posix_only("a pipe on Windows carries whole messages")
@pytest.mark.parametrize("how", ["limit", "cancel"])
@pytest.mark.parametrize("adapter", [CutHeaderAdapter, CutBodyAdapter])
def test_a_run_stopped_within_a_message_leaves_no_semaphore_to_the_collector(
    tmp_path: Path, adapter: type[DummyAdapter], how: str
) -> None:
    """#860: the error for the cut message was in a cycle with the frame that raised it, and
    the frames that called that one hold the worker's event. The collector could then free
    its semaphores inside the resource tracker (``ReentrantCallError`` on Python 3.12)."""
    limits = limits_for(how)
    local = target(tmp_path, adapter(), limits=limits, cancel_grace_s=0.3, limit_grace_s=0.3)
    run = local.create(file_bytes(coffee_shop()), "base")
    gc.collect()
    gc.disable()
    try:
        before = semaphores()
        stopped(run, how, run.engine_folder / STEP_RECORD.format("collect"))
        left = [item for item in semaphores() if item not in before]
    finally:
        gc.enable()
    assert left == []


def large_model() -> bytes:
    """A model many times what a pipe holds (64 KiB on Linux)."""
    document = coffee_shop()
    document["meta"]["description"] = "x" * 400_000
    return file_bytes(document)


@pytest.mark.parametrize("how", ["limit", "cancel"])
def test_a_worker_that_hangs_as_it_loads_the_engine_holds_up_no_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """Review of #680, P1-2: ``start()`` waited for the worker to read the whole model."""
    record = tmp_path / "importing"
    monkeypatch.setenv("ITHAX_TEST_IMPORT", "hang")
    monkeypatch.setenv(ON_IMPORT, str(record))
    local = target(
        tmp_path,
        StuckImportAdapter(),
        limits=limits_for(how),
        cancel_grace_s=0.3,
        limit_grace_s=0.3,
    )
    stopped(local.create(large_model(), "base"), how, record)


def test_a_worker_that_dies_as_it_loads_the_engine_is_e190(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same finding: on Python 3.12 ``start()`` then waited for ever."""
    monkeypatch.setenv("ITHAX_TEST_IMPORT", "die")
    monkeypatch.setenv(ON_IMPORT, str(tmp_path / "importing"))
    run = target(tmp_path, StuckImportAdapter()).create(large_model(), "base")
    thread = execute_in_thread(run)
    thread.join(timeout=60)
    assert not thread.is_alive() and run.state == "failed"
    assert error_of(run)["code"] == "E190"
    assert "the worker ended without reporting, exit status 9" in log_text(run)


# --- the link itself -----------------------------------------------------------------------


@pytest.fixture
def link() -> Iterator[ChildLink]:
    """A link whose child's end stays open here, as ``_theirs`` of the test."""
    made = ChildLink(multiprocessing.get_context("spawn"))
    yield made
    made.close(5)


def test_a_child_that_reads_nothing_holds_up_no_give(link: ChildLink) -> None:
    child = link.theirs
    link.theirs = multiprocessing.Pipe()[0]  # what ``started`` closes
    link.started()
    for _ in range(3):
        link.give("x" * 1_000_000)
    assert link.take(0.05) is None
    assert receive_task(child) == "x" * 1_000_000
    child.close()  # the child ended with the rest unread
    with pytest.raises(EOFError):
        link.take(5)
    with pytest.raises(EOFError):
        link.take(5)


def test_more_messages_than_may_wait_all_arrive_in_order(link: ChildLink) -> None:
    child = link.theirs
    link.theirs = multiprocessing.Pipe()[0]
    link.started()
    count = channel._MAX_WAITING + 20
    for number in range(count):
        send(child, Report("progress", 0.5, str(number)))
    child.close()
    found = [link.take(5) for _ in range(count)]
    assert [report.text for report in found if report] == [str(n) for n in range(count)]


def test_a_message_over_the_limit_is_refused(
    link: ChildLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "MAX_REPORT_BYTES", 1000)
    child = link.theirs
    link.theirs = multiprocessing.Pipe()[0]
    link.started()
    child.send_bytes(b" " * 1001)
    with pytest.raises(UnreadableReport):
        link.take(5)
    child.close()


def test_a_link_closed_with_messages_waiting_ends_its_threads(link: ChildLink) -> None:
    child = link.theirs
    link.theirs = multiprocessing.Pipe()[0]
    link.started()
    for _ in range(channel._MAX_WAITING + 20):
        send(child, Report("progress", 0.5, "never taken"))
    child.close()
    link.close(5)
    assert not any(thread.is_alive() for thread in link._threads)
