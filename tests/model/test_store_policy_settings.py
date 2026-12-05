"""A store's policy settings in the model layer (#355; D11, M4-15; spec 2 "Store"):
``review_period``, ``order_up_to`` and ``multiples``, added in format 0.15. ``order_up_to``
takes the place of ``order_quantity`` and, optionally, of ``reorder_point``."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
PARAMS = "/components/1/params"


def case(name: str) -> dict[str, Any]:
    path = ROOT / "benchmarks" / name / "model.json"
    document = json.loads(path.read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def params(document: dict[str, Any]) -> dict[str, Any]:
    found = document["components"][1]["params"]
    assert isinstance(found, dict)
    return found


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


@pytest.mark.parametrize("name", ["store_periodic", "store_multiples"])
def test_the_benchmarks_load_with_zero_issues(name: str) -> None:
    assert issues(case(name)) == []


@pytest.mark.parametrize(
    ("name", "setting"),
    [
        ("store_periodic", "review_period"),
        ("store_periodic", "order_up_to"),
        ("store_multiples", "multiples"),
    ],
)
def test_each_setting_in_a_file_of_format_0_14_is_e100(name: str, setting: str) -> None:
    document = case(name)
    document["format_version"] = "0.14"
    found = [issue for issue in issues(document) if issue.path == f"{PARAMS}/{setting}"]
    [issue] = found
    assert issue.code == "E100"
    assert issue.hint == f"Set 'format_version' to \"0.15\", or remove '{setting}'."


@pytest.mark.parametrize(("setting", "value"), [("order_quantity", 5), ("multiples", True)])
def test_order_up_to_with_a_fixed_quantity_is_e500(setting: str, value: Any) -> None:
    document = case("store_periodic")
    params(document)[setting] = value
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E500", f"{PARAMS}/{setting}")
    assert "order_up_to" in issue.message


def test_multiples_false_with_order_up_to_is_allowed() -> None:
    document = case("store_periodic")
    params(document)["multiples"] = False
    assert issues(document) == []


@pytest.mark.parametrize("reorder_point", [20, 25])
def test_order_up_to_at_or_below_the_reorder_point_is_e501(reorder_point: int) -> None:
    document = case("store_periodic")
    params(document)["reorder_point"] = reorder_point
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E501", f"{PARAMS}/order_up_to")


def test_a_reorder_point_below_order_up_to_is_allowed() -> None:
    document = case("store_periodic")
    params(document)["reorder_point"] = 12  # (R, s, S)
    assert issues(document) == []


@pytest.mark.parametrize("setting", ["reorder_point", "order_quantity"])
def test_without_order_up_to_the_fixed_settings_are_required(setting: str) -> None:
    document = case("store_multiples")
    del params(document)[setting]
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E122", f"{PARAMS}/{setting}")
    assert issue.message.endswith(f"'{setting}', or 'order_up_to' in its place.")


@pytest.mark.parametrize(("setting", "value"), [("review_period", "0 h"), ("order_up_to", 0)])
def test_out_of_range_values_are_e123(setting: str, value: Any) -> None:
    document = case("store_periodic")
    params(document)[setting] = value
    found = [issue.code for issue in issues(document) if issue.path == f"{PARAMS}/{setting}"]
    assert found == ["E123"]


@pytest.mark.parametrize("setting", ["reorder_point", "order_up_to"])
@pytest.mark.parametrize("parameter", ["nope", "wait"])
def test_a_reference_that_does_not_fit_is_left_to_its_own_issue(
    setting: str, parameter: str
) -> None:
    """Pre-push review (spec 1 "Issues": no input makes a loader raise): a level naming an
    unknown parameter (E150) or a parameter of another type (E152) gets that issue alone,
    and E501 does not compare it."""
    document = case("store_periodic")
    document["parameters"] = {"wait": {"value": "1 h", "type": "quantity"}}
    params(document)["reorder_point"] = 12
    params(document)[setting] = {"$param": parameter}
    found = [(issue.code, issue.path) for issue in issues(document)]
    assert found == [("E150" if parameter == "nope" else "E152", f"{PARAMS}/{setting}")]


def test_e501_holds_for_every_value_of_a_parameter() -> None:
    """E501 is checked for each value the model gives a parameter: a reorder point of 15 to
    25 meets an order-up-to level of 20 at 20."""
    document = case("store_periodic")
    document["parameters"] = {"low": {"value": 15, "type": "integer", "min": 15, "max": 25}}
    params(document)["reorder_point"] = {"$param": "low"}
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E501", f"{PARAMS}/order_up_to")


BIG = int(1e308)  # exactly a float; twice it is not


@pytest.mark.parametrize(
    ("settings", "at"),
    [
        # Codex's case on PR #398: the review at 0 orders 2Q with multiples.
        ({"reorder_point": BIG, "order_quantity": BIG, "multiples": True}, "order_quantity"),
        # Without multiples too: each demand at or below s orders Q, up to s + Q on hand.
        ({"reorder_point": BIG, "order_quantity": BIG}, "order_quantity"),
    ],
)
def test_a_stock_beyond_the_floats_is_e502(settings: dict[str, Any], at: str) -> None:
    """Review of PR #398: a store's largest stock on hand, the larger of ``initial`` and
    s + Q (or S), must be a float, or its time average cannot be kept."""
    document = case("store_periodic")
    store = params(document)
    for name in ("order_up_to", "reorder_point", "order_quantity", "multiples"):
        store.pop(name, None)
    store.update(settings)
    store.setdefault("initial", 0)
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E502", f"{PARAMS}/{at}")


def test_the_largest_float_stock_is_allowed() -> None:
    document = case("store_periodic")
    params(document)["order_up_to"] = BIG
    assert issues(document) == []


@pytest.mark.parametrize(
    ("settings", "at"),
    [({"order_up_to": 10**309}, "order_up_to"), ({"initial": 10**309}, "initial")],
)
def test_a_level_beyond_the_floats_is_e123(settings: dict[str, Any], at: str) -> None:
    """A single level beyond the floats is E123, as every plain number is (review of PR
    #402), and E502 then leaves it alone."""
    document = case("store_periodic")
    params(document).update(settings)
    assert [(issue.code, issue.path) for issue in issues(document)] == [("E123", f"{PARAMS}/{at}")]
