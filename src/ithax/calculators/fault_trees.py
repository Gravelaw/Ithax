"""Fault trees: the exact probability of the top event and the minimal cut sets, by faultree
(spec 5 "Reliability and maintenance"; `docs/research/spec-5-reliability.md`; #238, #780).

faultree 0.4 builds a binary decision diagram, which also holds for an event under several gates.
This module gives it the tree and adds, from the cut sets, the rare-event approximation Σ Qⱼ and
the upper bound 1 - Π (1 - Qⱼ) (Lundteigen and Rausand, chapter 5). faultree is imported only
where it runs, in the child process of ``ithax.calculators.bounded``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from ithax.calculators.answers import Answer, Cell, Column, Table, Value
from ithax.calculators.bounded import CALCULATOR_LIMITS
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Group, Name, Number, Problems, Rows
from ithax.calculators.networks import arranged, groups_field

__all__ = ["FAULT_TREE"]

_MOST_EVENTS = 200
#: How many combinations of events faultree tries for cut sets, some seconds' work, and how many
#: it lists; past either the list is not whole, and the answer says so.
_MOST_TRIED = 100_000
_MOST_CUT_SETS = 1000

_GATES = {"and": "AND", "or": "OR", "k_of_n": "K_OF_N"}


def _tree(
    events: Sequence[Mapping[str, Any]], order: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """The tree as faultree reads it: each event and gate written out where it is first named,
    and a reference everywhere else. The names are numbered: faultree gives some a meaning."""
    names = {item["id"]: f"n{at}" for at, item in enumerate((*events, *order))}
    nodes: dict[str, dict[str, Any]] = {
        event["id"]: {"id": names[event["id"]], "prob": event["probability"]} for event in events
    }
    written: set[str] = set()
    for gate in order:  # each after the gates it is made of
        children = []
        for name in gate["of"]:
            children.append({"ref": names[name]} if name in written else nodes[name])
            written.add(name)
        node = {"id": names[gate["id"]], "gate": _GATES[gate["kind"]], "children": children}
        if gate["needed"] is not None:
            node["k"] = gate["needed"]
        nodes[gate["id"]] = node
    return nodes[order[-1]["id"]]


def _fault_tree(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    import faultree

    events, gates = values["events"], values["groups"]
    order = arranged(events, gates, "events", problems)
    if order is None:
        return None
    tree = _tree(events, order)
    compiled = faultree.compile_tree(tree, include_expressions=False)
    exact = float(faultree.quantify_compiled(compiled)[tree["id"]])
    found = faultree.minimal_cut_sets(
        tree,
        max_order=len(events),
        max_candidates=_MOST_TRIED,
        max_sets=_MOST_CUT_SETS,
        max_basic_events=len(events),
    )
    sets = [[events[int(name[1:])] for name in cut] for cut in found["cut_sets"]]
    rows = sorted(
        ((math.prod(event["probability"] for event in cut), cut) for cut in sets),
        key=lambda row: (-row[0], len(row[1])),
    )
    whole = bool(found["complete"])
    chances = [chance for chance, _ in rows]
    rare = math.fsum(chances) if whole else None
    listed: tuple[tuple[Cell, ...], ...] = tuple(
        (", ".join(event["id"] for event in cut), len(cut), chance) for chance, cut in rows
    )
    columns = (
        Column("events", "Events that together cause it", None),
        Column("order", "Events"),
        Column("probability", "Probability"),
    )
    return Answer(
        (
            Value("probability", "Probability of the top event", exact),
            Value("rare_event", "Rare-event approximation", rare),
            Value("upper_bound", "Upper bound from the cut sets", _bound(chances, whole)),
            Value("cut_sets", "Minimal cut sets listed", _listed(found), None),
        ),
        (Table("cut_sets", "Minimal cut sets", columns, listed),) if listed else (),
    )


def _listed(found: Mapping[str, Any]) -> str:
    """Which cut sets are in the list. faultree tries the combinations by size and stops part-way
    through one, so of that size any may be missing, also the most probable."""
    if found["complete"]:
        return "all"
    left, whole = found["candidates_checked"], -1
    while (left := left - math.comb(len(found["basic_events"]), whole + 1)) >= 0:
        whole += 1
    if not found["cut_sets"]:
        return f"none: each has more than {whole:,} events, too many to try"
    return f"not all: those of up to {whole:,} events, and only some of the larger ones"


def _bound(chances: Sequence[float], whole: bool) -> float | None:
    """1 - Π (1 - Qⱼ), with the digits of a small one kept; of all the cut sets or not at all."""
    if not whole:
        return None
    if 1 in chances:
        return 1.0
    return 0.0 - math.expm1(math.fsum(math.log1p(-chance) for chance in chances))


FAULT_TREE = Calculator(
    kind="fault_tree",
    title="Fault tree",
    summary=(
        "The exact probability of an undesired event from the probabilities of the basic events "
        "behind it, through AND, OR and k-out-of-n gates, and the smallest sets of events that "
        "cause it. The basic events are independent, and one may stand under several gates."
    ),
    domain="reliability",
    fields=(
        Field(
            "events",
            "Basic events",
            Rows(
                Group(
                    (
                        Field("id", "Name", Name()),
                        Field("probability", "Probability", Number(0, 1)),
                    )
                ),
                _MOST_EVENTS,
            ),
        ),
        groups_field(
            "Gates",
            {
                "and": "AND: all happen",
                "or": "OR: one or more happens",
                "k_of_n": "k out of n happen",
            },
            "Each combines events and other gates; the one that no other holds is the top event.",
        ),
    ),
    citation=Citation(
        formula=(
            "Lundteigen and Rausand, Reliability of Safety-Critical Systems, chapter 5, Fault "
            "Tree Analysis; the exact value by a binary decision diagram (faultree 0.4)"
        ),
        example=(
            "The chapter's safety function and its five published minimal cut sets, with "
            "probabilities chosen here: 0.027005725 by the closed form"
        ),
        url=(
            "https://ntnu.edu/documents/624876/1277046207/SIS%20book%20-%20chapter%2005%20-%20"
            "Introduction%20to%20fault%20trees"
        ),
    ),
    example={
        "events": [
            *({"id": f"pressure transmitter {at}", "probability": 0.05} for at in (1, 2, 3)),
            {"id": "logic solver", "probability": 0.01},
            {"id": "shutdown valve 1", "probability": 0.1},
            {"id": "shutdown valve 2", "probability": 0.1},
        ],
        "groups": [
            {
                "id": "transmitters",
                "kind": "k_of_n",
                "of": [f"pressure transmitter {at}" for at in (1, 2, 3)],
                "needed": 2,
            },
            {"id": "valves", "kind": "and", "of": ["shutdown valve 1", "shutdown valve 2"]},
            {
                "id": "safety function fails",
                "kind": "or",
                "of": ["transmitters", "logic solver", "valves"],
            },
        ],
    },
    compute=_fault_tree,
    limits=CALCULATOR_LIMITS,
)
