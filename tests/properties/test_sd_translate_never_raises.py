"""Property: no system dynamics model the loader accepts makes the PySD adapter's
``translate`` raise (review of PR #486: an unused quantity parameter, an unused whole
number no float holds, and a used one set by a scenario each passed validation and then
raised). Models draw parameters of each type and size, use some of them in an expression,
and set some in a scenario."""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.engines.system_dynamics.adapter import PysdAdapter
from ithax.model.loading import load_document
from properties.profiles import examples

VALUES = st.one_of(
    st.builds(lambda n: {"type": "integer", "value": n}, st.integers(-(2**1100), 2**1100)),
    st.builds(lambda x: {"type": "number", "value": x}, st.floats(-1e300, 1e300)),
    st.just({"type": "quantity", "value": "2 min"}),
)
NAMES = ("a", "b", "c")


@st.composite
def models(draw: st.DrawFn) -> dict[str, Any]:
    parameters = {name: draw(VALUES) for name in NAMES}
    used = draw(st.lists(st.sampled_from(NAMES), unique=True, max_size=3))
    scenario = draw(st.dictionaries(st.sampled_from(NAMES), st.integers(-(2**1100), 2**1100)))
    rate = " + ".join(["1", *(f"${name}" for name in used)])
    return {
        "format_version": "0.17",
        "meta": {"name": "Translate"},
        "domain": "system_dynamics",
        "time_unit": "s",
        "parameters": parameters,
        "components": [
            {"id": "level", "type": "stock", "params": {"initial": "0"}},
            {"id": "fill", "type": "flow", "params": {"from": None, "to": "level", "rate": rate}},
        ],
        "experiments": [
            {
                "id": "base",
                "length": "2 s",
                "time_step": "1 s",
                "scenarios": [{"id": "set", "set": scenario}] if scenario else [],
            }
        ],
    }


@example(
    {
        "format_version": "0.17",
        "meta": {"name": "Unused"},
        "domain": "system_dynamics",
        "time_unit": "s",
        "parameters": {
            "pause": {"type": "quantity", "value": "2 min"},
            "huge": {"type": "integer", "value": 10**400},
        },
        "components": [{"id": "level", "type": "stock", "params": {"initial": "1"}}],
        "experiments": [{"id": "base", "length": "2 s", "time_step": "1 s"}],
    }
)
@settings(max_examples=examples(150), deadline=None)
@given(models())
def test_translate_never_raises_on_a_model_that_loads(document: dict[str, Any]) -> None:
    result = load_document(document)
    if result.model is None:
        return
    with TemporaryDirectory() as folder:
        PysdAdapter().translate(result.model, "base", Path(folder))
