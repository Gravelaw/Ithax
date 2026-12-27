"""Loading a ``chain`` file (spec 5 "Combining engines"; #443).

A chain holds its member models and the links between them, so it runs from one file.
Each member's ``model`` is an ordinary model file, loaded as one; its issues are reported
at their place under ``/models/<i>/model``. Then the chain itself is checked:

- E111, E110: a member id that is not an identifier, or that repeats;
- E422: a member that is itself a chain; an ``experiment`` its model lacks; a link naming
  a member, a metric or a parameter its chain lacks; a parameter fed by two links;
- E421: the links form a cycle (a link from a member to itself included), named;
- E152: a link whose metric does not fit its parameter: a plain number feeds a ``number``
  parameter, a time a time ``quantity``, a rate a rate ``quantity``; a plain-number metric
  feeds a ``quantity`` through the link's ``unit``. A metric's mean is no whole number, so
  an ``integer`` parameter takes none.

A chain's members run in a topological order, each after every member it takes a value
from, ties in file order (``Chain.order``).
"""

from __future__ import annotations

import heapq
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from ithax.model.catalogue import MeasureKind
from ithax.model.issues import Issue, pointer
from ithax.model.loading._common import LoadResult
from ithax.model.model import Chain, ChainLink, ChainMember, Meta, Model, RunSettings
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
            members.append(ChainMember(member_id, loaded.model, raw["experiment"]))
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
        if member is not None and member.experiment not in [e.id for e in member.model.experiments]:
            known = [e.id for e in member.model.experiments]
            issues.append(
                _issue(
                    "E422",
                    ("models", index, "experiment"),
                    f"The 'experiment' of member {_quote(member.id)} is "
                    f"{_quote(member.experiment)}, which its model does not have"
                    + (f"; it has {_words(known)}." if known else "; it has no experiments."),
                    "Name one of its experiments.",
                )
            )
    return issues


def _links(
    raw: Sequence[Mapping[str, Any]], members: Mapping[str, ChainMember], failed: set[str]
) -> tuple[list[ChainLink], list[Issue]]:
    links: list[ChainLink] = []
    issues: list[Issue] = []
    fed: set[tuple[str, str]] = set()
    for index, item in enumerate(raw):
        at = ("links", index)
        source, target = item["from"]["model"], item["to"]["model"]
        metric, parameter = item["from"]["metric"], item["to"]["parameter"]
        if source in failed or target in failed:
            continue
        found = _link_issues(
            index + 1, members, source, metric, target, parameter, item.get("unit", _ABSENT)
        )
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
            ChainLink(source, metric, target, parameter, unit if isinstance(unit, str) else None)
        )
    return links, issues


def _link_issues(
    number: int,
    members: Mapping[str, ChainMember],
    source: str,
    metric: str,
    target: str,
    parameter: str,
    unit: object,
) -> list[Issue]:
    at = ("links", number - 1)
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
    upstream, downstream = members[source].model, members[target].model
    problem = metric_problem(upstream, metric)
    if problem is not None:
        return [
            _issue(
                "E422",
                (*at, "from", "metric"),
                f"The 'metric' of link {number} is {_quote(metric)} of {_quote(source)}, "
                f"{problem}.",
                "Name a metric of that member, with its statistic.",
            )
        ]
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
    kind = metric_kind(upstream, metric) or MeasureKind.NUMBER  # not known: as a plain number
    return _fit_issues(number, kind, found.type, found.unit, unit, parameter)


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
    upstream = next((e for e in source.model.experiments if e.id == source.experiment), None)
    downstream = next((e for e in target.model.experiments if e.id == target.experiment), None)
    if upstream is None or downstream is None:
        return None  # E422 at the member's 'experiment' already
    if upstream.search is not None:
        return _issue(
            "E422",
            (*at, "from", "model"),
            f"The 'model' of link {number}'s 'from', {_quote(source.id)}, runs experiment "
            f"{_quote(source.experiment)}, which has a 'search': it gives a value for each "
            "candidate, and a link passes one value.",
            "Give that member an experiment with one scenario and no 'search'.",
        )
    if downstream.search is not None and parameter in downstream.search.variables:
        return _issue(
            "E422",
            (*at, "to", "parameter"),
            f"The 'parameter' of link {number}, {_quote(parameter)} of {_quote(target.id)}, is "
            f"varied by the 'search' of its experiment {_quote(target.experiment)}, which "
            "would replace the linked value.",
            f"Leave {_quote(parameter)} out of the search's 'variables'.",
        )
    if len(upstream.scenarios) > 1:
        return _issue(
            "E422",
            (*at, "from", "model"),
            f"The 'model' of link {number}'s 'from', {_quote(source.id)}, runs experiment "
            f"{_quote(source.experiment)}, which has {len(upstream.scenarios):,} scenarios; a "
            "link passes one value.",
            "Give that member an experiment with one scenario.",
        )
    setting = next((item.id for item in downstream.scenarios if parameter in item.set), None)
    if setting is None:
        return None
    return _issue(
        "E422",
        (*at, "to", "parameter"),
        f"The 'parameter' of link {number}, {_quote(parameter)} of {_quote(target.id)}, is "
        f"also set by its scenario {_quote(setting)}, which would replace the linked value.",
        f"Remove {_quote(parameter)} from that scenario's 'set'.",
    )


def _fit_issues(
    number: int,
    kind: MeasureKind,
    parameter_type: str,
    parameter_unit: str | None,
    unit: object,
    parameter: str,
) -> list[Issue]:
    """E152 unless the metric fits the parameter (spec 5: "whose unit must fit")."""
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
    if parameter_type == "number" and kind is MeasureKind.NUMBER and unit is _ABSENT:
        return []
    if parameter_type == "quantity":
        given = _KIND_DIMENSION.get(kind) if unit is _ABSENT else PHASE_1_UNITS[str(unit)]
        if given is takes:
            return []
    return [
        _issue(
            "E152",
            (*at, "to", "parameter"),
            f"The 'parameter' of link {number} is fed a metric measured as a {kind.value}: "
            f"{_quote(parameter)}, whose 'type' is {_quote(parameter_type)}"
            + (f" in {_quote(parameter_unit)}" if parameter_unit else "")
            + ", which does not fit.",
            "Feed a 'number' parameter from a plain number, a time 'quantity' from a time, a "
            "rate 'quantity' from a rate, or give the link a 'unit' to read a plain number "
            "as a quantity.",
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
