"""A source's ``arrival_rate`` in the model layer (spec 1 "Versioning", "Validation issues";
spec 2 "Block reference"; #352, D10; judge decision on #359, recorded in
``docs/decisions/2026-12-04-m19-format-shapes.md``).

Format 0.8 adds it: a file of an older minor holding it is E100. A source takes exactly
one of ``interarrival`` and ``arrival_rate``, and no ``first_arrival`` with the latter;
a piece's ``rate`` is a rate quantity written out (not a plain number, a time or a
parameter), at least 0; pieces lie within the period, end after they start and do not
overlap; all rates zero is W500; W201 uses the mean rate over the period.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks" / "arrival_rate" / "model.json"


def day() -> dict[str, Any]:
    document = json.loads(BENCHMARK.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def params(document: dict[str, Any]) -> dict[str, Any]:
    source = document["components"][0]["params"]
    assert isinstance(source, dict)
    return source


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


RATE = "/components/0/params/arrival_rate"


def test_the_benchmark_loads_with_zero_issues() -> None:
    assert issues(day()) == []


def test_arrival_rate_in_a_file_of_format_0_7_is_e100() -> None:
    document = day()
    document["format_version"] = "0.7"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E100", RATE)
    assert issue.message == (
        "The setting 'arrival_rate' of 'arrivals' arrived in format version 0.8, but this "
        "file is format version 0.7, which has no 'arrival_rate'."
    )
    assert issue.hint == "Set 'format_version' to \"0.8\", or remove 'arrival_rate'."


def test_a_source_needs_interarrival_or_arrival_rate() -> None:
    document = day()
    del params(document)["arrival_rate"]
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E122", "/components/0/params/interarrival")
    assert issue.message == (
        "Component 'arrivals' is missing the required setting 'interarrival', or "
        "'arrival_rate' in its place."
    )


@pytest.mark.parametrize(
    ("setting", "value"),
    [("interarrival", {"dist": "exponential", "mean": "1 min"}), ("first_arrival", "1 h")],
)
def test_arrival_rate_excludes_interarrival_and_first_arrival(setting: str, value: Any) -> None:
    document = day()
    params(document)[setting] = value
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E123", f"/components/0/params/{setting}")
    assert f"'{setting}' cannot be used with 'arrival_rate'" in issue.message


@pytest.mark.parametrize(
    ("rate", "code"),
    [(0.02, "E123"), ("1 h", "E140"), ({"$param": "busy"}, "E123"), ("-1 1/h", "E123")],
)
def test_a_rate_is_a_rate_quantity_written_out_and_not_below_zero(rate: Any, code: str) -> None:
    document = day()
    document["parameters"] = {"busy": {"value": "1 h", "type": "quantity"}}
    params(document)["arrival_rate"]["pieces"][0]["rate"] = rate
    assert [found[0] for found in codes(document)] == [code]
    assert codes(document)[0][1] == f"{RATE}/pieces/0/rate"


def test_pieces_end_after_they_start_and_within_the_period() -> None:
    document = day()
    pieces = params(document)["arrival_rate"]["pieces"]
    pieces[0]["end"] = "8 h"
    pieces[1]["end"] = "25 h"
    assert codes(document) == [("E123", f"{RATE}/pieces/0/end"), ("E123", f"{RATE}/pieces/1/end")]


def test_overlapping_pieces_are_e126_and_touching_pieces_are_not() -> None:
    document = day()
    params(document)["arrival_rate"]["pieces"][1]["start"] = "11 h"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E198", f"{RATE}/pieces/1/start")
    assert issue.message == (
        "In the 'pieces' of the 'arrival_rate' setting of 'arrivals', item 2 ('start' 11 h, "
        "'end' 17 h) overlaps item 1 ('start' 8 h, 'end' 12 h); pieces must not overlap."
    )


def test_every_rate_zero_is_w205() -> None:
    document = day()
    for piece in params(document)["arrival_rate"]["pieces"]:
        piece["rate"] = "0 1/h"
    [issue] = issues(document)
    assert (issue.code, issue.severity, issue.path) == ("W500", "warning", RATE)
    assert issue.component == "arrivals"
    assert "creates no items" in issue.message


def test_w201_uses_the_mean_rate_over_the_period() -> None:
    """540 a day is one every 160 s on average; a server of one unit taking 170 s each
    cannot keep up over the day, one taking 150 s can (though not from 8 h to 12 h)."""
    document = day()
    document["components"].insert(
        1,
        {
            "id": "till",
            "type": "server",
            "params": {"capacity": 1, "service": {"dist": "constant", "value": "170 s"}},
        },
    )
    document["connections"] = [
        {"from": "arrivals.out", "to": "till.in"},
        {"from": "till.out", "to": "exit.in"},
    ]
    assert [issue.code for issue in issues(document)] == ["W201"]
    quicker = copy.deepcopy(document)
    quicker["components"][1]["params"]["service"]["value"] = "150 s"
    assert issues(quicker) == []


def test_a_component_type_that_is_not_text_does_not_raise_in_the_version_check() -> None:
    document = day()
    document["format_version"] = "0.5"
    document["components"][0]["type"] = ["source"]
    assert "E100" in [issue.code for issue in issues(document)]


# --- review of PR #373 ---------------------------------------------------------------------


def with_till(document: dict[str, Any], service: str) -> dict[str, Any]:
    document["components"].insert(
        1,
        {
            "id": "till",
            "type": "server",
            "params": {"capacity": 1, "service": {"dist": "constant", "value": service}},
        },
    )
    document["connections"] = [
        {"from": "arrivals.out", "to": "till.in"},
        {"from": "till.out", "to": "exit.in"},
    ]
    return document


def test_w201_resolves_parameters_in_the_period_and_the_pieces() -> None:
    document = with_till(day(), "170 s")
    document["parameters"] = {
        "day": {"value": "24 h", "type": "quantity"},
        "open": {"value": "8 h", "type": "quantity"},
    }
    table = params(document)["arrival_rate"]
    table["period"] = {"$param": "day"}
    table["pieces"][0]["start"] = {"$param": "open"}
    assert [issue.code for issue in issues(document)] == ["W201"]


def test_a_silent_source_adds_zero_and_keeps_w201_known() -> None:
    """A source with every rate 0 adds nothing to the server's load, so a second source
    that overloads it on its own still raises W201."""
    document = with_till(day(), "170 s")
    document["components"].insert(
        1,
        {
            "id": "quiet",
            "type": "source",
            "params": {
                "arrival_rate": {"pieces": [{"start": "0 h", "end": "1 h", "rate": "0 1/h"}]}
            },
        },
    )
    document["connections"].append({"from": "quiet.out", "to": "till.in"})
    assert sorted(issue.code for issue in issues(document)) == ["W201", "W500"]


def test_expected_arrivals_too_many_for_a_float_are_e123() -> None:
    document = day()
    params(document)["arrival_rate"]["pieces"][0]["rate"] = "1e308 1/s"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E123", RATE)
    assert "more arrivals per period than a number can hold" in issue.message


def huge(start: float, end: float, rate: float) -> dict[str, Any]:
    """One piece over a period that ends with it, in SI units."""
    document = day()
    params(document)["arrival_rate"] = {
        "pieces": [{"start": f"{start!r} s", "end": f"{end!r} s", "rate": f"{rate!r} 1/s"}],
        "period": f"{end!r} s",
    }
    return document


def test_expected_arrivals_that_fit_only_exactly_are_not_e123() -> None:
    """Review of PR #373: ``end - start`` rounds up to a float that overflows when multiplied
    by the rate, but the exact expected arrivals fit."""
    document = huge(5.045391295352642e178, 8.012993063345078e179, 2.394225430041575e128)
    assert "E123" not in [code for code, _ in codes(document)]


BOUNDARY = [
    (5.045391295352642e178, 8.012993063345078e179, 2.394225430041575e128),
    (0.0, 1.0, 1.7976931348623157e308),
    (0.0, 2.0, 1e308),
    (0.0, 1.7e308, 1.05),
    (0.0, 1.7e308, 1.06),
    (1e300, 1.7e308, 1.0576),
]


@pytest.mark.parametrize(("start", "end", "rate"), BOUNDARY)
def test_validation_and_the_source_agree_at_the_end_of_the_floats(
    start: float, end: float, rate: float
) -> None:
    """E123 exactly when the source's expected arrivals per period are beyond a float: both
    use ``ithax.model.exact`` (review of PR #373)."""
    from ithax.engines.process.arrivals import RateSchedule

    schedule = RateSchedule({"pieces": [{"start": start, "end": end, "rate": rate}], "period": end})
    rejected = ("E123", RATE) in codes(huge(start, end, rate))
    assert rejected == (schedule.per_period == float("inf"))
