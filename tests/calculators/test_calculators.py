"""What every calculator keeps to (spec 5 "Service and MCP", Calculators; #779): its entry is
whole, its own example has an answer, and whatever is wrong with an input is an issue at its
place; ``tests/properties/test_calculators_never_raise.py`` holds that none raises."""

import copy
import dataclasses
import json
import math
from typing import Any

import jsonschema
import pytest

from ithax.calculators import CALCULATORS, Answer, Calculator, Value
from ithax.calculators.fields import MOST_ISSUES

EACH = pytest.mark.parametrize("calculator", CALCULATORS.values(), ids=list(CALCULATORS))

#: The domains of M24, whose answers have no `not_shown` yet.
SILENT = {"ergonomics", "human_reliability", "reliability", "inventory"}


@EACH
def test_the_entry_is_whole_and_its_example_matches_its_schema(calculator: Calculator) -> None:
    entry = json.loads(json.dumps(calculator.entry(), allow_nan=False))
    assert set(entry) == {
        *("kind", "title", "summary", "domain", "inputs", "citation", "example"),
        "rows",
    }
    assert entry["citation"]["formula"] and entry["citation"]["example"]
    jsonschema.Draft202012Validator.check_schema(entry["inputs"])
    jsonschema.validate(entry["example"], entry["inputs"])


@EACH
def test_the_example_has_an_answer_whose_rows_fit_their_columns(calculator: Calculator) -> None:
    done = calculator.calculate(copy.deepcopy(dict(calculator.example)))
    assert done.answer is not None and done.issues == ()
    assert done.answer.values or done.answer.tables
    for table in done.answer.tables:
        assert table.rows and all(len(row) == len(table.columns) for row in table.rows)


@EACH
def test_an_answer_says_what_it_does_not_show(
    calculator: Calculator,
) -> None:
    """Spec 5 "Statistics, quality and money" and spec 7 "Calculators of machine parts and
    rolling"; the calculators of M24 have nothing to say yet."""
    done = calculator.calculate(copy.deepcopy(dict(calculator.example)))
    assert done.answer is not None
    told = done.answer.not_shown
    assert bool(told) == (calculator.domain not in SILENT)
    assert all(one.endswith(".") and len(one) < 400 for one in told)


def replaced(value: Any, at: tuple[str | int, ...], new: object) -> Any:
    if not at:
        return new
    changed = copy.deepcopy(value)
    inner = changed
    for key in at[:-1]:
        inner = inner[key]
    inner[at[-1]] = new
    return changed


NIOSH = CALCULATORS["niosh_lifting"]


@pytest.mark.parametrize(
    ("at", "value", "path", "said"),
    [
        (("load",), -1, "/inputs/load", "'Load' must be a number from 0 to 10,000."),
        (("load",), True, "/inputs/load", "'Load' must be a number from 0 to 10,000."),
        (("units",), "si", "/inputs/units", "'Units' must be one of 'metric', 'us'."),
        (("origin",), 3, "/inputs/origin", "'Origin' must be an object of named inputs."),
        (("origin",), {"vertical": 1}, "/inputs/origin/horizontal", "'Origin' needs 'horizontal'"),
        (("origin", "x"), 1, "/inputs/origin/x", "'Origin' has no input 'x'."),
    ],
)
def test_a_wrong_input_is_e412_at_its_place(
    at: tuple[str, ...], value: object, path: str, said: str
) -> None:
    (issue,) = NIOSH.calculate(replaced(dict(NIOSH.example), at, value)).issues
    assert (issue.code, issue.path) == ("E412", path)
    assert issue.message.startswith(said)


def test_a_level_is_a_name_or_a_number() -> None:
    spar_h = CALCULATORS["spar_h"]
    (name,) = spar_h.calculate({"action": {"stress": "huge"}}).issues
    assert name.message == "'Stress' has no level 'huge'."
    (number,) = spar_h.calculate({"action": {"stress": 0}}).issues
    assert number.message == "'Stress' must be a number from 0.001 to 1,000."


def test_the_issues_of_one_calculation_are_bounded() -> None:
    unknown = {f"x{at}": 1 for at in range(10_000)}
    assert len(NIOSH.calculate({**NIOSH.example, **unknown}).issues) == MOST_ISSUES


@pytest.mark.parametrize("wrong", [math.inf, math.nan])
def test_an_answer_that_is_not_finite_is_e413(wrong: float) -> None:
    never = Answer((Value("x", "X", wrong),))
    broken = dataclasses.replace(NIOSH, compute=lambda values, problems: never)
    done = broken.calculate(dict(NIOSH.example))
    assert done.answer is None
    assert [(issue.code, issue.path) for issue in done.issues] == [("E413", "/inputs")]


def test_what_a_row_of_a_file_is_to_each_calculator() -> None:
    of = {kind: one.rows for kind, one in CALCULATORS.items() if one.rows != "apart"}
    assert of == {
        "lot_sizing": "periods",
        "linear_regression": "together",
        "defectives_chart": "together",
        "investment": "periods",
    }


def test_a_control_chart_names_the_columns_that_its_drawing_needs() -> None:
    drawn = 0
    for calculator in CALCULATORS.values():
        answer = calculator.calculate(copy.deepcopy(dict(calculator.example))).answer
        assert answer is not None
        for table in answer.tables:
            if table.chart is None:
                continue
            drawn += 1
            names = {column.name for column in table.columns}
            assert table.chart == "control"
            assert {"value", "lower", "centre", "upper", "signal"} <= names
    assert drawn == 3
