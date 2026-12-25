"""The plan with the best expected value in a tree of choices and chances (spec 5 "Statistics,
quality and money"; `docs/research/m36-statistics.md`; #950).

Amounts and probabilities are read as they were typed and summed to 60 digits. Two plans whose
worth differs by no more than the rounding of numbers worked out before, such as 1/6 or 1 - 0.99,
are a tie, and what comes to 0 but for it is 0.

The tree is folded back from its ends: a node that chance decides is worth the mean of its
branches, and one the user decides the best of them. No walk recurses, so a long chain is as good
as a wide tree.
"""

from __future__ import annotations

import decimal
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from ithax.calculators.answers import Answer, Column, Table, Value, figure
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Choice, Field, Group, Name, Number, Place, Problems, Rows
from ithax.model.issues import quoted

__all__ = ["DECISION_TREE"]

_MOST = 1000
#: How far from 1 the probabilities of a node may add up.
_SLACK = Decimal("1e-6")
_DIGITS = 60
#: The share of what a value is added up from that rounding may have moved it by, and a size below
#: which there is no telling amounts apart.
_ROUNDED, _LEAST = Decimal("1e-15"), Decimal("1e-307")
#: The most choices worth the same that are named.
_MOST_NAMED = 5
_PLACE: Place = ("inputs", "branches")


@dataclass
class _Node:
    """A node, with the places of its branches in the list given."""

    name: str
    branches: list[int] = field(default_factory=list)
    chance: bool = False
    value: Decimal = Decimal(0)
    size: Decimal = Decimal(0)
    best: int | None = None
    #: The choices worth the same as the best, in the order given; the plan takes the first.
    tied: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class _Worth:
    """A sum of amounts, and the size of what it was added up from, signs left out: rounding is a
    share of that, and not of a value near 0."""

    value: Decimal
    size: Decimal

    def same(self, other: _Worth) -> bool:
        return _close(self.value - other.value, max(self.size, other.size))


def _close(gap: Decimal, size: Decimal) -> bool:
    return abs(gap) <= max(size * _ROUNDED, _LEAST)


def _shown(value: Decimal) -> float:
    """``value`` to 15 figures, as many as a number typed keeps."""
    return float(f"{value:.15g}")


@dataclass(frozen=True)
class _Branch:
    """A branch as it was given, its numbers as they were typed."""

    start: str
    name: str
    amount: Decimal
    probability: Decimal | None
    to: str | None


def _typed(row: Mapping[str, Any]) -> _Branch:
    odds = row["probability"]
    amount = Decimal(repr(row["amount"]))
    probability = None if odds is None else Decimal(repr(odds))
    if probability is not None and probability <= _ROUNDED:
        probability = Decimal(0)  # what is left of 1 when all of it is given out
    return _Branch(row["from"], row["name"], amount, probability, row["to"])


def _nodes(branches: Sequence[_Branch]) -> dict[str, _Node]:
    nodes: dict[str, _Node] = {}
    for at, branch in enumerate(branches):
        nodes.setdefault(branch.start, _Node(branch.start)).branches.append(at)
    for node in nodes.values():
        node.chance = branches[node.branches[0]].probability is not None
    return nodes


def _ordered(
    branches: Sequence[_Branch], nodes: Mapping[str, _Node], problems: Problems
) -> list[_Node]:
    """The nodes from the first on, each after the one it comes from; none, with an issue, when
    the branches are not one tree."""
    led: set[str] = set()
    for at, branch in enumerate(branches):
        to = branch.to
        if to is not None and to not in nodes:
            message = f"No branch starts from {quoted(to)}, where this one leads."
            hint = "Add its branches, or give no 'to' where the tree ends."
            problems.add((*_PLACE, at, "to"), message, hint)
        elif to in led:
            message = f"More than one branch leads to {quoted(to)}, and in a tree one does."
            hint = "Give each its own node, with its own branches."
            problems.add((*_PLACE, at, "to"), message, hint)
        if to is not None:
            led.add(to)
    if problems.issues:
        return []
    first = [name for name in nodes if name not in led]
    ordered = [nodes[name] for name in first[:1]]
    for node in ordered:  # grows as it goes; bound: each node is led to once
        leads = (branches[at].to for at in node.branches)
        ordered.extend(nodes[to] for to in leads if to is not None)
    if len(ordered) == len(nodes):
        return ordered
    if len(first) > 1:
        message = f"More than one tree starts here: from {quoted(first[0])} and {quoted(first[1])}."
        hint = f"Lead a branch to {quoted(first[1])}, or leave it out."
    else:
        message, hint = "Some branches lead round in a ring.", "Give each branch a node further on."
    problems.add(_PLACE, message, hint)
    return []


def _sound(branches: Sequence[_Branch], nodes: Mapping[str, _Node], problems: Problems) -> bool:
    """Whether each node is decided by the user or by chance, whose probabilities add up to 1."""
    for node in nodes.values():
        given = [branches[at].probability for at in node.branches]
        names = [branches[at].name for at in node.branches]
        place = (*_PLACE, node.branches[0])
        unlike = [at for at, p in enumerate(given) if (p is None) == node.chance]
        if unlike:
            at = node.branches[unlike[0]]
            message = f"Some branches of {quoted(node.name)} have a probability and some have none."
            hint = "Give all of them one where chance decides, and none where you do."
            problems.add((*_PLACE, at, "probability"), message, hint)
        elif node.chance and abs(_odds(branches, node) - 1) > _SLACK:
            whole = figure(float(_odds(branches, node)))
            message = f"The probabilities of {quoted(node.name)} add up to {whole}, not 1."
            problems.add((*place, "probability"), message, "Change them until they add up to 1.")
        again = next((at for at, name in enumerate(names) if name in names[:at]), None)
        if again is not None:
            message = f"{quoted(node.name)} has two branches named {quoted(names[again])}."
            problems.add(
                (*_PLACE, node.branches[again], "name"), message, "Give each its own name."
            )
    return not problems.issues


def _fold(
    branches: Sequence[_Branch],
    nodes: Mapping[str, _Node],
    ordered: Sequence[_Node],
    side: int,
) -> list[_Worth]:
    """What each branch is worth, its own amount and what follows; the nodes take theirs."""
    worth = [_Worth(branch.amount, abs(branch.amount)) for branch in branches]
    for node in reversed(ordered):
        for at in node.branches:
            to = branches[at].to
            if to is not None:
                after, own = nodes[to], worth[at]
                worth[at] = _Worth(own.value + after.value, own.size + after.size)
        if node.chance:
            whole = _odds(branches, node)
            shares = [((branches[at].probability or 0) / whole, worth[at]) for at in node.branches]
            node.value = sum((share * one.value for share, one in shares), Decimal(0))
            # A probability such as 1 - 0.9999 is off by a share of 1, however small it is.
            node.size = sum(
                (share * one.size + abs(one.value) / 2 for share, one in shares if share),
                Decimal(0),
            )
        else:
            most = worth[max(node.branches, key=lambda at: side * worth[at].value)]
            node.tied = [at for at in node.branches if worth[at].same(most)]
            node.best = node.tied[0]
            node.value, node.size = worth[node.best].value, worth[node.best].size
        if _close(node.value, node.size):
            node.value = Decimal(0)
    return worth


def _odds(branches: Sequence[_Branch], node: _Node) -> Decimal:
    """What the probabilities of ``node`` add up to: 1, or as near as they were typed."""
    return sum((branches[at].probability or Decimal(0) for at in node.branches), Decimal(0))


def _reached(
    branches: Sequence[_Branch], nodes: Mapping[str, _Node], ordered: Sequence[_Node]
) -> list[_Node]:
    """The nodes that the best plan may come to, from the first on."""
    found = {ordered[0].name}
    for node in ordered:  # each after the one it comes from
        if node.name in found:
            for at in node.branches if node.best is None else [node.best]:
                to = branches[at].to
                if to is not None and branches[at].probability != 0:
                    found.add(to)
    return [node for node in ordered if node.name in found]


def _outcomes(
    branches: Sequence[_Branch], nodes: Mapping[str, _Node], first: _Node
) -> list[tuple[Decimal, Decimal]]:
    """What the best plan may come to, least first, each with its probability."""
    found: list[tuple[_Worth, Decimal]] = []
    ahead = [(first, _Worth(Decimal(0), Decimal(0)), Decimal(1))]
    while ahead:  # bound: a tree's nodes, each taken once
        node, sofar, chance = ahead.pop()
        whole = _odds(branches, node) if node.chance else Decimal(1)
        for at in node.branches if node.best is None else [node.best]:
            branch = branches[at]
            total = _Worth(sofar.value + branch.amount, sofar.size + abs(branch.amount))
            likely = chance * (1 if branch.probability is None else branch.probability / whole)
            if branch.to is not None:
                ahead.append((nodes[branch.to], total, likely))
            elif float(likely) > 0:
                found.append((total, likely))
    found.sort(key=lambda one: one[0].value)
    return _merged(found)


def _merged(found: Sequence[tuple[_Worth, Decimal]]) -> list[tuple[Decimal, Decimal]]:
    """The totals ``found``, least first, with those that are the same but for rounding as one."""
    groups: list[list[tuple[_Worth, Decimal]]] = []
    for one in found:
        last = groups[-1][-1][0] if groups else None
        alike = last is not None and (
            last.same(one[0]) or _shown(last.value) == _shown(one[0].value)
        )
        if alike:
            groups[-1].append(one)
        else:
            groups.append([one])
    merged = []
    for group in groups:
        total = min((one for one, _ in group), key=lambda one: one.size)  # the least rounded
        zero = any(_close(one.value, one.size) for one, _ in group)
        likely = sum((chance for _, chance in group), Decimal(0))
        merged.append((Decimal(0) if zero else Decimal(repr(_shown(total.value))), likely))
    return merged


def _amount(value: Decimal) -> str:
    """An amount in a sentence, to the digits of a number typed: the cents of a large one too."""
    return f"{float(value):,.15g}"


def _of_outcomes(outcomes: Sequence[tuple[Decimal, Decimal]], side: int) -> list[str]:
    """What is told of what the best plan may come to."""
    told = []
    if len(outcomes) > 1:
        told.append(
            f"The expected value is a mean over many tries: one try comes to between "
            f"{_amount(outcomes[0][0])} and {_amount(outcomes[-1][0])}, and it does "
            "not say whether you can bear the worst."
        )
    if side < 0 or outcomes[0][0] >= 0:
        return told
    if outcomes[-1][0] < 0:
        return [*told, "The best plan is sure to lose money."]
    lost = f"{float(sum(chance for total, chance in outcomes if total < 0)):.3g}"
    much = "more than 0.999" if lost == "1" else lost
    return [*told, f"The best plan loses money with a probability of {much}."]


def _of_choices(
    branches: Sequence[_Branch], reached: Sequence[_Node], worth: Sequence[_Worth]
) -> list[str]:
    """What is told of the choices the best plan makes: those worth the same as another, and the
    closest of the rest."""
    told, ties = [], 0
    closest: tuple[Decimal, _Node, int] | None = None
    for node in reached:
        if node.best is None:
            continue
        same = [quoted(branches[at].name) for at in node.tied]
        ties += len(same) > 1
        if len(same) > 1 and ties == 1:
            more = len(same) - _MOST_NAMED
            named = ", ".join(same[:_MOST_NAMED]) + (f" and {more:,} more" if more > 0 else "")
            told.append(
                f"At {quoted(node.name)} these are worth the same: {named}. The plan takes the "
                "first of them, and another may come to other amounts: try it alone."
            )
        for at in (at for at in node.branches if at not in node.tied):
            gap = max(abs(worth[at].value - worth[tied].value) for tied in node.tied)
            if closest is None or gap < closest[0]:
                closest = (gap, node, at)
    if ties > 1:
        told.append(
            f"The plan also meets choices worth the same at {ties - 1:,} more of its nodes."
        )
    if closest is not None:
        gap, node, at = closest
        start = "Apart from those, the" if ties else "The"
        told.append(
            f"{start} closest decision is at {quoted(node.name)}, where "
            f"{quoted(branches[at].name)} is worse by {_amount(gap)}: check whether other "
            "probabilities or amounts would turn it round."
        )
    return told


def _decide(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    with decimal.localcontext(prec=_DIGITS):
        return _decided(values, problems)


def _decided(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    branches = [_typed(row) for row in values["branches"]]
    side = 1 if values["goal"] == "gain" else -1
    nodes = _nodes(branches)
    if not _sound(branches, nodes, problems):
        return None
    ordered = _ordered(branches, nodes, problems)
    if not ordered:
        return None
    worth = _fold(branches, nodes, ordered, side)
    first = ordered[0]
    outcomes = _outcomes(branches, nodes, first)
    named = {node.name: None if node.best is None else branches[node.best].name for node in ordered}
    return Answer(
        (
            Value("value", "Expected value of the best plan", _shown(first.value)),
            Value("best", "Best first choice", named[first.name], None),
        ),
        (
            Table(
                "nodes",
                "What each node is worth",
                (
                    Column("node", "Node", None),
                    Column("decided", "Decided by", None),
                    Column("value", "Expected value"),
                    Column("best", "Best choice", None),
                ),
                tuple(
                    (
                        node.name,
                        "chance" if node.chance else "you",
                        _shown(node.value),
                        named[node.name],
                    )
                    for node in ordered
                ),
            ),
            Table(
                "outcomes",
                "What the best plan may come to",
                (Column("total", "Total"), Column("probability", "Probability")),
                tuple((float(total), float(chance)) for total, chance in outcomes),
            ),
        ),
        (
            *_of_outcomes(outcomes, side),
            *_of_choices(branches, _reached(branches, nodes, ordered), worth),
            "The probabilities and amounts are yours, and the answer is as good as they are.",
        ),
    )


def _market(node: str, strong: float, weak: float) -> list[dict[str, Any]]:
    """The three products of the ABC company from ``node``, and the market each meets."""
    profits = {"A": (30, -8), "B": (20, 7), "C": (5, 15)}
    rows: list[dict[str, Any]] = [
        {"from": node, "name": f"Product {one}", "amount": 0, "to": f"{node}, {one}"}
        for one in profits
    ]
    for one, (good, bad) in profits.items():
        for name, amount, chance in (("Strong market", good, strong), ("Weak market", bad, weak)):
            rows.append(
                {"from": f"{node}, {one}", "name": name, "amount": amount, "probability": chance}
            )
    return rows


DECISION_TREE = Calculator(
    kind="decision_tree",
    title="Decision tree",
    summary=(
        "The plan with the best expected value, where some steps are yours to choose and chance "
        "decides others, and what that plan may come to."
    ),
    domain="money",
    fields=(
        Field(
            "branches",
            "Branches",
            Rows(
                Group(
                    (
                        Field("from", "From node", Name()),
                        Field("name", "Name", Name()),
                        Field(
                            "amount",
                            "Amount",
                            Number(-1e12, 1e12),
                            "Gained on the way, and below 0 when it is paid. Where the goal is the "
                            "least cost: paid, and below 0 when it is gained.",
                        ),
                        Field(
                            "probability",
                            "Probability",
                            Number(0, 1),
                            "None where you choose.",
                            required=False,
                        ),
                        Field(
                            "to",
                            "Leads to node",
                            Name(),
                            "None where the tree ends.",
                            required=False,
                        ),
                    )
                ),
                _MOST,
            ),
            "One row for each choice, and for each thing chance may do.",
        ),
        Field(
            "goal",
            "Goal",
            Choice({"gain": "The most gain", "cost": "The least cost"}),
            required=False,
            default="gain",
        ),
    ),
    citation=Citation(
        formula=(
            "Folding back a decision tree by expected value: M. A. Trick, Decision Trees, "
            "Carnegie Mellon University (1998)"
        ),
        example=(
            "The ABC company chooses one of three products, after a market study for 0.5 or "
            "without it: 12.96 with the study and 12.85 without"
        ),
        url="https://mat.tepper.cmu.edu/classes/QUANT/NOTES/chap9/node4.html",
    ),
    example={
        "branches": [
            {"from": "Start", "name": "Market study", "amount": -0.5, "to": "Study"},
            {"from": "Start", "name": "No study", "amount": 0, "to": "No news"},
            *(
                {"from": "Study", "name": name, "amount": 0, "probability": chance, "to": name}
                for name, chance in (("Encouraging", 0.435), ("Discouraging", 0.565))
            ),
            *_market("Encouraging", 0.62069, 0.37931),
            *_market("Discouraging", 0.318584, 0.681416),
            *_market("No news", 0.45, 0.55),
        ]
    },
    compute=_decide,
)
