"""What a run's child may tell the service (#565): plain checked JSON, never a pickle."""

import json
import multiprocessing
import pickle
import threading
from pathlib import Path

import pytest

from ithax.model.issues import Issue
from ithax.runs import reports
from ithax.runs.reports import MAX_REPORT_BYTES, Report, UnreadableReport, receive, send

ISSUE = Issue("E196", "loop", "/components/1", "Items circle.", "Give a block a time.")


@pytest.mark.parametrize(
    "report",
    [
        Report("progress", 0.25, "Replication 1"),
        Report("run", text="search-000"),
        Report("finished"),
        Report("error", text="Traceback é", step="collect", place="search-001"),
        Report("issue", text="Traceback", step="run", issue=ISSUE),
    ],
    ids=lambda report: report.kind,
)
def test_a_report_arrives_as_it_was_sent(report: Report) -> None:
    ours, theirs = multiprocessing.Pipe(duplex=False)
    send(theirs, report)
    assert receive(ours) == report


def test_a_long_or_broken_traceback_is_cut_to_its_end_and_sent() -> None:
    ours, theirs = multiprocessing.Pipe(duplex=False)
    report = Report("error", text="\U0001f600" * MAX_REPORT_BYTES + "\ud800 the end", step="run")
    # More than a pipe holds, so it is sent while this thread reads.
    sender = threading.Thread(target=send, args=(theirs, report))
    sender.start()
    assert receive(ours).text.endswith("\\ud800 the end")
    sender.join(timeout=10)
    assert not sender.is_alive()


class _Touch:
    """Unpickled, it creates a file."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def __reduce__(self) -> tuple[object, tuple[Path]]:
        return Path.touch, (self.path,)


def test_a_pickle_is_refused_and_never_loaded(tmp_path: Path) -> None:
    ours, theirs = multiprocessing.Pipe(duplex=False)
    theirs.send_bytes(pickle.dumps(_Touch(tmp_path / "loaded")))
    with pytest.raises(UnreadableReport):
        receive(ours)
    assert list(tmp_path.iterdir()) == []


GOOD = {"kind": "progress", "fraction": 0.5, "text": "", "step": "", "issue": None, "place": ""}


@pytest.mark.parametrize(
    "changed",
    [
        {"kind": "other"},
        {"kind": ["progress"]},
        {"fraction": True},
        {"fraction": "0.5"},
        {"text": 3},
        {"step": None},
        {"place": 3},
        {"kind": "issue"},
        {"issue": ISSUE.as_dict()},
        {"kind": "issue", "issue": {"code": "E196"}},
        {"kind": "issue", "issue": {**ISSUE.as_dict(), "component": 3}},
    ],
    ids=str,
)
def test_a_message_of_another_shape_is_refused(changed: dict[str, object]) -> None:
    ours, theirs = multiprocessing.Pipe(duplex=False)
    theirs.send_bytes(json.dumps({**GOOD, **changed}).encode())
    with pytest.raises(UnreadableReport):
        receive(ours)


def test_a_message_that_is_not_an_object_or_too_long_is_refused() -> None:
    ours, theirs = multiprocessing.Pipe(duplex=False)
    theirs.send_bytes(b"[1]")
    with pytest.raises(UnreadableReport):
        receive(ours)
    # Only its length is written: the reader refuses it before the body.
    theirs.send_bytes(b" " * 40_000)
    with pytest.MonkeyPatch.context() as patch, pytest.raises(UnreadableReport):
        patch.setattr(reports, "MAX_REPORT_BYTES", 39_999)
        receive(ours)


def test_a_child_that_ended_with_a_message_unread_has_ended_not_misreported() -> None:
    """A driver stopped before it reads the service's answer: Linux resets the connection
    then, where a pipe with nothing unread just ends."""
    ours, theirs = multiprocessing.Pipe()
    ours.send(("stopped",))
    theirs.close()
    assert ours.poll(5)
    with pytest.raises(EOFError):
        receive(ours)
