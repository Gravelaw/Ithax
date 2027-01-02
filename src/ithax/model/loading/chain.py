"""Loading a ``chain`` file (spec 5 "Combining engines"; #443).

A chain holds its member models and the links between them, so it runs from one file.
Each member's ``model`` is an ordinary model file, loaded as one; its issues are reported
at their place under ``/models/<i>/model``. Then the chain itself is checked:

- E111, E110: a member id that is not an identifier, or that repeats;
- E422: a member that is itself a chain; an ``experiment`` its model lacks, none for a
  model that has them, or one for a model that is solved once (#1159); a link naming a
  member, a metric, a decision or a parameter its chain lacks; a parameter fed by two links;
- E421: the links form a cycle (a link from a member to itself included), named;
- E152: a link whose metric does not fit its parameter: a plain number feeds a ``number``
  parameter, a time a time ``quantity``, a rate a rate ``quantity``; a plain-number metric
  feeds a ``quantity`` through the link's ``unit``. A metric's mean is no whole number, so
  an ``integer`` parameter takes none: only a plan's whole-number decision feeds one.

A member that is solved once gives its answer: ``"metric": "objective"``, or for a plan one
decision, ``"variable": "<name>"``, both plain numbers.

A chain's members run in a topological order, each after every member it takes a value
from, ties in file order (``Chain.order``).
"""

from __future__ import annotations

import heapq
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.model.catalogue import MeasureKind
from ithax.model.domain import solved_once
from ithax.model.issues import Issue, pointer
from ithax.model.loading._common import LoadResult
from ithax.model.model import Chain, ChainLink, ChainMember, Experiment, Meta, Model, RunSettings
from ithax.model.planning import MADE
from ithax.model.sd_expressions import find_loop
from ithax.model.units import PHASE_1_UNITS, Dimension
from ithax.model.validation._common import IDENTIFIER_PATTERN, _issue, _quote, _words
from ithax.model.validation.experiments import metric_kind, metric_problem

__all__ = ["in_member", "load_chain"]

#: A link's ``unit`` when the key is left out; ``"unit": null`` is a value, E152 like any
#: other that is not a unit (review of PR #495).
_ABSENT = object()
#: What a metric of each kind is as a quantity, when its link gives no unit.
_KIND_DIMENSION = {MeasureKind.TIME: Dimension.TIME, MeasureKind.RATE: Dimension.RATE}
#: The metric of a model that is solved once: what its answer costs or earns (#1159).
OBJECTIVE = "objective"


class _Decisions:
    """The decisions of the chain's plans by name, listed once for each plan: a plan may have
    very many, and a chain very many links (review of #1159)."""

    def __init__(self) -> None:
        self._listed: dict[str, dict[str, bool]] = {}
        self._first: dict[str, dict[str, str]] = {}

    def of(self, member: ChainMember) -> tuple[Mapping[str, bool], Mapping[str, str]]:
        """Whether each decision is a whole number, by name, without those the program made;
        and by the name of one that has a value for each member of its sets, the first."""
        if member.id not in self._listed:
            program = member.model.program
            own = [
                item
                for item in (() if program is None else program.variables)
                if not item.id.startswith(MADE)
            ]
            self._listed[member.id] = {item.id: item.type != "continuous" for item in own}
            first = self._first[member.id] = {}
            for item in own:
                name, bracket, _ = item.id.partition("[")
                if bracket:
                    first.setdefault(name, item.id)
        return self._listed[member.id], self._first[member.id]


@dataclass(frozen=True)
class _Given:
    """What a link passes: what it is measured in, and whether it is a whole number."""

    kind: MeasureKind
    whole: bool = False


def load_chain(
    document: Mapping[str, Any], load_member: Callable[[object], LoadResult], run: RunSettings
) -> LoadResult:
    """The chain ``document`` (it passed the schema pass), loading each member with
    ``load_member``."""
    issues: list[Issue] = _empty_issues(document["models"])
    members: list[ChainMember] = []
    for index, raw in enumerate(document["models"]):
        at = ("models", index)
        member_id: str = raw["id"]
        if raw["model"].get("domain") == "chain":
            issues.append(
                _issue(
                    "E422",
                    (*at, "model", "domain"),
                    f"The 'domain' of member {_quote(member_id)} is 'chain': a chain's member "
                    "cannot be a chain itself.",
                    "Put its models in this chain instead.",
                )
            )
            continue
        loaded = load_member(raw["model"])
        issues += [in_member(issue, index) for issue in loaded.issues]
        if loaded.model is not None:
            members.append(ChainMember(member_id, loaded.model, raw.get("experiment")))
    issues += _member_issues(document["models"], members)
    # A link to a member that did not load is left unchecked: its issues are reported.
    failed = {raw["id"] for raw in document["models"]} - {item.id for item in members}
    links, link_issues = _links(document["links"], {item.id: item for item in members}, failed)
    issues += link_issues
    if any(issue.severity == "error" for issue in issues):
        return LoadResult(None, tuple(issues))
    order = _order([item.id for item in members], links)
    if isinstance(order, Issue):
        return LoadResult(None, (*issues, order))
    meta = document["meta"]
    model = Model(
        format_version=document["format_version"],
        meta=Meta(meta["name"], meta.get("description"), meta.get("author"), meta.get("template")),
        domain="chain",
        parameters={},
        components=(),
        connections=(),
        experiments=(),
        objectives=(),
        constraints=(),
        program=None,
        run=run,
        chain=Chain(tuple(members), tuple(links), order),
    )
    return LoadResult(model, tuple(issues))


def _empty_issues(models: Sequence[object]) -> list[Issue]:
    """W204 as for a process model with no blocks: a new chain project starts with no
    models, and a run of it has nothing to run (review of #529)."""
    if models:
        return []
    return [
        _issue(
            "W204",
            ("models",),
            "The chain has no models: 'models' is empty, so a run has nothing to run.",
            "Add the chain's member models and the links between them.",
        )
    ]


def in_member(issue: Issue, index: int) -> Issue:
    """The issue of the member at ``index`` of ``models``, at its place in the chain file:
    under ``/models/<index>/model``, where loading reports it and a chain run's error too."""
    return issue.moved(pointer("models", index, "model") + issue.path)


def _member_issues(raw: Sequence[Mapping[str, Any]], members: Sequence[ChainMember]) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        member_id = item["id"]
        at = ("models", index, "id")
        if IDENTIFIER_PATTERN.fullmatch(member_id) is None:
            issues.append(
                _issue(
                    "E111",
                    at,
                    f"The 'id' of member {index + 1} of the chain, {_quote(member_id)}, is not "
                    "an identifier.",
                    "Use a lower-case letter, then lower-case letters, digits or '_'.",
                )
            )
        elif member_id in seen:
            issues.append(
                _issue(
                    "E110",
                    at,
                    f"The 'id' {_quote(member_id)} is used by two members of the chain.",
                    "Give each member its own id.",
                )
            )
        seen.add(member_id)
    by_id = {member.id: member for member in members}
    for index, item in enumerate(raw):
        member = by_id.get(item["id"])
        if member is not None:
            issues += _experiment_issues(index, member)
    return issues


def _experiment_issues(index: int, member: ChainMember) -> list[Issue]:
    """E422 unless the member names one of its model's experiments, or none where its model is
    solved once."""
    at = ("models", index)
    known = [e.id for e in member.model.experiments]
    if solved_once(member.model):
        if member.experiment is None:
            return []
        return [
            _issue(
                "E422",
                (*at, "experiment"),
                f"The 'experiment' of member {_quote(member.id)} is {_quote(member.experiment)}, "
                "but its model is solved once and has no experiments.",
                "Leave 'experiment' out of this member.",
            )
        ]
    if member.experiment in known:
        return []
    have = f"it has {_words(known)}." if known else "it has no experiments."
    if member.experiment is None:
        return [
            _issue(
                "E422",
                at,
                f"Member {_quote(member.id)} names no 'experiment', and its model runs one: {have}",
                "Add 'experiment' with the id of one of its experiments.",
            )
        ]
    return [
        _issue(
            "E422",
            (*at, "experiment"),
            f"The 'experiment' of member {_quote(member.id)} is {_quote(member.experiment)}, "
            f"which its model does not have; {have}",
            "Name one of its experiments.",
        )
    ]


def _links(
    raw: Sequence[Mapping[str, Any]], members: Mapping[str, ChainMember], failed: set[str]
) -> tuple[list[ChainLink], list[Issue]]:
    links: list[ChainLink] = []
    issues: list[Issue] = []
    fed: set[tuple[str, str]] = set()
    decisions = _Decisions()
    for index, item in enumerate(raw):
        at = ("links", index)
        source, target = item["from"]["model"], item["to"]["model"]
        parameter = item["to"]["parameter"]
        if source in failed or target in failed:
            continue
        found = _link_issues(index + 1, members, decisions, item)
        if not found and (target, parameter) in fed:
            found = [
                _issue(
                    "E422",
                    (*at, "to", "parameter"),
                    f"The 'parameter' of link {index + 1}, {_quote(parameter)} of "
                    f"{_quote(target)}, is already fed by an earlier link.",
                    "Feed each parameter from one link.",
                )
            ]
        fed.add((target, parameter))
        issues += found
        unit = item.get("unit")
        links.append(
            ChainLink(
                source,
                item["from"].get("metric"),
                target,
                parameter,
                unit if isinstance(unit, str) else None,
                item["from"].get("variable"),
            )
        )
    return links, issues


def _link_issues(
    number: int,
    members: Mapping[str, ChainMember],
    decisions: _Decisions,
    item: Mapping[str, Any],
) -> list[Issue]:
    at = ("links", number - 1)
    source, target = item["from"]["model"], item["to"]["model"]
    parameter = item["to"]["parameter"]
    issues: list[Issue] = []
    for key, name in (("from", source), ("to", target)):
        if name not in members:
            issues.append(
                _issue(
                    "E422",
                    (*at, key, "model"),
                    f"The 'model' in the '{key}' of link {number} is {_quote(name)}, which is "
                    "not a member of the chain.",
                    _member_hint(members),
                )
            )
    if issues:
        return issues
    given = _given(number, members[source], decisions, item["from"])
    if isinstance(given, Issue):
        return [given]
    downstream = members[target].model
    found = downstream.parameters.get(parameter)
    if found is None:
        return [
            _issue(
                "E422",
                (*at, "to", "parameter"),
                f"The 'parameter' of link {number} is {_quote(parameter)} of {_quote(target)}, "
                "which its model does not have.",
                "Name one of its parameters.",
            )
        ]
    scenario_issue = _scenario_issue(number, members[source], members[target], parameter)
    if scenario_issue is not None:
        return [scenario_issue]
    unit = item.get("unit", _ABSENT)
    return _fit_issues(number, given, found.type, found.unit, unit, parameter)


def _given(
    number: int, member: ChainMember, decisions: _Decisions, start: Mapping[str, Any]
) -> _Given | Issue:
    """What link ``number`` takes from ``member``, or the E422 of a ``from`` that names
    nothing it gives."""
    at = ("links", number - 1, "from")
    if ("metric" in start) == ("variable" in start):
        return _issue(
            "E422",
            at,
            f"The 'from' of link {number} names "
            + (
                "both a 'metric' and a 'variable'"
                if "metric" in start
                else "neither a 'metric' nor a 'variable'"
            )
            + "; a link passes one value.",
            "Give it a 'metric' of that member, or, where that is a plan and the file is of "
            "format 0.23 or later, a 'variable'.",
        )
    if "variable" in start:
        return _decision(number, member, decisions, start["variable"])
    metric = start["metric"]
    once = solved_once(member.model)
    if once:
        known = metric == OBJECTIVE
        problem = None if known else "which is not what a model that is solved once gives"
        hint = "Name 'objective', or, where that member is a plan, a decision as 'variable'."
    else:
        problem = metric_problem(member.model, metric)
        hint = "Name a metric of that member, with its statistic."
    if problem is not None:
        return _issue(
            "E422",
            (*at, "metric"),
            f"The 'metric' of link {number} is {_quote(metric)} of {_quote(member.id)}, {problem}.",
            hint,
        )
    if once:
        return _Given(MeasureKind.NUMBER)
    # A kind that is not known is taken as a plain number.
    return _Given(metric_kind(member.model, metric) or MeasureKind.NUMBER)


def _decision(number: int, member: ChainMember, decisions: _Decisions, name: str) -> _Given | Issue:
    """The plan's decision ``name`` as a link gives it. Where the decision has one value for
    each member of its sets, a link names one of them as the results do: ``make[bread,mon]``."""
    listed, first = decisions.of(member)
    if name in listed:
        return _Given(MeasureKind.NUMBER, whole=listed[name])
    each = first.get(name)
    if member.model.program is None:
        why = "whose model is not a plan, so it has no decisions"
        hint = "Name a 'metric' of that member."
    elif each is not None:
        why = "which has a value for each member of its sets; a link passes one value"
        hint = f"Name one of them, such as {_quote(each)}."
    else:
        why = "which that plan does not have"
        hint = "Name one of its decisions."
    return _issue(
        "E422",
        ("links", number - 1, "from", "variable"),
        f"The 'variable' of link {number} is {_quote(name)} of {_quote(member.id)}, {why}.",
        hint,
    )


def _member_hint(members: Mapping[str, ChainMember]) -> str:
    """The hint for a link naming a member the chain lacks; ``members`` holds only those
    that loaded, and may be empty (review of PR #495: ``_words`` of none raised)."""
    if not members:
        return "Correct the chain's members first: none of them loaded."
    return f"Name one of the chain's members: {_words(list(members))}."


def _scenario_issue(
    number: int, source: ChainMember, target: ChainMember, parameter: str
) -> Issue | None:
    """E422 when a link's value is not one value: the upstream experiment has several
    scenarios, or a downstream scenario sets the parameter the link feeds."""
    at = ("links", number - 1)
    upstream = _experiment(source)
    downstream = _experiment(target)
    wrong = (source, upstream), (target, downstream)
    if any(ran is None and not solved_once(member.model) for member, ran in wrong):
        return None  # E422 at the member's 'experiment' already
    if upstream is not None and upstream.search is not None:
        return _issue(
            "E422",
            (*at, "from", "model"),
            f"The 'model' of link {number}'s 'from', {_quote(source.id)}, runs experiment "
            f"{_quote(upstream.id)}, which has a 'search': it gives a value for each "
            "candidate, and a link passes one value.",
            "Give that member an experiment with one scenario and no 'search'.",
        )
    search = None if downstream is None else downstream.search
    if downstream is not None and search is not None and parameter in search.variables:
        return _issue(
            "E422",
            (*at, "to", "parameter"),
            f"The 'parameter' of link {number}, {_quote(parameter)} of {_quote(target.id)}, is "
            f"varied by the 'search' of its experiment {_quote(downstream.id)}, which "
            "would replace the linked value.",
            f"Leave {_quote(parameter)} out of the search's 'variables'.",
        )
    if upstream is not None and len(upstream.scenarios) > 1:
        return _issue(
            "E422",
            (*at, "from", "model"),
            f"The 'model' of link {number}'s 'from', {_quote(source.id)}, runs experiment "
            f"{_quote(upstream.id)}, which has {len(upstream.scenarios):,} scenarios; a "
            "link passes one value.",
            "Give that member an experiment with one scenario.",
        )
    # A plan's own scenarios are solved after the plan as written (#835).
    scenarios = target.model.scenarios if downstream is None else downstream.scenarios
    setting = next((item.id for item in scenarios if parameter in item.set), None)
    if setting is None:
        return None
    return _issue(
        "E422",
        (*at, "to", "parameter"),
        f"The 'parameter' of link {number}, {_quote(parameter)} of {_quote(target.id)}, is "
        f"also set by its scenario {_quote(setting)}, which would replace the linked value.",
        f"Remove {_quote(parameter)} from that scenario's 'set'.",
    )


def _experiment(member: ChainMember) -> Experiment | None:
    return next((e for e in member.model.experiments if e.id == member.experiment), None)


def _fit_issues(
    number: int,
    given: _Given,
    parameter_type: str,
    parameter_unit: str | None,
    unit: object,
    parameter: str,
) -> list[Issue]:
    """E152 unless the value fits the parameter (spec 5: "whose unit must fit")."""
    kind = given.kind
    at = ("links", number - 1)
    takes = Dimension.TIME if parameter_unit is None else PHASE_1_UNITS[parameter_unit]
    if unit is not _ABSENT and (
        kind is not MeasureKind.NUMBER or not isinstance(unit, str) or unit not in PHASE_1_UNITS
    ):
        reason = (
            f"{_quote(unit) if isinstance(unit, str) else 'it'} is not one of "
            f"{_words(list(PHASE_1_UNITS))}"
            if kind is MeasureKind.NUMBER
            else "a unit reads only a plain-number metric, and this one has its own"
        )
        return [
            _issue(
                "E152",
                (*at, "unit"),
                f"The 'unit' of link {number} cannot be used: {reason}.",
                "Remove 'unit' or correct it.",
            )
        ]
    takes_number = parameter_type == "number" or (parameter_type == "integer" and given.whole)
    if takes_number and kind is MeasureKind.NUMBER and unit is _ABSENT:
        return []
    if parameter_type == "quantity":
        gives = _KIND_DIMENSION.get(kind) if unit is _ABSENT else PHASE_1_UNITS[str(unit)]
        if gives is takes:
            return []
    return [
        _issue(
            "E152",
            (*at, "to", "parameter"),
            f"The 'parameter' of link {number} is fed a value measured as a {kind.value}: "
            f"{_quote(parameter)}, whose 'type' is {_quote(parameter_type)}"
            + (f" in {_quote(parameter_unit)}" if parameter_unit else "")
            + ", which does not fit.",
            "Feed a 'number' parameter from a plain number, a time 'quantity' from a time, a "
            "rate 'quantity' from a rate, an 'integer' from a plan's whole-number decision, or "
            "give the link a 'unit' to read a plain number as a quantity.",
        )
    ]


def _order(members: Sequence[str], links: Sequence[ChainLink]) -> tuple[str, ...] | Issue:
    """The members in a topological order, ties in file order, or E421 for a cycle: Kahn's
    algorithm over the members by position, linear in members and links (review of PR
    #495: the earlier scan was cubic, 69 s for 3,000 members)."""
    position = {member: index for index, member in enumerate(members)}
    needs: dict[str, list[str]] = {member: [] for member in members}
    feeds: dict[str, list[str]] = {member: [] for member in members}
    for link in links:
        needs[link.target].append(link.source)
        feeds[link.source].append(link.target)
    waiting = {member: len(needs[member]) for member in members}
    ready = [position[member] for member in members if waiting[member] == 0]
    heapq.heapify(ready)
    placed: list[str] = []
    while ready:  # bound: each member enters ``ready`` once, when its last need is placed
        member = members[heapq.heappop(ready)]
        placed.append(member)
        for after in feeds[member]:
            waiting[after] -= 1
            if waiting[after] == 0:
                heapq.heappush(ready, position[after])
    if len(placed) == len(members):
        return tuple(placed)
    loop = find_loop(needs)
    path = " → ".join(_quote(item) for item in reversed(loop or ()))
    return _issue(
        "E421",
        ("links",),
        f"The chain's 'links' form a cycle: {path}. Ithax runs each member once, so a "
        "member cannot take a value from itself, directly or not.",
        "Remove a link on the cycle.",
    )
