"""The pool units that items keep from one step to a later one (spec 2 "Pool"; #924): E121 and
E123 for settings that do not fit together, W215 for units that no step gives back, W216 for a
server that needs more than a pool has, and W213 where items that keep units can wait for each
other for ever.

The ways an item can take are followed from the sources with what it keeps, so that what a
step still has to ask for is known."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from ithax.model.catalogue import PASSED_THROUGH
from ithax.model.issues import Issue
from ithax.model.model import Component, Model
from ithax.model.pools import pool_units
from ithax.model.validation._common import _Case, _exact, _figures, _issue, _quote, _scalar
from ithax.model.validation.warnings import (
    _Graph,
    _graph,
    _keeps_waiting,
    _most_units,
    _run_cases,
    _successors,
)

__all__ = ["kept_unit_issues", "pool_issues"]

#: The most places with different units kept that are looked at; with more, nothing is said.
_MOST_STATES = 5_000
#: A batch keeps what its items kept, and how many of them it has is not followed.
_ANY = Fraction(10**9)
#: The blocks that hold no item: one waits for room behind them.
_HOLD_NONE = PASSED_THROUGH | {"branch"}

#: The units of a pool that an item keeps, and the servers that let it.
_Units = tuple[Fraction, tuple[str, ...]]
#: By pool, in the order of the pools' names.
_Kept = tuple[tuple[str, _Units], ...]
#: A pool, server or queue; or a pool with the server that let an item keep its units.
_Held = str | tuple[str, str]


def _names(component: Component, setting: str) -> dict[str, int]:
    """The pools that ``setting`` lists, each with the place it is first at."""
    given = component.settings.get(setting)
    found: dict[str, int] = {}
    for number, name in enumerate(given if isinstance(given, tuple) else ()):
        found.setdefault(str(name), number)
    return found


def pool_issues(model: Model) -> list[Issue]:
    """- E123: a pool that both ``pool`` and ``pools`` of a server name.
    - E121: a pool in ``keep`` that the server takes no unit of."""
    if model.domain != "process":
        return []
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        at, owner = ("components", index, "params"), _quote(component.id)
        pool, several = component.settings.get("pool"), component.settings.get("pools")
        if isinstance(several, Mapping) and isinstance(pool, str) and pool in several:
            issues.append(
                _issue(
                    "E123",
                    (*at, "pools", pool),
                    f"The pool {_quote(pool)} is both the 'pool' of {owner} and one of its "
                    "'pools', so how many of its units an item needs is not clear.",
                    "Remove the 'pool', or take it out of 'pools'.",
                    component.id,
                )
            )
        taken = pool_units(component.settings)
        issues += [
            _issue(
                "E121",
                (*at, "keep", number),
                f"{owner} lets an item keep its units of {_quote(name)}, and takes none of them.",
                f"Add {_quote(name)} to its 'pools', or take it out of 'keep'.",
                component.id,
            )
            for name, number in _names(component, "keep").items()
            if name not in taken
        ]
    return issues


def kept_unit_issues(model: Model) -> list[Issue]:
    """- W216 for each server that needs more units of a pool than the pool has: no item is
      ever served there.
    - W215 for each pool that a server lets items keep and that reaches a ``sink`` with them, or
      that a block gives back and no item that comes there keeps.
    - W213 for items that wait, with units they keep, for what others keep or hold as they wait
      (the lock of #810, over more than one step), and for repairs that wait for a person whom
      such items have (#922).

    Checked with the parameters at their ``value`` and in each scenario; the first case that
    fails is named."""
    graph = _graph(model)
    keeps = any(_names(block, "keep") or _names(block, "give_back") for _, block in graph.nodes)
    keeps = keeps or any("repair_pool" in block.settings for _, block in graph.nodes)
    rooms = _rooms(graph) if keeps else {}
    # Most scenarios change no units, and the ways are then the same.
    followed: dict[_Reading, _Ways | None] = {}
    found: dict[tuple[str, tuple[str | int, ...]], Issue] = {}
    for case in _run_cases(model):
        issues = list(_too_many(model, graph, case))
        read = _reading(model, graph, case) if keeps else None
        if read is not None:
            if read not in followed:
                followed[read] = _follow(graph, rooms, read)
            ways = followed[read]
            issues += () if ways is None else _kept(model, graph, case, read, ways)
        for issue in issues:
            found.setdefault((issue.code, issue.place), issue)
    return sorted(found.values(), key=lambda issue: int(issue.place[1]))


def _needs(model: Model, component: Component, case: _Case) -> dict[str, Fraction] | None:
    """The units of each pool an item is served with; ``None`` where one cannot be read."""
    if component.type != "server":
        return {}
    needs: dict[str, Fraction] = {}
    for pool, units in pool_units(component.settings).items():
        number = _exact(model, _scalar(units), "integer", case, None)
        if number is None:
            return None
        needs[pool] = number
    return needs


def _too_many(model: Model, graph: _Graph, case: _Case) -> Iterator[Issue]:
    for index, component in graph.nodes:
        for name, units in (_needs(model, component, case) or {}).items():
            pool = graph.by_id.get(name)
            if pool is None or pool.type != "resource_pool":
                continue  # E124
            most = _most_units(model, graph, pool, case)
            if most is None or units <= max(most, Fraction(1)):
                continue  # a pool without a unit at work is W201's and W206's
            capacity = _exact(model, _scalar(pool.settings["capacity"]), "integer", case, None)
            has, raised = f"which has {_figures(most, 15)}", "the 'capacity'"
            if most != capacity:
                has = f"of which at most {_figures(most, 15)} are at work at once"
                raised = "the 'capacity' of the shifts"
            yield _issue(
                "W216",
                ("components", index, "params", "pools", name),
                f"An item at {_quote(component.id)} needs {_figures(units, 15)} units of "
                f"{_quote(name)}{case.text}, {has}, so no item is "
                "ever served there.",
                f"Raise {raised} of {_quote(name)}, or ask for fewer of its units.",
                component.id,
            )


@dataclass(frozen=True)
class _Repair:
    """How a server is repaired by a person of ``pool`` (#922)."""

    pool: str
    #: The server takes nobody once all the units that can fail have: its place is held.
    shuts: bool
    #: A failed unit holds its item until the repair; one that only slows still serves it.
    stops: bool


@dataclass(frozen=True)
class _Read:
    """What one case gives a block: the units its items are served with, how many items it
    serves and how many more wait in it (``None`` for no limit), whether it refuses items, and
    how it is repaired."""

    needs: tuple[tuple[str, Fraction], ...]
    serves: Fraction | None
    line: Fraction | None
    refuses: bool
    repair: _Repair | None


def _repairs(model: Model, graph: _Graph, case: _Case) -> dict[str, _Repair]:
    """By server, how a person repairs it."""
    found: dict[str, _Repair] = {}
    for _, block in graph.nodes:
        pool = block.settings.get("repair_pool")
        if block.type != "failure" or not isinstance(pool, str):
            continue
        server = graph.by_id.get(str(block.settings["target"]))
        if server is None or server.type != "server":
            continue  # E124
        slowed, stop_at = block.settings.get("speed"), block.settings.get("stop_at_failed")
        speed = None if slowed is None else _exact(model, _scalar(slowed), "number", case, None)
        stops = not speed or "preventive" in block.settings
        units = _exact(model, _scalar(server.settings["capacity"]), "integer", case, None)
        down = units if block.settings.get("per_unit") is True else Fraction(1)
        # With ``crew`` ``stays`` a failed unit is one less for the shift, and not for the server.
        stays = block.settings.get("crew") == "stays"
        last = _most_units(model, graph, server, case) if stays else units
        limit = None if stop_at is None else _exact(model, _scalar(stop_at), "integer", case, None)
        shuts = down is not None and (
            (stops and last is not None and down >= last) or (limit is not None and down >= limit)
        )
        found[server.id] = _Repair(pool, shuts, stops)
    return found


#: Where several blocks are read, by their ids.
_Reading = tuple[tuple[str, _Read], ...]


def _reading(model: Model, graph: _Graph, case: _Case) -> _Reading | None:
    """Every block as ``case`` has it; ``None`` where the units of one cannot be read."""
    found: list[tuple[str, _Read]] = []
    repairs = _repairs(model, graph, case)
    for _, block in graph.nodes:
        needs = _needs(model, block, case)
        if needs is None:
            return None

        def number(setting: str, block: Component = block) -> Fraction | None:
            given = block.settings.get(setting)
            return None if given is None else _exact(model, _scalar(given), "integer", case, None)

        serves = number("capacity") if block.type == "server" else Fraction(0)
        line = number("queue_capacity" if block.type == "server" else "capacity")
        refuses = _keeps_waiting(model, block, case)
        found.append(
            (block.id, _Read(tuple(needs.items()), serves, line, refuses, repairs.get(block.id)))
        )
    return tuple(found)


def _rooms(graph: _Graph) -> dict[str, tuple[str, ...]]:
    """By block, the blocks whose room an item that leaves it waits for: the next ones, or
    those behind blocks that hold no item (``branch``, and what items only pass through)."""
    successors = _successors(graph)
    rooms: dict[str, tuple[str, ...]] = {}
    for _, block in graph.nodes:
        found: dict[str, None] = {}
        left = [target for _, target in successors[block.id]]
        while left:  # bound: each block is looked at once
            name = left.pop()
            if name not in found:
                found[name] = None
                if graph.by_id[name].type in _HOLD_NONE:
                    left += [target for _, target in successors[name]]
        rooms[block.id] = tuple(name for name in found if graph.by_id[name].type not in _HOLD_NONE)
    return rooms


@dataclass
class _Ways:
    """What the ways through a model show. What an item holds is a pool, a server or a queue, by
    its id; a pool that it keeps is also named with each server it was let keep it at."""

    #: (pool, the server that let an item keep it) that reach a sink, by the sink.
    never_back: dict[_Held, str] = field(default_factory=dict)
    #: (block, pool) where a block with ``give_back`` gets an item that keeps the pool.
    given_back: set[tuple[str, str]] = field(default_factory=set)
    #: What is held while something else is waited for: the thing waited for, and where.
    waits: dict[_Held, dict[str, str]] = field(default_factory=dict)
    #: By server, what is held while its repair waits for a person of the pool in ``repairs``.
    stopped: dict[str, list[str]] = field(default_factory=dict)
    repairs: dict[str, str] = field(default_factory=dict)
    #: The most units of each pool that one item has in each block: waiting, and served.
    waiting: dict[tuple[str, str], Fraction] = field(default_factory=dict)
    served: dict[tuple[str, str], Fraction] = field(default_factory=dict)

    def wait(self, held: Iterable[_Held], wanted: str, at: str) -> None:
        for each in held:
            self.waits.setdefault(each, {}).setdefault(wanted, at)


def _most(into: dict[tuple[str, str], Fraction], block: str, units: Mapping[str, Fraction]) -> None:
    for pool, number in units.items():
        into[block, pool] = max(into.get((block, pool), Fraction(0)), number)


def _holding(kept: Mapping[str, _Units]) -> list[_Held]:
    """What an item that keeps ``kept`` holds: each pool, and the same by who let it."""
    return [*kept, *((pool, by) for pool, (_, keepers) in kept.items() for by in keepers)]


def _follow(graph: _Graph, rooms: Mapping[str, Sequence[str]], read: _Reading) -> _Ways | None:
    """Every way from the sources, with what an item keeps on it; ``None`` where there are too
    many."""
    ways, successors, reading = _Ways(), _successors(graph), dict(read)
    nothing: _Kept = ()
    left = deque((block.id, nothing) for _, block in graph.nodes if block.type == "source")
    seen = set(left)
    while left:  # bound: ``_MOST_STATES``
        name, kept = left.popleft()
        refusing = [room for room in rooms[name] if reading[room].refuses]
        after = _pass(graph.by_id[name], reading[name], dict(kept), refusing, ways)
        if len(seen) > _MOST_STATES:
            return None
        then = tuple(sorted(after.items()))
        for _, target in successors[name]:
            if (target, then) not in seen:
                seen.add((target, then))
                left.append((target, then))
    return ways


def _pass(
    block: Component,
    read: _Read,
    kept: dict[str, _Units],
    refusing: Sequence[str],
    ways: _Ways,
) -> dict[str, _Units]:
    """What an item that comes to ``block`` with ``kept`` keeps as it goes on, to a block of
    which ``refusing`` can refuse it."""
    if block.type == "sink":
        ways.never_back |= {held: block.id for held in _holding(kept) if isinstance(held, tuple)}
    _most(ways.waiting, block.id, {pool: units for pool, (units, _) in kept.items()})
    came, needs = _holding(kept), dict(read.needs)
    asked = {pool: units for pool, units in needs.items() if units > _units(kept, pool)}
    if block.type == "server":
        ways.wait(came, block.id, block.id)
    for pool in asked:
        ways.wait((*came, block.id), pool, block.id)
    _stopped(block.id, read, kept, asked, ways)
    _most(ways.served, block.id, {pool: units for pool, (units, _) in kept.items()} | asked)
    lets, gives = _names(block, "keep"), _names(block, "give_back")
    after = dict(kept)
    for pool in asked:
        if pool in lets:
            by = kept[pool][1] if pool in kept else ()
            after[pool] = (asked[pool], (*by, *((block.id,) if block.id not in by else ())))
    ways.given_back |= {(block.id, pool) for pool in gives if pool in after}
    stays = {pool: units for pool, units in after.items() if pool not in gives}
    # A finished item that the next block refuses has what goes back only as it moves on.
    still = _holding(stays if block.settings.get("release_at_end") is True else after)
    still += [] if block.settings.get("release_at_end") is True else asked
    for room in refusing:
        ways.wait((*still, block.id), room, block.id)
    if block.type in ("batch", "assemble"):
        return {pool: (_ANY, keepers) for pool, (_, keepers) in stays.items()}
    return stays


def _stopped(
    server: str, read: _Read, kept: Iterable[str], asked: Iterable[str], ways: _Ways
) -> None:
    """What waits for the person who repairs ``server``: its place, where no other unit of it
    can serve without such a person, and the units that an item in service has. An item that has
    such a person lets them do the repair (spec 2 "Repair by a person")."""
    repair = read.repair
    if repair is None:
        return
    ways.repairs[server] = repair.pool
    held = ways.stopped.setdefault(server, [])
    has = {*kept, *asked}
    if repair.stops and repair.pool not in has:
        held += sorted(has - {*held})
    if server not in held and (repair.shuts or (repair.stops and repair.pool in asked)):
        held.append(server)


def _units(kept: Mapping[str, _Units], pool: str) -> Fraction:
    return kept[pool][0] if pool in kept else Fraction(0)


def _never_short(
    model: Model, graph: _Graph, ways: _Ways, read: Mapping[str, _Read], case: _Case, more: int
) -> set[str]:
    """The pools with units for every item that the model has room for, and ``more`` units:
    nobody waits for them for ever. Repairs do not count, as each ends and gives its person
    back."""
    had: dict[str, Fraction] = {}
    endless: set[str] = set()
    for most, is_served in ((ways.served, True), (ways.waiting, False)):
        for (name, pool), units in most.items():
            if graph.by_id[name].type in {*_HOLD_NONE, "sink"}:
                continue
            places = read[name].serves if is_served else read[name].line
            if places is None:
                endless.add(pool)
            else:
                had[pool] = had.get(pool, Fraction(0)) + places * units
    found: set[str] = set()
    for name, total in had.items():
        block = graph.by_id.get(name)
        if name not in endless and block is not None and block.type == "resource_pool":
            given = _most_units(model, graph, block, case)
            if given is not None and total + more <= given:
                found.add(name)
    return found


def _kept(model: Model, graph: _Graph, case: _Case, read: _Reading, ways: _Ways) -> Iterator[Issue]:
    pools = {name for name, block in graph.by_id.items() if block.type == "resource_pool"}
    plenty = _never_short(model, graph, ways, dict(read), case, 0)
    waits = {
        held: {wanted: at for wanted, at in its.items() if wanted not in plenty}
        for held, its in ways.waits.items()
    }
    spare = _never_short(model, graph, ways, dict(read), case, 1)
    repaired = {at: pool for at, pool in ways.repairs.items() if pool in pools - spare}
    by_repair: set[tuple[str, str, str]] = set()
    for server, pool in repaired.items():
        for each in ways.stopped[server]:
            if pool not in waits.setdefault(each, {}):
                waits[each][pool] = server
                by_repair.add((each, pool, server))
    for index, block in graph.nodes:
        owner = _quote(block.id)
        if block.settings.get("target") in repaired and block.type == "failure":
            held = ways.stopped[str(block.settings["target"])]
            yield from _never_repaired(index, block, waits, held, pools, by_repair, case)
        for pool, number in _names(block, "keep").items():
            at = ("components", index, "params", "keep", number)
            sink = ways.never_back.get((pool, block.id))
            if sink is not None and pool in pools:
                yield _issue(
                    "W215",
                    at,
                    f"Items keep their units of {_quote(pool)} after {owner}, by its 'keep', "
                    f"and can reach {_quote(sink)} without giving them back; they then come "
                    "back as the item leaves.",
                    f"Add {_quote(pool)} to the 'give_back' of the step after which they are "
                    "free again.",
                    block.id,
                )
            round_ = _circle(waits, pool, block.id)
            if round_ and pool in pools:
                said = f"Items that keep units of {_quote(pool)} by the 'keep' of {owner}"
                yield _lock(at, block, said, _in_words(round_, pools, by_repair), _IN_ORDER, case)
        for pool, number in _names(block, "give_back").items():
            if (block.id, pool) not in ways.given_back and pool in pools:
                yield _issue(
                    "W215",
                    ("components", index, "params", "give_back", number),
                    f"The 'give_back' of {owner} names {_quote(pool)}, and no item that "
                    "comes there keeps any.",
                    f"Add {_quote(pool)} to the 'keep' of an earlier server, or remove it here.",
                    block.id,
                )


def _never_repaired(
    index: int,
    block: Component,
    waits: Mapping[_Held, Mapping[str, str]],
    holds: Sequence[str],
    pools: set[str],
    by_repair: set[tuple[str, str, str]],
    case: _Case,
) -> Iterator[Issue]:
    """W213 for a failure whose repair waits for a person that items have, which wait for what
    the failed server ``holds``."""
    pool, server = str(block.settings["repair_pool"]), str(block.settings["target"])
    for held in holds:
        round_ = _chain(waits, (pool, pool), held)
        if round_:
            steps = [*round_, (held, pool, server)]
            at = ("components", index, "params", "repair_pool")
            said = f"The repair of {_quote(server)} by {_quote(pool)}"
            words = _in_words(steps, pools, by_repair | {steps[-1]})
            yield _lock(at, block, said, words, _ANOTHER, case)
            return


def _circle(
    waits: Mapping[_Held, Mapping[str, str]], pool: str, keeper: str
) -> list[tuple[str, str, str]]:
    """The shortest round of waits from units of ``pool`` that ``keeper`` let items keep back to
    that pool, as (held, wanted, where); empty where there is none."""
    return _chain(waits, (pool, (pool, keeper)), pool)


def _chain(
    waits: Mapping[_Held, Mapping[str, str]], start: tuple[str, _Held], end: str
) -> list[tuple[str, str, str]]:
    """The fewest waits from ``start``, a thing and how it is held, to ``end``."""
    came: dict[str, tuple[str, str]] = {}
    left: deque[tuple[str, _Held]] = deque([start])
    while left:  # bound: each thing is looked at once
        name, held = left.popleft()
        for wanted, at in waits.get(held, {}).items():
            if wanted in came:
                continue
            came[wanted] = (name, at)
            if wanted == end:
                steps = [(name, wanted, at)]
                while steps[0][0] != start[0]:  # bound: the things that ``came`` has
                    before, where = came[steps[0][0]]
                    steps.insert(0, (before, steps[0][0], where))
                return steps
            left.append((wanted, wanted))
    return []


def _in_words(
    steps: Sequence[tuple[str, str, str]], pools: set[str], by_repair: set[tuple[str, str, str]]
) -> str:
    """The waits of a round, one after another; those ``by_repair`` are for a failed unit."""
    said: list[str] = []
    for held, wanted, where in steps:
        has = f"{'units of' if held in pools else 'a place at'} {_quote(held)}"
        wants = f"{'units of' if wanted in pools else 'a place at'} {_quote(wanted)}"
        if (held, wanted, where) in by_repair:
            fails = "fails" if held == where else f"fails with {has}"
            said.append(f"{_quote(where)}, when it {fails}, waits for {wants}")
        else:
            said.append(f"items with {has} wait at {_quote(where)} for {wants}")
    return ", and ".join(said)


_IN_ORDER = (
    "Take all the units at the first of these steps, take them in the same order everywhere, "
    "or give them back before the step that waits."
)
_ANOTHER = (
    "Let a pool do the repairs whose units no item has as it waits, or give the units back "
    "before the step that waits."
)


def _lock(
    at: tuple[str | int, ...], block: Component, who: str, waits: str, hint: str, case: _Case
) -> Issue:
    return _issue(
        "W213",
        at,
        f"{who} can wait for ever: {waits}. Once all that is waited for is held like "
        f"this{case.text}, none of them moves again.",
        hint,
        block.id,
    )
