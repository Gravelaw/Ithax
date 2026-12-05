"""Property: a store model the loader accepts runs without raising (review of PR #398: an
order in multiples lifted the stock past the largest float, and recording it raised). The
largest stock a store can reach, ``max(initial, s + Q)`` or ``max(initial, S)``, is checked
at load (E502); every accepted store, whatever its policy and levels near and beyond float
range, runs a short replication."""

from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.engines.process.replication import run_replication
from ithax.engines.process.translate import engine_input
from ithax.model.loading import load_document
from properties.profiles import examples

#: Whole numbers around the float range: small, near 1e308 and beyond it.
LEVELS = st.one_of(
    st.integers(min_value=0, max_value=50),
    st.integers(min_value=int(1e307), max_value=2**1025),
)


def document(store: dict[str, Any]) -> dict[str, Any]:
    constant = {"dist": "constant", "value": "1 s"}
    return {
        "format_version": "0.15",
        "meta": {"name": "Store"},
        "domain": "process",
        "components": [
            {"id": "arrivals", "type": "source", "params": {"interarrival": constant}},
            {"id": "shelf", "type": "store", "params": {"lead_time": constant, **store}},
            {"id": "exit", "type": "sink", "params": {}},
        ],
        "connections": [
            {"from": "arrivals.out", "to": "shelf.in"},
            {"from": "shelf.out", "to": "exit.in"},
        ],
        "experiments": [{"id": "e", "length": "6 s", "replications": 2, "seed": 1}],
        "run": {"target": "local", "fidelity": "standard"},
    }


@settings(max_examples=examples(60, at_most=500))
@given(
    initial=LEVELS,
    point=LEVELS,
    quantity=LEVELS.map(lambda value: value + 1),
    up_to=st.none() | LEVELS.map(lambda value: value + 1),
    multiples=st.booleans(),
    periodic=st.booleans(),
)
def test_an_accepted_store_runs(
    initial: int, point: int, quantity: int, up_to: int | None, multiples: bool, periodic: bool
) -> None:
    store: dict[str, Any] = {"initial": initial}
    if up_to is None:
        store |= {"reorder_point": point, "order_quantity": quantity, "multiples": multiples}
    else:
        store |= {"order_up_to": up_to}
    if periodic:
        store["review_period"] = "2 s"
    result = load_document(document(store))
    if result.model is None or any(issue.severity == "error" for issue in result.issues):
        return
    for replication in (0, 1):
        assert run_replication(engine_input(result.model, "e"), 0, replication, lambda: False)
