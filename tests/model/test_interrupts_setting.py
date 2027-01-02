"""``interrupts`` of a server in the model file (spec 2 "Discipline"; #1180)."""

from typing import Any

import pytest
from test_types_of_items import bakery

from ithax.model.catalogue import PROCESS_TYPES, MeasureKind, component_metrics, measure_kind
from ithax.model.loading import load_document

TYPES = {"attribute": "product", "each": {"bread": {"equals": 1}}}
BY_PRODUCT = {"discipline": "priority", "priority_attribute": "product"}


def loaded(**oven: Any) -> Any:
    return load_document(bakery(TYPES, **oven))


def test_it_adds_a_rate_to_the_results() -> None:
    result = loaded(interrupts=True, **BY_PRODUCT)
    assert result.issues == ()
    oven = result.model.components[1]
    assert "interrupted" in component_metrics(PROCESS_TYPES["server"], oven.settings)
    assert measure_kind("oven.interrupted") is MeasureKind.RATE


@pytest.mark.parametrize("more", [{}, {"discipline": "fifo"}, {"discipline": "lifo"}])
def test_it_needs_priorities(more: dict[str, Any]) -> None:
    (issue,) = loaded(interrupts=True, **more).issues
    assert (issue.code, issue.as_dict()["path"]) == ("E122", "/components/1/params/discipline")


def test_off_it_needs_nothing() -> None:
    assert loaded(interrupts=False).issues == ()
