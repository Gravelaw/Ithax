"""SPAR-H, the chance that a person fails a task (spec 5 "People in models" (d); #238, #779).

Gertman and others, *The SPAR-H Human Reliability Analysis Method*, NUREG/CR-6883 (2005), a
report of the US Nuclear Regulatory Commission: a nominal probability times eight performance
shaping factors, each a level of the worksheets' tables (Appendix A, at power) or a number of the
user's own. With three or more negative factors (above 1) the worksheets adjust the product, so
that it stays below 1 (section 2.5; the rule chosen in #238).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ithax.calculators.calculator import Answer, Calculator, Citation, Value
from ithax.calculators.fields import BAD_INPUT, Field, Group, Level, Number, Problems

__all__ = ["SPAR_H"]

#: Section 2.5: the nominal probability of failing a diagnosis and an action.
_NOMINAL = {"diagnosis": 0.01, "action": 0.001}
#: From this many negative factors the product is adjusted.
_ADJUSTED_FROM = 3
#: A level whose probability of failure is 1.0, whatever the other factors.
_CERTAIN = math.inf

_Levels = Mapping[str, tuple[str, float]]
_NORMAL = {"nominal": ("Nominal", 1.0)}


def _levels(*rows: tuple[str, str, float]) -> _Levels:
    return {name: (f"{text} ({value:g})", value) for name, text, value in rows}


_STRESS = {**_NORMAL, **_levels(("high", "High", 2), ("extreme", "Extreme", 5))}
_COMPLEXITY = {
    **_NORMAL,
    **_levels(("moderate", "Moderately complex", 2), ("high", "Highly complex", 5)),
}
_PROCEDURES = {
    **_NORMAL,
    **_levels(
        ("poor", "Available, but poor", 5),
        ("incomplete", "Incomplete", 20),
        ("not_available", "Not available", 50),
    ),
}
_ERGONOMICS = {
    **_NORMAL,
    **_levels(
        ("good", "Good", 0.5), ("poor", "Poor", 10), ("missing", "Missing or misleading", 50)
    ),
}
_FITNESS = {
    **_NORMAL,
    **_levels(("degraded", "Degraded fitness", 5)),
    "unfit": ("Unfit (certain to fail)", _CERTAIN),
}
_NO_TIME = {"inadequate": ("Inadequate time (certain to fail)", _CERTAIN)}

#: The factors, and each one's levels for a diagnosis and for an action.
_FACTORS: tuple[tuple[str, str, _Levels, _Levels], ...] = (
    (
        "time",
        "Available time",
        {
            **_NORMAL,
            **_levels(
                ("expansive", "More than twice the nominal time, and over 30 min", 0.01),
                ("extra", "Up to twice the nominal time, and over 30 min", 0.1),
                ("barely_adequate", "Barely adequate, about 2/3 of the nominal time", 10),
            ),
            **_NO_TIME,
        },
        {
            **_NORMAL,
            **_levels(
                ("expansive", "At least 50 times the time required", 0.01),
                ("extra", "At least 5 times the time required", 0.1),
                ("barely_adequate", "About the time required", 10),
            ),
            **_NO_TIME,
        },
    ),
    ("stress", "Stress", _STRESS, _STRESS),
    (
        "complexity",
        "Complexity",
        {**_COMPLEXITY, **_levels(("obvious", "Obvious diagnosis", 0.1))},
        _COMPLEXITY,
    ),
    (
        "experience",
        "Experience and training",
        {**_NORMAL, **_levels(("high", "High", 0.5), ("low", "Low", 10))},
        {**_NORMAL, **_levels(("high", "High", 0.5), ("low", "Low", 3))},
    ),
    (
        "procedures",
        "Procedures",
        {**_PROCEDURES, **_levels(("symptom", "Diagnostic or symptom oriented", 0.5))},
        _PROCEDURES,
    ),
    ("ergonomics", "Ergonomics and displays", _ERGONOMICS, _ERGONOMICS),
    ("fitness", "Fitness for duty", _FITNESS, _FITNESS),
    (
        "work_processes",
        "Work processes",
        {**_NORMAL, **_levels(("good", "Good", 0.8), ("poor", "Poor", 2))},
        {**_NORMAL, **_levels(("good", "Good", 0.5), ("poor", "Poor", 5))},
    ),
)


def _part(part: str, title: str, description: str) -> Field:
    own = Number(0.001, 1000)
    factors = []
    for name, factor, diagnosis, action in _FACTORS:
        levels = Level(diagnosis if part == "diagnosis" else action, own)
        factors.append(Field(name, factor, levels, required=False, default=1.0))
    return Field(part, title, Group(tuple(factors)), description, required=False)


#: The least probability the method gives: "a lower bound cut-off of 1.0E-5 for HEPs is
#: suggested" (the executive summary of NUREG/CR-6883).
_LEAST = 1e-5


def _probability(part: str, factors: Mapping[str, float]) -> tuple[float, bool]:
    """The probability of failing ``part`` before the cut-off, and whether the product was
    adjusted."""
    nominal, product = _NOMINAL[part], math.prod(factors.values())
    if math.isinf(product):
        return 1.0, False
    if sum(factor > 1 for factor in factors.values()) >= _ADJUSTED_FROM:
        return nominal * product / (nominal * (product - 1) + 1), True
    return min(nominal * product, 1.0), False


def _spar_h(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    parts = [(part, values[part]) for part in _NOMINAL if values[part] is not None]
    if not parts:
        message = "The task needs a 'diagnosis' part, an 'action' part or both."
        hint = "Add 'action': {} for an action whose factors are all nominal."
        problems.add(("inputs",), message, hint, BAD_INPUT)
        return None
    shown, total = [], 0.0
    for part, factors in parts:
        probability, adjusted = _probability(part, factors)
        kept = max(probability, _LEAST)
        total += kept
        shown.append(Value(part, f"Probability of failing the {part}", kept))
        words = "yes" if adjusted else "no"
        shown.append(Value(f"{part}_adjusted", f"{part.capitalize()} adjusted", words, None))
        words = "yes" if probability < _LEAST else "no"
        title = f"{part.capitalize()} raised to the least, 0.00001"
        shown.append(Value(f"{part}_raised", title, words, None))
    shown.append(Value("total", "Probability of failing the task", min(total, 1.0)))
    return Answer(tuple(shown))


SPAR_H = Calculator(
    kind="spar_h",
    title="Human error probability (SPAR-H)",
    summary=(
        "The probability that a person fails a task, from a nominal probability and eight "
        "conditions such as time, stress and procedures. A condition left out is nominal, and no "
        "part is given less than 0.00001. "
        "Dependency between tasks is not included."
    ),
    domain="human_reliability",
    fields=(
        _part("diagnosis", "Diagnosis", "Working out what is wrong or what to do."),
        _part("action", "Action", "Carrying out what was decided."),
    ),
    citation=Citation(
        formula=(
            "Gertman, Blackman, Marble, Byers and Smith (2005), The SPAR-H Human Reliability "
            "Analysis Method, NUREG/CR-6883, section 2.5 and the worksheets of Appendix A"
        ),
        example="Section 2.5.1, Examples 1 and 2",
        url="https://www.nrc.gov/reading-rm/doc-collections/nuregs/contract/cr6883/",
    ),
    example={
        "diagnosis": {"procedures": 10, "ergonomics": 20, "complexity": "moderate"},
        "action": {"work_processes": 0.8, "experience": 0.8, "time": "extra"},
    },
    compute=_spar_h,
)
