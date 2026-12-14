"""Property: no system dynamics expression the loader accepts makes a run raise anything
but an issue (fifth review of PR #486, the third finding of the class: expressions within
``MAX_DEPTH`` that mix kinds per level made PySD's parser, CPython's compiler or the checked
module's rewrite raise RecursionError or SyntaxError, an engine crash).

Each expression wraps ``level`` in levels drawn from calls around short sums, products of
parenthesised sums, unary minus, powers and two-argument calls, up to ``MAX_DEPTH`` deep,
with a long flat sum added at some levels. A run ends "done", or stops with an issue: E411
when the engine cannot take the model, E409 for a value that is not finite.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.engines.adapter import RunIssue
from ithax.engines.system_dynamics.adapter import PysdAdapter
from ithax.model.loading import load_document
from ithax.model.sd_expressions import MAX_DEPTH
from ithax.runs.manager import run_experiment
from properties.profiles import examples

#: One level each: ``{}`` is the expression inside.
LEVELS = (
    "abs({} + 1)",
    "abs(1 + {})",
    "2 * ({} + 1)",
    "1 * ({} + 1)",
    "-{}",
    "1 ^ ({})",
    "max(1, {})",
    "({}) + 1 + 1 + 1",
)


def model(rate: str) -> dict[str, Any]:
    return {
        "format_version": "0.17",
        "meta": {"name": "Tank"},
        "domain": "system_dynamics",
        "time_unit": "s",
        "components": [
            {"id": "level", "type": "stock", "params": {"initial": "1"}},
            {"id": "fill", "type": "flow", "params": {"from": None, "to": "level", "rate": rate}},
        ],
        "experiments": [{"id": "base", "length": "2 s", "time_step": "1 s"}],
    }


@st.composite
def expressions(draw: st.DrawFn) -> str:
    text = "level"
    for _ in range(draw(st.integers(1, MAX_DEPTH))):
        text = draw(st.sampled_from(LEVELS)).format(text)
        if draw(st.integers(0, 9)) == 0:
            text = f"({text})" + " + 1" * draw(st.integers(1, 300))
    return text


def stops_with_an_issue_or_runs(rate: str) -> None:
    loaded = load_document(model(rate))
    if loaded.model is None:
        assert {issue.code for issue in loaded.issues} <= {"E404"}, loaded.issues
        return
    with TemporaryDirectory() as folder:
        try:
            outcome = run_experiment(PysdAdapter(), loaded.model, "base", Path(folder))
        except RunIssue as stopped:
            assert stopped.issue.code in ("E409", "E411"), stopped.issue
        else:
            assert outcome.state == "done"


# At most 300 in a long profile: each example is a PySD translation, about 0.12 s, and the
# nightly run's 20,000 would pass fuzz.yml's 20 minutes (sixth review of PR #486).
@settings(max_examples=examples(25, at_most=300), deadline=None)
@given(expressions())
# The reviewer's cases: products of parenthesised sums, and calls around sums.
@example("1 * (" * 21 + "level" + " + 1)" * 21)
@example("abs(1 + " * 32 + "level" + ")" * 32)
@example("abs(" * 24 + "level" + (" + 1" * 8 + ")") * 24)
@example(" + ".join(["1"] * 10_000))
def test_an_accepted_expression_runs_or_stops_with_an_issue(rate: str) -> None:
    stops_with_an_issue_or_runs(rate)
