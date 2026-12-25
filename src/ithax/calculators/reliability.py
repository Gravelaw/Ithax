"""Reliability block diagrams and the life of redundant units (spec 5 "Reliability and
maintenance"; #238, #780). Closed forms, from the NIST/SEMATECH e-Handbook of Statistical
Methods, sections 8.1.8.2 to 8.1.8.4, and Rausand, *System Reliability Theory*, chapter 4.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.calculators.calculator import Answer, Calculator, Citation, Column, Table, Value
from ithax.calculators.fields import Field, Group, Name, Number, Problems, QuantityOf, Rows
from ithax.calculators.networks import arranged, groups_field
from ithax.model.issues import quoted
from ithax.model.units import Dimension

__all__ = ["BLOCK_DIAGRAM", "REDUNDANT_MTTF"]

#: A block diagram does not reduce by series, parallel and k-out-of-n steps.
NOT_REDUCIBLE = "E410"

#: Seconds, from a microsecond to some 30 million years; rates are the reciprocals.
_SHORTEST, _LONGEST = 1e-6, 1e15
_MOST_BLOCKS = 500


@dataclass(frozen=True)
class _Works:
    """The probability that something works and that it does not, each kept to its own digits:
    1 minus one loses the other's when it is small."""

    yes: float
    no: float


def _all(parts: Sequence[_Works]) -> _Works:
    """All of ``parts`` work: the product rule (NIST 8.1.8.2). A ``no`` of 1 may be a rounded
    one, whose ``yes`` still counts."""
    works = math.prod(part.yes for part in parts)
    if any(part.no == 1 for part in parts):
        return _Works(works, 1.0)
    return _Works(works, 0.0 - math.expm1(math.fsum(math.log1p(-part.no) for part in parts)))


def _at_least(needed: int, parts: Sequence[_Works]) -> _Works:
    """At least ``needed`` of ``parts`` work (NIST 8.1.8.4, for units that need not be alike):
    the chance of each number of working units, one unit added at a time. Every term is
    positive, so no digits are lost; the terms of a sum are rounded, so it can pass 1."""
    chances = [1.0]
    for part in parts:
        chances = [
            (chances[count] * part.no if count < len(chances) else 0.0)
            + (chances[count - 1] * part.yes if count else 0.0)
            for count in range(len(chances) + 1)
        ]
    works, fails = math.fsum(chances[needed:]), math.fsum(chances[:needed])
    return _Works(min(works, 1.0), min(fails, 1.0))


def _combined(group: Mapping[str, Any], known: Mapping[str, _Works]) -> _Works:
    parts = [known[name] for name in group["of"]]
    if group["kind"] == "series":
        return _all(parts)
    if group["kind"] == "parallel":  # it fails when all fail (NIST 8.1.8.3)
        fails = _all([_Works(part.no, part.yes) for part in parts])
        return _Works(fails.no, fails.yes)
    return _at_least(group["needed"], parts)


def _block(at: int, block: Mapping[str, Any], problems: Problems) -> _Works | None:
    """A block's reliability, or its availability MTTF / (MTTF + MTTR)."""
    reliability, up, down = block["reliability"], block["mttf"], block["mttr"]
    if reliability is not None and up is None and down is None:
        return _Works(reliability, 1 - reliability)
    if reliability is None and up is not None and down is not None:
        return _Works(up / (up + down), down / (up + down))
    message = f"{quoted(block['id'])} needs a 'reliability', or both 'mttf' and 'mttr'."
    problems.add(("inputs", "blocks", at), message, "Give one or the other.")
    return None


def _held_twice(groups: Sequence[Mapping[str, Any]], problems: Problems) -> bool:
    seen: set[str] = set()
    for at, group in enumerate(groups):
        for position, name in enumerate(group["of"]):
            if name in seen:
                problems.add(
                    ("inputs", "groups", at, "of", position),
                    f"{quoted(name)} is drawn twice, so the diagram does not reduce by series, "
                    "parallel and k-out-of-n steps.",
                    "Draw each block once, or use the fault tree calculator, whose events may be "
                    "shared.",
                    NOT_REDUCIBLE,
                )
                return True
            seen.add(name)
    return False


def _diagram(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    blocks, groups = values["blocks"], values["groups"]
    order = arranged(blocks, groups, "blocks", problems)
    if order is None or _held_twice(groups, problems):
        return None
    known: dict[str, _Works] = {}
    for at, block in enumerate(blocks):
        found = _block(at, block, problems)
        if found is not None:
            known[block["id"]] = found
    repaired = {block["reliability"] is None for block in blocks}
    if len(known) == len(blocks) and len(repaired) > 1:
        message = "Some blocks have a 'reliability' and others 'mttf' and 'mttr'."
        problems.add(("inputs", "blocks"), message, "Give the same for every block.")
    if problems.issues:
        return None
    for group in order:
        known[group["id"]] = _combined(group, known)
    word = "Availability" if repaired == {True} else "Reliability"
    fails = "Unavailability" if repaired == {True} else "Probability of failure"
    whole = known[order[-1]["id"]]
    columns = (Column("group", "Group", None), Column("works", word), Column("fails", fails))
    rows = tuple((group["id"], known[group["id"]].yes, known[group["id"]].no) for group in order)
    return Answer(
        (Value("works", f"{word} of the system", whole.yes), Value("fails", fails, whole.no)),
        (Table("groups", "Each group", columns, rows),),
    )


_TIME = QuantityOf(Dimension.TIME, _SHORTEST, _LONGEST)

BLOCK_DIAGRAM = Calculator(
    kind="block_diagram",
    title="Reliability block diagram",
    summary=(
        "The reliability of a system of blocks in series, in parallel and k out of n, nested as "
        "deep as needed, or its long-run availability from each block's mean time to failure "
        "and to repair. The blocks fail independently."
    ),
    domain="reliability",
    fields=(
        Field(
            "blocks",
            "Blocks",
            Rows(
                Group(
                    (
                        Field("id", "Name", Name()),
                        Field(
                            "reliability",
                            "Reliability",
                            Number(0, 1),
                            "The probability that it works; or give the two times.",
                            required=False,
                        ),
                        Field("mttf", "Mean time to failure", _TIME, required=False),
                        Field(
                            "mttr",
                            "Mean time to repair",
                            QuantityOf(Dimension.TIME, _SHORTEST, _LONGEST, zero=True),
                            required=False,
                        ),
                    )
                ),
                _MOST_BLOCKS,
            ),
        ),
        groups_field(
            "Groups",
            {
                "series": "Series: all must work",
                "parallel": "Parallel: one must work",
                "k_of_n": "k out of n must work",
            },
            "Each combines blocks and other groups; the one that no other holds is the system.",
        ),
    ),
    citation=Citation(
        formula=(
            "NIST/SEMATECH e-Handbook of Statistical Methods, sections 8.1.8.2 to 8.1.8.4; "
            "availability: Rausand, System Reliability Theory, chapter 4"
        ),
        example=(
            "Two blocks in series with a parallel pair, 0.95, 0.90, 0.80 and 0.80: 0.8208 by the "
            "handbook's formulas"
        ),
        url="https://www.itl.nist.gov/div898/handbook/apr/section1/apr182.htm",
    ),
    example={
        "blocks": [
            {"id": "pump", "reliability": 0.95},
            {"id": "motor", "reliability": 0.9},
            {"id": "valve a", "reliability": 0.8},
            {"id": "valve b", "reliability": 0.8},
        ],
        "groups": [
            {"id": "valves", "kind": "parallel", "of": ["valve a", "valve b"]},
            {"id": "system", "kind": "series", "of": ["pump", "motor", "valves"]},
        ],
    },
    compute=_diagram,
)


def _redundant(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    needed, units = values["needed"], values["units"]
    if needed > units:
        message = f"{needed:,} units cannot be needed of {units:,}."
        problems.add(("inputs", "needed"), message, f"Give a whole number from 1 to {units:,}.")
        return None
    terms = math.fsum(1 / working for working in range(needed, units + 1))
    one = 1 / values["failure_rate"]
    return Answer(
        (
            Value("mttf", "Mean time to failure of the system", terms * one, "s"),
            Value("unit_mttf", "Mean time to failure of one unit", one, "s"),
        )
    )


_UNITS = Number(1, 10_000, whole=True)

REDUNDANT_MTTF = Calculator(
    kind="redundant_mttf",
    title="Mean life of redundant units",
    summary=(
        "The mean time to failure of a system of alike units that works while at least k of its "
        "n units do. Each unit fails at a constant rate, all run from the start, and none is "
        "repaired."
    ),
    domain="reliability",
    fields=(
        Field("needed", "Units needed (k)", _UNITS),
        Field("units", "Units (n)", _UNITS),
        Field(
            "failure_rate",
            "Failure rate of one unit",
            QuantityOf(Dimension.RATE, 1 / _LONGEST, 1 / _SHORTEST),
        ),
    ),
    citation=Citation(
        formula="Rausand, System Reliability Theory, chapter 4: MTTF = (1/λ) Σ 1/i, i from k to n",
        example="Example 4.9, two units in parallel, λ = 0.001 per hour: 1500 hours",
        url="https://ntnu.edu/documents/624876/1277590549/chapt04-1.pdf",
    ),
    example={"needed": 1, "units": 2, "failure_rate": "0.001 1/h"},
    compute=_redundant,
)
