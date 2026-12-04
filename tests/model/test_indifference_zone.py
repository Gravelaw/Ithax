"""A search's ``indifference_zone`` (format 0.6; #108; judge decision on #300,
``docs/decisions/2026-12-03-ranking-and-selection-rule.md``, condition 1).

Optional and above 0, in the same forms as a constraint's ``value`` and of the kind the
search objective's metric is measured in, converted at load. A bad value is E170. The key in
a file whose ``format_version`` is below 0.6 is E100 with a hint.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_document
from ithax.model.units import Dimension, Quantity

ROOT = Path(__file__).resolve().parents[2]
MACHINES: dict[str, Any] = json.loads(
    (ROOT / "templates" / "how_many_machines" / "model.json").read_text(encoding="utf-8")
)


def machines(zone: Any, version: str = "0.6", metric: str | None = None) -> dict[str, Any]:
    """The how-many-machines template (its search minimises ``till.wait.mean``, a time),
    with ``indifference_zone`` set on its search."""
    document = copy.deepcopy(MACHINES)
    document["format_version"] = version
    if metric is not None:
        document["objectives"][0]["metric"] = metric
    document["experiments"][0]["search"]["indifference_zone"] = zone
    return document


def issues_of(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in load_document(document).issues]


ZONE_PATH = "/experiments/0/search/indifference_zone"


def test_the_template_has_no_zone() -> None:
    result = load_document(copy.deepcopy(MACHINES))
    assert result.model is not None
    search = result.model.experiments[0].search
    assert search is not None
    assert search.indifference_zone is None


def test_a_time_zone_is_converted_to_seconds() -> None:
    result = load_document(machines("30 s"))
    assert not result.errors, result.errors
    assert result.model is not None
    search = result.model.experiments[0].search
    assert search is not None
    assert search.indifference_zone == Quantity(30.0, Dimension.TIME)
    minutes = load_document(machines("0.5 min")).model
    assert minutes is not None
    found = minutes.experiments[0].search
    assert found is not None
    assert found.indifference_zone == Quantity(30.0, Dimension.TIME)


def test_a_plain_number_for_a_plain_metric() -> None:
    result = load_document(machines(0.02, metric="till.utilization"))
    assert not result.errors, result.errors
    assert result.model is not None
    search = result.model.experiments[0].search
    assert search is not None
    assert search.indifference_zone == 0.02


@pytest.mark.parametrize("zone", ["0 s", "-5 s"])
def test_a_zone_not_above_zero_is_e170(zone: str) -> None:
    assert ("E170", ZONE_PATH) in issues_of(machines(zone))


def test_a_zone_of_the_wrong_kind_is_e170() -> None:
    document = machines(5)
    issues = load_document(document).issues
    found = [issue for issue in issues if issue.path == ZONE_PATH]
    assert [issue.code for issue in found] == ["E170"]
    assert "is measured in time" in found[0].message
    assert ("E170", ZONE_PATH) in issues_of(machines("30 1/h"))


@pytest.mark.parametrize("version", ["0.0", "0.1", "0.2", "0.3", "0.4", "0.5"])
def test_the_key_in_an_older_minor_is_e100(version: str) -> None:
    issues = load_document(machines("30 s", version=version)).issues
    found = [issue for issue in issues if issue.path == ZONE_PATH]
    assert [issue.code for issue in found] == ["E100"]
    assert "Set 'format_version' to \"0.6\"" in (found[0].hint or "")
