"""Property: an edit the edit layer accepts leaves a valid system dynamics model valid, and
a removal it refuses is refused with E180 (review of PR #483: a rename left
``"level + 1"`` naming a component that was gone (E403), and removing a parameter used
as ``$population`` in an expression was accepted (E150)).

Models are drawn as a few stocks, flows and auxiliaries whose expressions name each other
and two parameters; each edit is a ``rename_component`` or a ``remove_parameter``.
"""

from typing import Any

from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.loading import load_document
from ithax.model.validation import InstalledEngine
from properties.profiles import examples

ENGINES = (InstalledEngine("pysd", ("system_dynamics",)),)
STOCKS = ("level", "stock_b")
PARAMETERS = ("population", "rate")


def document(terms: list[list[str]]) -> dict[str, Any]:
    """Two stocks, a flow between them and an auxiliary; ``terms`` are the operands of
    the stock ``level``'s initial value, the flow's rate and the auxiliary's equation."""
    initial, rate, equation = (" + ".join(item) if item else "1" for item in terms)
    return {
        "format_version": "0.17",
        "meta": {"name": "References"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "parameters": {name: {"type": "number", "value": 2} for name in PARAMETERS},
        "components": [
            {"id": "level", "type": "stock", "params": {"initial": f"1 + {initial}"}},
            {"id": "stock_b", "type": "stock", "params": {"initial": "0"}},
            {"id": "helper", "type": "auxiliary", "params": {"equation": f"2 * ({equation})"}},
            {
                "id": "drain",
                "type": "flow",
                "params": {"from": "level", "to": "stock_b", "rate": f"0.1 * ({rate})"},
            },
        ],
        "experiments": [{"id": "base", "length": "10 d", "time_step": "1 d"}],
    }


# A stock's initial value names only parameters, so no loop forms before the first step;
# the rate and the equation name stocks and parameters, never a flow or an auxiliary.
INITIAL = st.lists(st.sampled_from([f"${name}" for name in PARAMETERS]), max_size=3)
OPERANDS = st.lists(st.sampled_from([*STOCKS, *(f"${name}" for name in PARAMETERS)]), max_size=4)
EDITS = st.one_of(
    st.builds(
        lambda old, new: {"edit": "rename_component", "id": old, "new_id": new},
        st.sampled_from(["level", "stock_b", "helper", "drain"]),
        st.sampled_from(["tank", "level_2", "helper", "stock_b"]),
    ),
    st.builds(lambda ident: {"edit": "remove_parameter", "id": ident}, st.sampled_from(PARAMETERS)),
)


def codes(model: dict[str, Any]) -> set[str]:
    return {issue.code for issue in load_document(model, engines=ENGINES).issues}


@example(
    [["$population"], ["level"], []], {"edit": "rename_component", "id": "level", "new_id": "tank"}
)
@example([["$population"], [], []], {"edit": "remove_parameter", "id": "population"})
@settings(max_examples=examples(150), deadline=None)
@given(st.tuples(INITIAL, OPERANDS, OPERANDS).map(list), EDITS)
def test_an_accepted_edit_adds_no_error_and_a_refused_one_is_e180(
    terms: list[list[str]], edit: dict[str, Any]
) -> None:
    model = document(terms)
    before = codes(model)
    assert not {code for code in before if code.startswith("E")}, before
    outcome = apply_edits(model, [edit], SYSTEM_DYNAMICS_TYPES)
    if outcome.model is None:
        assert [issue.code for issue in outcome.issues] == ["E180"]
        return
    after = {code for code in codes(outcome.model) if code.startswith("E")}
    assert after == set(), (edit, after)
