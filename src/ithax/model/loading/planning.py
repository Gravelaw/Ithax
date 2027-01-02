"""Reading a plan's planning words (spec 1 "Indexed optimization", "Planning words"; format
0.23; #1158): filters, lags, soft limits, limits that depend on a yes/no decision."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ithax.model.issues import quoted
from ithax.model.loading._common import Segments, _Index, _missing_hint, _show
from ithax.model.model import Filter, TableRef, When
from ithax.strict_json import is_whole

if TYPE_CHECKING:
    from ithax.model.loading.building import _Builder

__all__ = ["idle_outside", "read_filters", "read_lags", "read_penalty", "read_when", "read_where"]


def read_filters(
    builder: _Builder, raw: Mapping[str, Any], sets: Mapping[str, tuple[str, ...]]
) -> dict[str, Filter]:
    """Each set of pairs in ``sets``, its combinations in the order of its sets' members: E176
    or E178 for its ``over``, E177 for one with no member or a member that its set lacks."""
    filters: dict[str, Filter] = {}
    for name, value in raw.items():
        if not isinstance(value, dict) or "members" not in value:
            continue
        at = ("sets", name)
        over = builder.index_sets(
            value["over"], sets, f"The 'over' of the filter {quoted(name)}", (*at, "over")
        )
        if over is None:
            continue
        given: set[tuple[str, ...]] = set()
        for place, member in enumerate(value["members"]):
            problem = _member_problem(member, over, sets)
            if problem:
                builder.issue(
                    "E177",
                    (*at, "members", place),
                    f"Member {place + 1} of the filter {quoted(name)}, {_show(member)}, {problem}.",
                    f"Write one member of each of its sets, in order: {', '.join(over)}.",
                )
                break
            given.add(tuple(member))
        else:
            if not given:
                builder.issue(
                    "E177",
                    (*at, "members"),
                    f"The filter {quoted(name)} has no members, so nothing that names it is left.",
                    "Add at least one combination, or remove the filter and what names it.",
                )
                continue
            filters[name] = Filter(over, tuple(sorted(given, key=_in_order(over, sets))))
    return filters


def _in_order(
    over: Sequence[str], sets: Mapping[str, tuple[str, ...]]
) -> Callable[[tuple[str, ...]], list[int]]:
    """Where a combination of members of ``over`` stands among them all."""
    places = [{member: at for at, member in enumerate(sets[name])} for name in over]
    return lambda members: [place[name] for place, name in zip(places, members, strict=True)]


def _member_problem(
    member: Sequence[str], over: Sequence[str], sets: Mapping[str, tuple[str, ...]]
) -> str:
    if len(member) != len(over):
        return f"has {len(member)} names for {len(over)} sets"
    for name, each in zip(member, over, strict=True):
        if name not in sets[each]:
            return f"names {quoted(name)}, which is not in the set {quoted(each)}"
    return ""


def read_where(
    builder: _Builder,
    raw: Mapping[str, Any],
    has: Sequence[str] | None,
    where: str,
    at: Segments,
    index: _Index,
) -> tuple[bool, str | None]:
    """Whether the ``where`` of ``raw`` was read, and the filter it names: E176 for one that is
    none, E178 for one over a set that has no member here (``has`` are those that do; ``None``
    when that is not known)."""
    if "where" not in raw:
        return True, None
    name, place = raw["where"], (*at, "where")
    found = index.filters.get(name) if isinstance(name, str) else None
    if found is None:
        if name not in index.filter_names:
            builder.issue(
                "E176",
                place,
                f"The 'where' of {where} names {_show(name)}, which is not a filter in 'sets'.",
                _missing_hint("filter", str(name), index.filter_names, "sets"),
            )
        return False, None
    free = [each for each in found.over if has is not None and each not in has]
    if free:
        builder.issue(
            "E178",
            place,
            f"The 'where' of {where} names the filter {quoted(name)}, over the set "
            f"{quoted(free[0])}, which has no member there.",
            f"Use a filter over sets that it has: {', '.join(has or ()) or 'it has none'}.",
        )
        return False, None
    return True, str(name)


def read_lags(
    builder: _Builder, raw: Sequence[object], where: str, at: Segments
) -> tuple[list[str], tuple[int, ...] | None] | None:
    """The sets of an ``index`` and the lag at each of its places, ``None`` for none at all;
    ``None`` when a lag is no whole number (E123)."""
    sets: list[str] = []
    lags: list[int] = []
    for place, item in enumerate(raw):
        if isinstance(item, str):
            sets.append(item)
            lags.append(0)
            continue
        assert isinstance(item, dict)
        lag = item["lag"]
        if not is_whole(lag):
            builder.issue(
                "E123",
                (*at, "index", place, "lag"),
                f"{where} has the 'lag' {_show(lag)}, which is not a whole number.",
                "Write how many members before to read, such as 1, or a number below 0 for after.",
            )
            return None
        sets.append(str(item["set"]))
        lags.append(lag)
    return sets, tuple(lags) if any(lags) else None


def idle_outside(builder: _Builder, where: str, at: Segments) -> None:
    """E178 for an ``outside`` beside no lag, which nothing would read."""
    builder.issue(
        "E178",
        (*at, "outside"),
        f"{where} has an 'outside' and reads no earlier or later member, so it is never used.",
        'Give a place of its \'index\' a lag, such as {"set": "months", "lag": 1}, or remove '
        "the 'outside'.",
    )


def read_penalty(
    builder: _Builder,
    raw: Mapping[str, Any],
    owner: str,
    at: Segments,
    bound: tuple[str, ...] | None,
    index: _Index,
) -> tuple[bool, int | float | TableRef | None]:
    """Whether the ``soft`` of a constraint was read, and its penalty, which may be a table over
    sets of its ``for``. That it is above 0 is the meaning pass's (E123), for each scenario."""
    if "soft" not in raw:
        return True, None
    found = builder.over_for(
        raw["soft"]["penalty"], "'penalty'", owner, (*at, "soft", "penalty"), bound, index
    )
    return found is not None, found


def read_when(
    builder: _Builder,
    raw: Mapping[str, Any],
    owner: str,
    at: Segments,
    bound: tuple[str, ...] | None,
    index: _Index,
) -> tuple[bool, When | None]:
    """Whether the ``when`` of a constraint was read, and it: E123 for an ``is`` that is not 0
    or 1, E525 for a limit with an ``expression``, whose largest value is not known, and E176 or
    E178 for its ``index``. That the variable is a yes/no one is the meaning pass's (E175)."""
    if "when" not in raw:
        return True, None
    when, place = raw["when"], (*at, "when")
    name, value = when["variable"], when["is"]
    if not is_whole(value) or value not in (0, 1):
        builder.issue(
            "E123",
            (*place, "is"),
            f"The 'is' of the 'when' of {owner} is {_show(value)}, not 0 or 1.",
            "Write 1 for a limit that holds when the decision is yes, 0 for when it is no.",
        )
        return False, None
    if "expression" in raw:
        builder.issue(
            "E525",
            place,
            f"{owner[0].upper()}{owner[1:]} has an 'expression' and a 'when': the most that a "
            "formula can be is not worked out, and a limit that can be left out needs it.",
            "Write this limit with 'linear' or 'terms', or move the yes/no decision into the "
            "formula.",
        )
        return False, None
    over = index.variables.get(name)
    where = f"The 'index' of the 'when' of {owner}"
    read, sets = builder.variable_index(when.get("index"), name, where, place, index)
    if not read or (name in index.variables and over is None):
        return False, None
    sets = sets or over or ()
    free = [each for each in sets if bound is not None and each not in bound]
    if free:
        builder.issue(
            "E178",
            (*place, "variable"),
            f"The 'when' of {owner} names {quoted(name)}, over the set {quoted(free[0])}, which "
            "its 'for' does not name, so no member of it is chosen.",
            f"Add {quoted(free[0])} to the 'for' of {owner}, or name one member's decision, such "
            f"as {name}[...].",
        )
        return False, None
    return True, When(name, value, sets)
