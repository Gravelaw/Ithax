"""What a run's child may tell the service (#565): plain checked JSON, never a pickle."""

import json
import pickle
from pathlib import Path

import pytest

from ithax.model.issues import Issue
from ithax.runs.live import Replication
from ithax.runs.reports import (
    MAX_REPORT_BYTES,
    Kind,
    Report,
    UnreadableReport,
    decode,
    encode,
)

ISSUE = Issue("E196", "loop", "/components/1", "Items circle.", "Give a block a time.")


@pytest.mark.parametrize(
    "report",
    [
        Report("progress", 0.25, "Replication 1"),
        Report("progress", 0.5, live=Replication("a", {"till.wait.mean": (None, "s")}, 1)),
        Report("run", text="search-000"),
        Report("evaluation", place="search-000"),
        Report("finished"),
        Report("error", text="Traceback é", step="collect", place="search-001"),
        Report("issue", text="Traceback", step="run", issue=ISSUE),
    ],
    ids=lambda report: report.kind,
)
def test_a_report_arrives_as_it_was_sent(report: Report) -> None:
    assert decode(encode(report)) == report


@pytest.mark.parametrize("live", [{}, 3, {"candidate": 0}, Replication("a", {}, 1).as_dict()])
def test_live_numbers_that_do_not_fit_are_left_out(live: object) -> None:
    """They never end a run (review of pull request 1045)."""
    found = {"kind": "progress", "fraction": 0.5, "text": "", "step": "", "issue": None}
    kind: Kind = "finished" if live == Replication("a", {}, 1).as_dict() else "progress"
    message = json.dumps({**found, "kind": kind, "place": "", "live": live}).encode()
    assert decode(message) == Report(kind, 0.5)


def test_live_numbers_too_long_for_a_message_are_left_out() -> None:
    live = Replication("a", {"x" * MAX_REPORT_BYTES: (1.0, "s")}, 1)
    assert decode(encode(Report("progress", 0.5, "Half", live=live))) == Report(
        "progress", 0.5, "Half"
    )


def test_a_long_or_broken_traceback_is_cut_to_its_end_and_sent() -> None:
    report = Report("error", text="\U0001f600" * MAX_REPORT_BYTES + "\ud800 the end", step="run")
    message = encode(report)
    assert len(message) < MAX_REPORT_BYTES
    assert decode(message).text.endswith("\\ud800 the end")


class _Touch:
    """Unpickled, it creates a file."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def __reduce__(self) -> tuple[object, tuple[Path]]:
        return Path.touch, (self.path,)


def test_a_pickle_is_refused_and_never_loaded(tmp_path: Path) -> None:
    with pytest.raises(UnreadableReport):
        decode(pickle.dumps(_Touch(tmp_path / "loaded")))
    assert list(tmp_path.iterdir()) == []


GOOD = {"kind": "progress", "fraction": 0.5, "text": "", "step": "", "issue": None, "place": ""}


@pytest.mark.parametrize(
    "changed",
    [
        {"kind": "other"},
        {"kind": ["progress"]},
        {"fraction": True},
        {"fraction": "0.5"},
        {"fraction": 5},
        {"fraction": -1},
        {"fraction": 1e300},
        {"text": 3},
        {"step": None},
        {"place": 3},
        {"kind": "issue"},
        {"issue": ISSUE.as_dict()},
        {"kind": "issue", "issue": {"code": "E196"}},
        {"kind": "issue", "issue": {**ISSUE.as_dict(), "component": 3}},
        {"kind": "issue", "issue": {**ISSUE.as_dict(), "code": ""}},
        {"kind": "issue", "issue": {**ISSUE.as_dict(), "path": "components"}},
        {"kind": "issue", "issue": {**ISSUE.as_dict(), "message": ""}},
    ],
    ids=str,
)
def test_a_message_of_another_shape_is_refused(changed: dict[str, object]) -> None:
    with pytest.raises(UnreadableReport):
        decode(json.dumps({**GOOD, **changed}).encode())


def test_a_message_that_is_not_an_object_is_refused() -> None:
    with pytest.raises(UnreadableReport):
        decode(b"[1]")
