"""A failure's ``crew`` and ``stop_at_failed`` in the model layer (spec 2 "Failure"; #809):
an older file holding either is E100; W201 counts both; W206 lets a crew have spare units;
W208 names a stop that never comes."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.validation import warnings

ROOT = Path(__file__).resolve().parents[2]
WEAR = "/components/3/params"


def case(minutes: float = 0.1, *, shift: int | None = 2, **settings: Any) -> dict[str, Any]:
    """The ten machines and the crew of ``shift`` of the benchmark's first line, an item each
    minute served ``minutes`` minutes in a queue without a limit."""
    path = ROOT / "benchmarks" / "crew_and_breakdowns" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    document["components"] = document["components"][:5]
    document["connections"] = document["connections"][:2]
    arrivals, server, rota, wear, _ = document["components"]
    arrivals["params"]["interarrival"]["value"] = "1 min"
    del server["params"]["queue_capacity"]
    server["params"]["service"] = {"dist": "constant", "value": f"{minutes} min"}
    wear["params"].update(settings)
    if shift is None:
        document["components"].remove(rota)
    else:
        rota["params"]["shifts"][0]["capacity"] = shift
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[str]:
    return [issue.code for issue in issues(document)]


@pytest.mark.parametrize(("name", "value"), [("crew", "stays"), ("stop_at_failed", 3)])
def test_the_setting_in_a_file_of_format_0_20_is_e100(name: str, value: Any) -> None:
    document = case(**{name: value})
    document["format_version"] = "0.20"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E100", f"{WEAR}/{name}")
    assert issue.hint == f"Set 'format_version' to \"0.21\", or remove '{name}'."


@pytest.mark.parametrize(
    ("name", "value"), [("crew", "goes home"), ("stop_at_failed", 0), ("stop_at_failed", 1.5)]
)
def test_each_setting_takes_its_values_only(name: str, value: Any) -> None:
    [issue] = issues(case(**{name: value}))
    assert (issue.code, issue.path) == ("E123", f"{WEAR}/{name}")


def test_an_edit_sets_them_in_an_older_file() -> None:
    document = case()
    document["format_version"] = "0.13"
    edit = {"edit": "set_setting", "id": "moves_wear", "path": "/stop_at_failed", "value": 3}
    outcome = apply_edits(document, [edit], PROCESS_TYPES)
    assert outcome.model is not None and outcome.model["format_version"] == "0.21"


def capacity(document: dict[str, Any]) -> str:
    """The mean available capacity W201 names."""
    [issue] = [issue for issue in issues(document) if issue.code == "W201"]
    return issue.message.split("mean available capacity of ")[1].split(" ")[0]


def test_w201_counts_the_crew_and_the_failed_units() -> None:
    """Ten units, each down 0.2 of the time, and a crew of nine that moves: E[min(9, 10 - F)]
    with F binomial(10, 0.2) is 8 - 0.8^10 = 7.8926; a crew of two has 1.999996."""
    assert capacity(case(9, shift=9)) == "7.893"
    assert capacity(case(9)) == "2"
    assert codes(case(1.9)) == []


def test_w201_does_not_judge_what_it_cannot_work_out() -> None:
    """An item in service finishes when the block stops, and goes on at its unit's repair when
    the crew stays, so the block can do more than its mean capacity says."""
    assert codes(case(9, stop_at_failed=3)) == []
    assert codes(case(9, shift=None, stop_at_failed=3)) == []
    assert codes(case(9, stop_at_failed=11)) == ["W201", "W208"]
    assert codes(case(9, crew="stays")) == ["W206"]


def test_w201_says_nothing_past_the_most_processes_it_works_out() -> None:
    document = case(9)
    document["components"][1]["params"]["capacity"] = 101
    assert codes(document) == []


def test_w201_and_w208_say_nothing_of_a_number_that_cannot_be_known() -> None:
    document = case(9, stop_at_failed={"$param": "gone"})
    assert codes(document) == ["E150"]


def test_w206_lets_a_crew_that_moves_have_spare_units() -> None:
    """The units off shift take over from failed ones, so they are not idle for ever; a crew
    that stays cannot use them, and a shift may still not ask for more than there are."""
    assert codes(case()) == []
    assert codes(case(crew="stays")) == ["W206"]
    assert codes(case(shift=11)) == ["W206"]
    assert codes(case(shift=0)) == ["W201", "W206"]


def test_w208_names_a_stop_that_never_comes() -> None:
    assert codes(case(stop_at_failed=10)) == []
    [issue] = issues(case(stop_at_failed=11))
    assert (issue.code, issue.path, issue.component) == (
        "W208",
        f"{WEAR}/stop_at_failed",
        "moves_wear",
    )
    assert issue.message == (
        "The 'stop_at_failed' of failure 'moves_wear' is 11, but 'moves' has 10, so 'moves' "
        "never stops."
    )
    assert issue.hint == "Set 'stop_at_failed' to at most 10."
    document = case(stop_at_failed=2)
    del document["components"][3]["params"]["per_unit"]
    issue = next(issue for issue in issues(document) if issue.code == "W208")
    assert "takes down one at a time" in issue.message
    assert issue.hint.startswith("Set 'stop_at_failed' to 1, or set 'per_unit' to true")


def test_w208_gives_large_numbers_in_full() -> None:
    document = case(stop_at_failed=12346)
    document["components"][1]["params"]["capacity"] = 12345
    [issue] = issues(document)
    assert "is 12346, but 'moves' has 12345," in issue.message


def test_w203_is_silent_when_one_failure_stops_the_block() -> None:
    """The other units do not keep working then."""
    document = case(stop_at_failed=1, shift=None)
    del document["components"][2]["params"]["per_unit"]
    assert codes(document) == []
    del document["components"][2]["params"]["stop_at_failed"]
    [issue] = issues(document)
    assert (issue.code, issue.hint) == (
        "W203",
        "To have each unit fail on its own, set the failure's 'per_unit' to true.",
    )


def test_w201_works_with_short_numbers_however_long_the_share_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of #809: the share of a ``preventive`` failure is a ratio of floats, and its
    100th power took seconds to add up over scenarios and shifts."""
    sizes: list[int] = []

    def seen(shares: Any) -> list[int]:
        weights = real(shares)
        sizes.append(max(weight.bit_length() for weight in weights))
        return weights

    real = warnings._down_weights
    monkeypatch.setattr(warnings, "_down_weights", seen)
    preventive = {"age": "69000 min", "duration": {"dist": "constant", "value": "7.3 min"}}
    document = case(9, preventive=preventive)
    document["components"][1]["params"]["capacity"] = 100
    issues(document)
    assert sizes and max(sizes) < 100 * 32
