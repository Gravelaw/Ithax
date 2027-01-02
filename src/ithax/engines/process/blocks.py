"""The process blocks on SimPy: ``source``, ``server``, ``delay``, ``branch``, ``queue``,
``batch``, ``unbatch``, ``store`` and ``sink`` (spec 2 "Block reference").

SimPy schedules every event: a source is a SimPy process that waits one interarrival time
between items, and a service or a delay is a SimPy timeout whose callback ends it. The
blocks keep their own queues and counts, and the bookkeeping of
``ithax.engines.process.statistics``.

Wiring: every block is a ``Block``. ``receive(item)`` hands it an item at the current
time, and ``accepts()`` says whether it can take one now; a block with output ports
connects each to the block that ``connect(port, target)`` names. A new block type is one
more subclass in ``BLOCK_TYPES``.

Blocking (spec 2 "Blocking"): a server with ``queue_capacity`` and a full ``queue`` with
``on_full`` ``block`` refuse an item, and so does a block that items only pass through when
the block after it does (``_PassThrough``); every other block always accepts. A block passes an
item on with ``send(item, target, then)``: when ``target`` accepts, it
receives the item and ``then()`` runs at the same instant; otherwise the move waits in the
target's ``blocked`` line, first in, first out, and runs as soon as the target calls
``space_freed()``, at that same instant. A server's ``then`` releases its unit, so a unit
holding a refused item stays busy; a delay, a branch, a batch and an unbatch have nothing to
release, and neither does a store, whose item took its unit of stock on arrival. A queue
does not ``send``: it offers its next item and, when refused, waits in the
target's ``blocked`` line with a step that takes the item its discipline picks at the
moment space frees. A source does not send either: it discards an item its next block
refuses (spec 2 "Source when blocked").

Batches (spec 2 "Batch timeout"): a batch is an ``Item`` whose ``contents`` are the units it
collected, in arrival order, and whose ``created`` is its first unit's; it moves as one
unit. An unbatch passes on the contents of what it receives, one level, or a single item as
it is. A sink counts a batch once, and every item a batch holds leaves work in progress with
it, as at a queue that discards it.

Offers and ``then`` steps go through the replication's ``Transfers``, which runs them one
after another, first in, first out, instead of nested: a branch routed back to itself, or a
long line of blocked servers freeing at one instant, would otherwise nest one call per pass
and overflow Python's stack. A move out of ``blocked`` takes its item at once, so the
target's ``accepts()`` is always read against what it holds.

Random numbers come only from the component's own stream (spec 1 "Random streams"): a
source draws each interarrival time after creating an item, a server draws each service
time when that service starts (and then, with ``types``, the set-up before it), a delay
draws each time when the item arrives, a ``probability`` branch draws once per item when it
arrives, and a store draws each lead time when it places the order; a pool with
``absenteeism`` draws the units absent at the start of each shift.

Settings arrive as the process adapter's engine input holds them
(``ithax.engines.process.translate``): SI floats, whole numbers, words, and distributions
as objects of resolved numbers.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections import deque
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from types import MappingProxyType
from typing import Any, ClassVar, Protocol

import numpy
import simpy

from ithax.engines.process.arrivals import DEFAULT_PERIOD_S, OpenClock, RateSchedule, floated
from ithax.engines.process.clock import delay_until, event_at, exact
from ithax.engines.process.item_expressions import (
    calculation_from_json,
    condition_from_json,
    factor_from_json,
    multiplied,
)
from ithax.engines.process.item_types import ItemType, ServerTypes, TypeResults, Unit
from ithax.engines.process.samplers import sampler_from_json
from ithax.engines.process.statistics import Tally, TimeWeighted, Values, Window
from ithax.model.exact import reported
from ithax.model.pools import pool_units

__all__ = [
    "BLOCK_TYPES",
    "TRANSFER_CHECK_STEPS",
    "Batch",
    "Block",
    "Branch",
    "Context",
    "Delay",
    "Failure",
    "Item",
    "OpeningHours",
    "Queue",
    "ResourcePool",
    "Schedule",
    "Server",
    "Sink",
    "Source",
    "Stopped",
    "Store",
    "Transfers",
    "Unbatch",
    "Units",
    "attribute_of",
    "clock_step",
    "sampler_from_json",
]


@dataclass
class Item:
    """One unit moving through the model: when it was created, when it arrived at the block
    now holding it, and, for a batch, the units it holds in the order the batch collected
    them (empty for a single item). A batch's ``created`` is its first unit's, and so are
    its ``attributes`` (#358), the numbers a source drew for the item, by name, and what it has
    ``passed``: when it last came to each ``measure``, by id (#1172). A single item has the pool
    units it has ``kept`` from a step before (#924); a batch's are those of the items in it."""

    created: float
    arrived: float
    contents: tuple[Item, ...] = ()
    attributes: dict[str, float] = field(default_factory=dict)
    passed: dict[str, float] = field(default_factory=dict)
    kept: dict[ResourcePool, int] | None = None

    def singles(self) -> Iterator[Item]:
        """The single items the unit is, at any depth of batches."""
        pending = [self]
        while pending:  # bound: the units a batch holds
            unit = pending.pop()
            pending += unit.contents
            if not unit.contents:
                yield unit

    def count(self) -> int:
        """The number of items the unit is: 1 for a single item, the items of every unit
        it holds for a batch."""
        return sum(part.count() for part in self.contents) if self.contents else 1


def _kept_units(item: Item) -> dict[ResourcePool, int]:
    """The pool units that an item keeps, or the items of a batch together (#924)."""
    if not item.contents:
        return item.kept or {}
    kept: dict[ResourcePool, int] = {}
    for unit in item.singles():
        for pool, units in (unit.kept or {}).items():
            kept[pool] = kept.get(pool, 0) + units
    return kept


def _keep(item: Item, pool: ResourcePool, units: int) -> None:
    """The item keeps ``units`` more; a batch's are with its first item."""
    while item.contents:  # bound: the depth of a batch
        item = item.contents[0]
    if units:
        item.kept = {**(item.kept or {}), pool: (item.kept or {}).get(pool, 0) + units}


def _let_go(item: Item, pools: Sequence[ResourcePool]) -> dict[ResourcePool, int]:
    """The units of ``pools`` that the item, or each item of a batch, kept until now."""
    found = {pool: units for pool, units in _kept_units(item).items() if pool in pools}
    for unit in item.singles() if found else ():
        unit.kept = {pool: n for pool, n in (unit.kept or {}).items() if pool not in found}
    return found


def _give(taken: Mapping[ResourcePool, int]) -> None:
    for pool, units in taken.items():
        pool.give(units)


def _give_back(taken: Mapping[ResourcePool, int]) -> None:
    """Every pool has its units back before anyone in line is looked at."""
    for pool, units in taken.items():
        pool.release(units)
    for pool in taken:
        pool.look_again()


def _hand_over(units: Mapping[ResourcePool, int], needs: Mapping[ResourcePool, int]) -> None:
    """An item gets what it ``needs`` of the ``units`` of another, which hold all of it, and
    the others go back."""
    rest = {pool: n - needs.get(pool, 0) for pool, n in units.items()}
    _give_back({pool: n for pool, n in rest.items() if n > 0})


def _pools_named(names: Sequence[str], blocks: Mapping[str, Block]) -> dict[str, ResourcePool]:
    found: dict[str, ResourcePool] = {}
    for name in names:
        pool = blocks[name]
        assert isinstance(pool, ResourcePool)  # validation checks the type (E124)
        found[name] = pool
    return found


def attribute_of(item: Item, name: str) -> float:
    """An item's attribute ``name``; 0 for an item that has none of that name (#358)."""
    return item.attributes.get(name, 0.0)


#: More than the items of any run, so that interrupted ones are before the others.
_BEFORE_ALL = 1 << 62
#: The ranks of items that had a unit and no service yet come after those of interrupted ones.
_AFTER_INTERRUPTED = 1 << 60


class _Line:
    """The items waiting at a server or queue, taken in its discipline's order (spec 2
    "Discipline"): the first (``fifo``), the last (``lifo``), or the smallest
    ``priority_attribute``, the first of them on a tie (#358). A priority line is a heap
    keyed by (value, arrival order), so taking one is O(log n) however long the line is
    (review of PR #402: picking by position in a deque made draining a backlog cubic); an
    item that leaves early (reneging) is marked and skipped when it reaches the top."""

    def __init__(self, block_id: str, settings: Mapping[str, Any]) -> None:
        discipline = settings.get("discipline", "fifo")
        if discipline not in (*DISCIPLINES, "priority"):
            raise ValueError(f"'{block_id}' has discipline {discipline!r}")
        self._attribute = str(settings["priority_attribute"]) if discipline == "priority" else None
        self._last = discipline == "lifo"
        self._items: deque[Item] = deque()
        self._heap: list[tuple[float, int, Item]] = []
        self._gone: set[int] = set()  # ids of heap items that left early
        self._count = 0
        self._arrivals = 0

    def __len__(self) -> int:
        return self._count

    def append(self, item: Item) -> None:
        self._count += 1
        if self._attribute is None:
            self._items.append(item)
            return
        self._arrivals += 1
        heapq.heappush(self._heap, (attribute_of(item, self._attribute), self._arrivals, item))

    def put_back(self, item: Item, rank: int) -> None:
        """An item that had a unit waits again, in a priority line: before those of its
        priority that had none, and among those that had by the order of ``rank``."""
        assert self._attribute is not None  # validation: ``interrupts`` needs priorities (E122)
        self._count += 1
        value = attribute_of(item, self._attribute)
        heapq.heappush(self._heap, (value, rank - _BEFORE_ALL, item))

    def first(self) -> Item | None:
        """The next item of a priority line, which stays in it."""
        while self._heap:  # bound: each item is pushed once
            item = self._heap[0][2]
            if id(item) not in self._gone:
                return item
            heapq.heappop(self._heap)
            self._gone.discard(id(item))
        return None

    def priority(self, item: Item) -> float:
        """The value that orders ``item`` in a priority line."""
        assert self._attribute is not None
        return attribute_of(item, self._attribute)

    def take(self) -> Item:
        """Removes and returns the next item; the line is not empty."""
        self._count -= 1
        if self._attribute is None:
            return self._items.pop() if self._last else self._items.popleft()
        while True:  # bound: each item is pushed once, so at most every marked one is popped
            item = heapq.heappop(self._heap)[2]
            if id(item) in self._gone:
                self._gone.discard(id(item))
                continue
            return item

    def _compact(self) -> None:
        """Drops the marked items once they outnumber the waiting ones, so the heap stays
        within twice the line however many leave before a take (review of PR #402): at
        most one rebuild per as many removals as it keeps, amortised O(log n) each."""
        if self._count == 0:
            self._heap.clear()
            self._gone.clear()
        elif len(self._gone) > self._count:
            self._heap = [entry for entry in self._heap if id(entry[2]) not in self._gone]
            heapq.heapify(self._heap)
            self._gone.clear()

    def remove(self, item: Item) -> None:
        """Removes ``item`` itself, which is in the line: items equal in value differ."""
        self._count -= 1
        if self._attribute is not None:
            self._gone.add(id(item))
            self._compact()
            return
        for index, held in enumerate(self._items):
            if held is item:
                del self._items[index]
                return


#: How many transfer steps run between two calls of a ``Transfers``' ``should_stop``.
TRANSFER_CHECK_STEPS = 1024


class Stopped(Exception):
    """Raised out of a ``Transfers`` whose ``should_stop`` said yes."""


#: Spec 2 "Zero-time loops" (#74; M2-5, M4-14): a replication stops when more than this many
#: events and same-instant transfer steps happen at one simulated instant.
INSTANT_STEP_LIMIT = 1_000_000


class ZeroTimeLoop(Exception):
    """More than ``INSTANT_STEP_LIMIT`` steps happened at the instant ``at`` (seconds)."""

    def __init__(self, at: float) -> None:
        super().__init__(at)
        self.at = at


def clock_step(end: float) -> float:
    """The least time that the clock of a run to ``end`` tells from nothing: two readings
    nearer than this can be one number as the run ends (#1057). At most 1 ns, since a very long
    run may have all its items early on (review of #1163)."""
    return min(math.ulp(end), 1e-9)


class InstantCounter:
    """Counts the steps (events run and transfer steps) at the current simulated instant,
    from 0 each time the clock moves, and raises ``ZeroTimeLoop`` past the limit: items
    circling blocks that take no time would otherwise run until the run's time limit. The
    clock of a run that ends at ``end`` moves when it goes on by more than its ``clock_step``,
    so a block that waits again and again for less, such as a schedule with a period of
    1e-300 s, is stopped too (#1057)."""

    def __init__(self, env: simpy.Environment, end: float = 0.0) -> None:
        self._env = env
        self._now = env.now
        self._step = clock_step(end)
        self._count = 0

    def tick(self) -> None:
        """One more step at the current instant."""
        now = self._env.now
        if now - self._now > self._step:
            self._now, self._count = now, 0
        self._count += 1
        if self._count > INSTANT_STEP_LIMIT:
            raise ZeroTimeLoop(float(now))


def _never() -> bool:
    return False


class Transfers:
    """Same-instant steps of moving items, run one after another in the order they are
    asked for, rather than nested.

    Items can circle blocks that take no time (a branch routed back to itself) for very
    long, or forever, within one SimPy event, so ``should_stop`` is asked every
    ``TRANSFER_CHECK_STEPS`` steps here too; when it says yes, ``Stopped`` is raised."""

    def __init__(
        self, should_stop: Callable[[], bool] = _never, counter: InstantCounter | None = None
    ) -> None:
        self._should_stop = should_stop
        self._counter = counter
        self._pending: deque[Callable[[], None]] = deque()
        self._running = False
        self._steps = 0

    def run(self, step: Callable[[], None]) -> None:
        """Runs ``step`` now, or after the steps already asked for when called from one."""
        self._pending.append(step)
        if self._running:
            return
        self._running = True
        try:
            while self._pending:
                self._steps += 1
                if self._steps % TRANSFER_CHECK_STEPS == 0 and self._should_stop():
                    raise Stopped
                if self._counter is not None:
                    self._counter.tick()
                self._pending.popleft()()
        finally:
            self._running = False


@dataclass(frozen=True)
class Context:
    """What every block of one replication shares: the SimPy environment, the observed
    period, the model's work in progress (``model.wip.mean``) and the item transfers."""

    env: simpy.Environment
    window: Window
    wip: TimeWeighted
    transfers: Transfers = field(default_factory=Transfers)
    waiting: _Waiting = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "waiting", _Waiting(self.env, self.transfers))


def _nothing() -> None:
    """What a block without capacity does once an item it sent has moved."""


class Block:
    """One component of a replication."""

    #: The output ports of the type; a branch's come from its routes (``ports()``).
    outputs: ClassVar[tuple[str, ...]] = ()

    def __init__(
        self,
        component_id: str,
        settings: Mapping[str, Any],
        context: Context,
        rng: numpy.random.Generator,
    ) -> None:
        self.id = component_id
        self.context = context
        self._env = context.env  # ``now`` is read several times per item
        self.rng = rng
        self.targets: dict[str, Block] = {}
        # Moves of items this block refused, waiting for space, oldest first.
        self.blocked: deque[Callable[[], None]] = deque()
        # Items that a ``least_busy`` branch has sent here and that are not yet offered.
        self.coming = 0
        self.configure(settings)

    def configure(self, settings: Mapping[str, Any]) -> None:
        """Reads the component's settings; a block without settings reads none."""

    def ports(self) -> tuple[str, ...]:
        """The block's output ports."""
        return self.outputs

    def connect(self, port: str, target: Block) -> None:
        """Connects output port ``port`` to ``target``."""
        if port not in self.ports():
            raise ValueError(f"'{self.id}' has no output port '{port}'")
        self.targets[port] = target

    def target(self, port: str) -> Block:
        """The block output port ``port`` is connected to."""
        try:
            return self.targets[port]
        except KeyError:
            raise ValueError(f"output port '{self.id}.{port}' is not connected") from None

    def inlet(self, port: str) -> Block:
        """What an item reaching input port ``port`` is given to: the block itself, or for
        an ``assemble`` one block per input (#354)."""
        return self

    def bind(self, blocks: Mapping[str, Block]) -> None:
        """Finds the blocks its settings name (a server's ``pool``, a schedule's or failure's
        ``target``), once every block exists and before any starts; most name none."""

    def start(self) -> None:
        """Starts the block's own processes at time 0; most blocks have none."""

    def accepts(self) -> bool:
        """Whether the block can take an item now."""
        return True

    def receive(self, item: Item) -> None:
        """Takes ``item`` at the current time."""
        raise NotImplementedError(f"'{self.id}' has no input port")

    def waiting_items(self) -> int:
        """The items waiting in the block's queue (spec 2 "Branch rules"): 0 for a block
        without a queue."""
        return 0

    def load(self, ahead: int) -> tuple[float, int]:
        """What the rule ``least_busy`` compares (spec 2 "Branch rules"; #827) for one more
        item with ``ahead`` items on their way before it: 0 where it would not wait."""
        return (0.0, 0)

    def send(
        self,
        item: Item,
        target: Block,
        then: Callable[[], None],
        refused: Callable[[], None] | None = None,
        counted: bool = False,
    ) -> None:
        """Moves ``item`` to ``target`` and runs ``then``, now if ``target`` accepts it,
        otherwise as soon as ``target`` frees space (spec 2 "Blocking"), with ``refused`` run
        first. With ``counted`` the item is among the ``target``'s ``coming`` until then."""
        transfers = self.context.transfers
        if counted:
            target.coming += 1

        def move() -> None:
            target.receive(item)
            transfers.run(then)

        def offer() -> None:
            if counted:
                target.coming -= 1
            if target.accepts():
                move()
            else:
                target.blocked.append(move)
                if refused is not None:
                    refused()

        transfers.run(offer)

    def space_freed(self) -> None:
        """Moves the items this block refused, oldest first, while it accepts."""
        while self.blocked and self.accepts():
            self.blocked.popleft()()

    def metrics(self) -> dict[str, float]:
        """This replication's value of each of the type's metrics, by measure."""
        return {}

    def levels(self) -> dict[str, float]:
        """The values of the block's time-persistent statistics now, by measure, for the
        ``timeseries`` table (spec 2 "Statistic definitions")."""
        return {}

    @property
    def now(self) -> float:
        """The current simulation time."""
        return float(self._env.now)


class Source(Block):
    """Creates one item, waits one interarrival time, repeats. The first item is created at
    ``first_arrival`` (0 s when absent); after ``max_items`` items the source stops. With
    ``arrival_rate`` in place of ``interarrival``, items arrive at that changing rate
    (``arrivals.RateSchedule``; #352). An
    item the next block cannot accept is discarded and counted (spec 2 "Source when
    blocked")."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        table = settings.get("arrival_rate")
        self.rate = None if table is None else RateSchedule(table)
        self.interarrival = (
            None if table is not None else sampler_from_json(settings["interarrival"])
        )
        self.first_arrival = float(settings.get("first_arrival", 0.0))
        #: Set by the ``opening_hours`` that name the source (#823).
        self.hours: OpenClock | None = None
        max_items = settings.get("max_items")
        self.max_items: int | None = None if max_items is None else int(max_items)
        # Each attribute's sampler, drawn in this order for every item made (#358).
        self.attributes = {
            str(name): sampler_from_json(distribution)
            for name, distribution in (settings.get("attributes") or {}).items()
        }
        self.created = 0
        self.discarded = 0

    def start(self) -> None:
        if self.rate is not None:
            if not self.rate.silent:  # all rates 0: nothing to create, nothing drawn
                self.context.env.process(self._create_at_rate(self.rate))
            return
        create = self._create() if self.hours is None else self._create_in_hours(self.hours)
        self.context.env.process(create)

    def _create_at_rate(self, rate: RateSchedule) -> Generator[simpy.Event, Any, None]:
        """Arrivals by inversion of the cumulative rate (``arrivals``): one exponential(1)
        draw at time 0 and one after each item, none at time 0 (judge decision on #359)."""
        env = self.context.env
        cumulative = 0.0
        made = 0
        while True:  # bound: max_items, else the run's end time
            cumulative += self.rng.exponential(1.0)
            due = rate.time_of(cumulative)
            if due == math.inf:
                return
            yield env.timeout(delay_until(env.now, due))
            self._make_one()
            made += 1
            if self.max_items is not None and made >= self.max_items:
                return

    def _create(self) -> Generator[simpy.Event, Any, None]:
        assert self.interarrival is not None
        env = self.context.env
        if self.first_arrival > 0.0:
            yield env.timeout(self.first_arrival)
        made = 0
        while True:  # bound: max_items, else the run's end time
            self._make_one()
            made += 1
            if self.max_items is not None and made >= self.max_items:
                return
            yield env.timeout(self.interarrival(self.rng))

    def _create_in_hours(self, clock: OpenClock) -> Generator[simpy.Event, Any, None]:
        """As ``_create``, by the time that the source has been open: ``first_arrival`` counts
        from the first opening, and an interarrival time stands still while it is closed."""
        assert self.interarrival is not None
        env = self.context.env
        passed, made = exact(self.first_arrival), 0
        while True:  # bound: max_items, else the run's end time
            due, opens = clock.item_at(passed)
            if due == math.inf:
                return
            yield event_at(env, due)
            if opens:
                yield env.timeout(0.0)  # after the units that open at this instant
            self._make_one()
            made += 1
            if self.max_items is not None and made >= self.max_items:
                return
            wait = self.interarrival(self.rng)
            if wait == math.inf:
                return
            passed += exact(wait)

    def _make_one(self) -> None:
        now = self.now
        observed = self.context.window.observes(now)
        if observed:
            self.created += 1
        out = self.target("out")
        drawn = {name: draw(self.rng) for name, draw in self.attributes.items()}
        if out.accepts():
            self.context.wip.add(now, 1)
            out.receive(Item(created=now, arrived=now, attributes=drawn))
        elif observed:
            self.discarded += 1

    def metrics(self) -> dict[str, float]:
        return {
            "created": float(self.created),
            "discarded": self.discarded / self.context.window.period,
        }


@dataclass(eq=False)
class _Hold:
    """One item holding a unit of a server: its order of seizing and of starting service,
    when its service ends, and its state (spec 2 "Pool" and "Failure")."""

    item: Item
    seized: int
    #: ``reserved`` (holds the server unit, its service not begun), ``serving``,
    #: ``suspended`` (by a failure) or ``finished`` (waiting to move on).
    state: str = "reserved"
    started: int = 0
    ends: float = 0.0
    remaining: float | Fraction = 0.0
    #: Bumped to cancel the end of service already scheduled.
    timer: int = 0
    #: Its unit, if it has failed: the hold is then in neither ``held`` nor ``busy``.
    down: _Down | None = None
    #: Has the pool units it needs, and how many of each pool it asked for or has, beyond those
    #: that its item keeps: they go back when the item moves on (#924).
    granted: bool = False
    taken: Mapping[ResourcePool, int] = MappingProxyType({})
    #: Waits for pools behind the repairs that go before others, and is none (``_Call``).
    first: bool = False
    #: Its finished item was refused by the next block, and waits on the unit to move.
    refused: bool = False
    #: The speed of its unit: below 1 while the unit is slowed by a failure with ``speed``
    #: (#356), which ``slow`` names.
    speed: float = 1.0
    slow: _Slow | None = None
    #: The full-speed work left when the current rate began, and when it began: kept apart
    #: from ``ends``, which a tiny speed can put beyond the floats, and exact once a speed
    #: below 1 has touched it, so no rounding loses it (reviews of PR #390).
    work: float | Fraction = 0.0
    since: float = 0.0
    #: With item types (#1164): the item's, what its unit served before, whether the unit is
    #: being set up, and the service that follows.
    kind: ItemType | None = None
    before: ItemType | None = None
    setting_up: bool = False
    service: float | Fraction = 0.0


@dataclass(frozen=True)
class _Interrupted:
    """An item whose service was interrupted: its full-speed work left, and when its service
    first began among those of the server."""

    left: float | Fraction
    rank: int


class _HoldTime:
    """All of a hold's work and end arithmetic (#356; reviews of PR #390, the class "a
    hold's time and work lose range or precision"). The work and the time its rate began
    are kept, exact once a speed below 1 has touched them; the end is derived from them and
    rounded once through ``model.exact.reported``, which gives infinity beyond the floats.
    Work left is never read back from the end: it is the stored work less the elapsed time
    at the rate, whatever the speed (review of PR #390, a tiny work lost to a rounded end)."""

    @staticmethod
    def end(now: float, work: float | Fraction, speed: float) -> float:
        """When ``work`` seconds of full-speed work done at ``speed`` from ``now`` end."""
        if speed == 1.0 and isinstance(work, float):
            ends = now + work
            if math.isfinite(ends):
                return ends  # as before #356
        if _HoldTime.endless(work):
            return math.inf  # an infinite work never ends (review of PR #390)
        rounded = reported(exact(now) + exact(work) / exact(speed))
        return math.inf if rounded is None else max(now, rounded)

    @staticmethod
    def left(hold: _Hold, now: float) -> float | Fraction:
        """The full-speed work ``hold`` has left at ``now``, exact and at least 0, or infinite:
        always the stored work less the elapsed time at the rate, never read back from
        ``ends``, which may have rounded a tiny work away (review of PR #390). Returned as a
        float when that float is exact, so a resumed full-speed hold keeps the float path."""
        if _HoldTime.endless(hold.work):
            return math.inf  # through every slowing, stop and repair
        done = (exact(now) - exact(hold.since)) * exact(hold.speed)
        left = max(Fraction(0), exact(hold.work) - done)
        rounded = reported(left)  # finite: at most the stored work
        return rounded if rounded is not None and exact(rounded) == left else left

    @staticmethod
    def endless(work: float | Fraction) -> bool:
        """Whether a work is infinite: a sample can be, and has no exact value."""
        return isinstance(work, float) and math.isinf(work)


@dataclass(eq=False)
class _Slow:
    """A unit of a server slowed to ``speed`` by a failure with ``speed`` (#356; judge
    decision on #359): the hold on it, or ``None`` while the unit is free."""

    speed: float
    hold: _Hold | None = None
    #: Also stopped by another failure while free (review of PR #390); a slowed unit that
    #: failed with an item is stopped through that item's hold.
    down: _Down | None = None
    #: The unit while it is free, on a server with ``types``; ``None`` also where the failure
    #: came while an item that had finished was still on it.
    unit: Unit | None = None


@dataclass(eq=False)
class _Down:
    """A failed unit of a server: the hold on it, or, without one, what it is when repaired: a
    slowed unit, or on a server with ``types`` the unit with the type it served last."""

    hold: _Hold | None = None
    slow: _Slow | None = None
    unit: Unit | None = None
    #: The repair that waits for a person.
    call: _Call | None = None


@dataclass(eq=False)
class _Call:
    """A repair that needs a person of a pool (spec 2 "Repair by a person"; #922)."""

    taken: Mapping[ResourcePool, int]
    #: The person is there.
    came: simpy.Event
    #: Goes before the items that wait for the pool.
    first: bool
    #: The failed unit, until the person is there.
    down: _Down | None = None
    #: Done by the person whom the item on the failed unit has, and whether that one's unit
    #: counts as held up by the item meanwhile.
    own: bool = False
    counted: bool = False

    def served(self) -> None:
        """The person is there now."""
        if self.down is not None:
            self.down.call = None
        self.came.succeed()

    def at_work(self, change: int) -> None:
        """The item's own person begins the repair (1), or is held up by the item again (-1)."""
        for pool, units in self.taken.items():
            pool.stuck(-change * units)


class _Asks(Protocol):
    """Who waits for units of pools: an item (``_Hold``) or a repair (``_Call``)."""

    taken: Mapping[ResourcePool, int]
    first: bool


class Units(Block):
    """A block with units whose number can change over time: a server or a pool.

    ``capacity`` is the nominal number of units. A ``schedule`` sets ``scheduled`` (capped
    at ``capacity``) and a ``failure`` counts ``failed`` units; the available capacity is
    the smaller of the scheduled capacity and the units that have not failed, or, when the
    failure's ``crew`` ``stays``, the scheduled capacity minus the failed units, at least 0;
    it is 0 while ``stop_at_failed`` units are down (spec 2 "Schedule", "Failure"; #809).
    Without either block, it is ``capacity`` for ever and the statistics are computed
    exactly as before the two blocks existed, so no result changes.

    With either, ``utilization`` is the time-integral of the busy units, counted at each
    instant up to the available capacity, over the time-integral of that capacity; NaN when
    nothing is available over the whole period. ``busy`` counts the busy units. A rise of
    the available capacity runs ``on_rise`` as a transfer step, so waiting items start at
    that instant."""

    def _setup_units(self, capacity: int, on_rise: Callable[[], None]) -> None:
        self.capacity = capacity
        self.busy = 0
        self._on_rise = on_rise
        self.scheduled = capacity
        self.failed = 0
        self.degraded = 0
        #: A failure's ``crew`` and ``stop_at_failed``, and whether the block is stopped (#809).
        self.crew_moves = True
        self.stop_at: int | None = None
        self.stopped = False
        self.has_schedule = False
        self.has_failure = False
        window = self.context.window
        self.available_units = TimeWeighted(window, float(capacity))
        self.scheduled_units = TimeWeighted(window, float(capacity))
        self.up = TimeWeighted(window, 1.0)
        self.counted_busy = TimeWeighted(window)
        self.busy_units = TimeWeighted(window)
        # How the units spend their time (spec 2 "How a station spends its time"; #820): the
        # busy ones whose item cannot go on, those that are down and those off shift.
        self.stuck_units = TimeWeighted(window)
        # Those that serve an item, at most the available ones, as ``counted_busy`` is.
        self.counted_working = TimeWeighted(window)
        self.down_units = TimeWeighted(window)
        self.off_units = TimeWeighted(window)

    @property
    def available(self) -> int:
        """The units that may hold an item now."""
        if self.stopped:
            return 0
        if self.crew_moves:
            return min(self.scheduled, self.capacity - self.failed)
        return max(0, min(self.scheduled, self.capacity) - self.failed)

    @property
    def varies(self) -> bool:
        """Whether a schedule or a failure changes the block's capacity."""
        return self.has_schedule or self.has_failure

    def track(self) -> None:
        """Records the capacity statistics after a change, when a schedule or failure acts."""
        if not self.varies:
            return
        now = self.now
        available = self.available
        self.available_units.set(now, available)
        self.scheduled_units.set(now, min(self.scheduled, self.capacity))
        self.up.set(now, 1.0 if self._down() < self.capacity and not self.stopped else 0.0)
        self.counted_busy.set(now, min(self.busy, available))
        self._note_working()
        in_use, held_up = self.in_use(), self.held_up()
        idle = max(0, available - in_use)
        spare = self.capacity - in_use - held_up - idle
        off = min(self.capacity - min(self.scheduled, self.capacity), spare)
        self.off_units.set(now, off)
        self.down_units.set(now, held_up + spare - off)

    def stuck(self, change: int) -> None:
        """A busy unit's item cannot go on (``change`` 1), or goes on again (-1)."""
        self.stuck_units.add(self.now, change)
        self._note_working()

    def _note_working(self) -> None:
        if self.varies:
            working = self.busy - self.stuck_units.value
            self.counted_working.set(self.now, min(working, self.available))

    def held_up(self) -> int:
        """The failed units that still hold an item; none on a pool, which has no failures."""
        return 0

    def in_use(self) -> int:
        """The units that hold an item and have not failed."""
        return self.busy

    def shares(self, waiting: float | None = None, setup: float | None = None) -> dict[str, float]:
        """The share of the units' time in each state, over every unit and the whole period,
        so that they add up to 1; ``waiting`` is the integral of the units whose item waits for
        a pool, ``setup`` that of the units that are being set up."""
        total = self.capacity * self.context.window.period
        blocked = self.stuck_units.integral()
        spent = {"working": self.busy_units.integral() - blocked, "blocked": blocked}
        if setup is not None:
            spent |= {"working": spent["working"] - setup, "setup": setup}
        if waiting is not None:
            spent |= {"waiting": waiting, "down": self.down_units.integral()}
        spent["off_shift"] = self.off_units.integral()
        shares = {f"state.{name}": max(0.0, held / total) for name, held in spent.items()}
        return {**shares, "state.idle": max(0.0, 1.0 - math.fsum(shares.values()))}

    def _down(self) -> int:
        """The units that are down for ``availability`` and ``stop_at_failed``: a slowed one
        counts as failed (judge decision on #359)."""
        return self.failed + self.degraded - self._slowed_and_failed()

    def _slowed_and_failed(self) -> int:
        """Units both slowed and failed, counted once in ``_down`` (#356); none on a block
        without slowing."""
        return 0

    def track_failures(self) -> None:
        """After a unit has failed or been repaired: whether the block is stopped, and the
        statistics."""
        self.stopped = self.stop_at is not None and self._down() >= self.stop_at
        self.track()

    def set_scheduled(self, capacity: int) -> None:
        """The scheduled capacity becomes ``capacity`` now (spec 2 "Schedule")."""
        before = self.available
        self.scheduled = capacity
        self.track()
        if self.available > before:
            self.context.transfers.run(self._on_rise)

    def utilization(self) -> float:
        """Spec 2 ``<server>.utilization`` and ``<pool>.utilization``."""
        if not self.varies:
            return self.busy_units.mean() / self.capacity
        available = self.available_units.integral()
        return self.counted_busy.integral() / available if available > 0.0 else math.nan

    def working_utilization(self) -> float:
        """Spec 2 ``<server>.utilization.working``: the same without the blocked units (#820)."""
        if not self.varies:
            return (self.busy_units.mean() - self.stuck_units.mean()) / self.capacity
        available = self.available_units.integral()
        return self.counted_working.integral() / available if available > 0.0 else math.nan

    def utilization_level(self) -> float:
        """The ``utilization`` time-series value now: busy units over ``capacity``, or, with
        a schedule or failure, busy units up to the available ones over those, 0 when none
        is available."""
        busy = self.busy
        if not self.varies:
            return busy / self.capacity
        available = self.available
        return min(busy, available) / available if available > 0 else 0.0


class _Patience:
    """Reneging for a block with ``patience`` (spec 2 "Reneging"; #353, D11; judge decision
    on #359): ``start`` draws an item's patience from the block's stream when it joins the
    waiting line, ``stop`` forgets it when it leaves the line any other way, and when the
    patience runs out first the block's ``renege`` is called, as a transfer step."""

    def __init__(self, block: Server | Queue, setting: Mapping[str, Any] | None) -> None:
        self.block = block
        self.sampler = None if setting is None else sampler_from_json(setting)
        # The items waiting with a patience running, by identity, with their token.
        self._running: dict[int, int] = {}
        # The items held for an offer that have not joined the line yet, by identity
        # (review of PR #386: a stall starts only these, not the whole line again).
        self._held: dict[int, Item] = {}
        self._tokens = 0
        self.reneged = 0

    def start(self, item: Item) -> None:
        if self.sampler is None or id(item) in self._running:
            return
        self._tokens += 1
        token = self._tokens
        self._running[id(item)] = token
        context = self.block.context

        def expire(_event: simpy.Event) -> None:
            if self._running.get(id(item)) == token:
                context.transfers.run(lambda: self._expire(item, token))

        context.env.timeout(self.sampler(self.block.rng)).callbacks.append(expire)

    def hold(self, item: Item) -> None:
        """``item`` waits for an offer; its patience starts if the offer is refused."""
        if self.sampler is not None:
            self._held[id(item)] = item

    def start_held(self) -> None:
        """The offer was refused: each held item joins the line."""
        held, self._held = self._held, {}
        for item in held.values():
            self.start(item)

    def stop(self, item: Item) -> None:
        if self.sampler is None:  # no patience: nothing runs (a cost on every item)
            return
        self._running.pop(id(item), None)
        self._held.pop(id(item), None)

    def _expire(self, item: Item, token: int) -> None:
        if self._running.get(id(item)) != token:
            return
        del self._running[id(item)]
        context = self.block.context
        now = context.env.now
        context.wip.add(now, -item.count())
        _give_back(_kept_units(item))
        if context.window.observes(now):
            self.reneged += 1
        self.block.renege(item)

    def rate(self) -> float:
        return self.reneged / self.block.context.window.period


def _learned(first: float, unit: int, exponent: float) -> float:
    """The time of the ``unit``-th service (from 1) whose first-unit time is ``first``, in
    Crawford's unit form, ``first`` x unit^b (spec 2 "Learning curve"; #781; the formula
    and its worked example: ``docs/research/spec-5-people-methods.md``). A time without
    end stays so, where the factor has fallen to 0."""
    return first * float(unit) ** exponent if math.isfinite(first) else first


class Server(Units):
    """Items wait in the server's own queue, then hold one unit of capacity for one service
    time; ``discipline`` ``fifo`` (default) or ``lifo`` picks the next waiting item. With
    ``queue_capacity`` the server accepts an item only while a unit is available or fewer
    than that many items wait; a finished item the next block refuses keeps its unit busy.

    With ``pool``, or ``pools`` with a number of units of each, an item that takes a unit then
    asks for the pool units; its wait and service begin when it holds them all, and it releases
    them when it moves on (spec 2 "Pool"), or with ``release_at_end`` when its service ends.
    While it waits for pool units it counts as waiting, not busy. Units of a pool in ``keep``
    stay with the item until a block with that pool in ``give_back`` lets it go, and a server
    that needs units of a pool asks only for those the item does not keep (#924).

    A ``failure`` takes one unit (``fail``): a unit that holds no item and that the crew could
    use if there is one (``_idle``), otherwise the unit of the item in service that started
    last, which is suspended with its remaining service time and resumes at the repair
    (``repair``); otherwise a unit holding a finished item, which still moves on; otherwise a
    unit whose item waits for the pool, whose service then begins only at the repair
    (spec 2 "Failure").

    With ``learning_rate`` the n-th service the server starts takes its drawn time times
    n^b (spec 2 "Learning curve"; ``_learned``).

    With ``interrupts`` a more urgent item takes the unit of the least urgent item in service
    (``_interrupt``), which waits again and goes on later with the work it has left (#1180).

    With ``types`` an item's service time follows its type, and its unit is first set up when
    it served another type before (spec 2 "Item types"; ``ServerTypes``)."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.service = sampler_from_json(settings["service"])
        rate = settings.get("learning_rate")
        # Crawford's exponent b = log2(learning rate), 0 or below (#781).
        self.learning: float | None = None if rate is None else math.log2(rate)
        self.factor = factor_from_json(self.id, settings, "service_factor")
        queue_capacity = settings.get("queue_capacity")
        self.queue_capacity: int | None = None if queue_capacity is None else int(queue_capacity)
        #: The units of each pool that an item is served with, by id and then by block.
        self.units_of = {str(name): int(units) for name, units in pool_units(settings).items()}
        self.pools: dict[ResourcePool, int] = {}
        self.keep = tuple(dict.fromkeys(settings.get("keep") or ()))
        self.keeps: tuple[ResourcePool, ...] = ()
        self.give_back = tuple(settings.get("give_back") or ())
        self.gives: tuple[ResourcePool, ...] = ()
        self.release_at_end = bool(settings.get("release_at_end", False))
        self.waiting = _Line(self.id, settings)
        # Units holding an item and not failed, and items holding a unit whose service has not
        # begun; the busy units (``utilization``) are the units of ``held`` in service or
        # holding a finished item. A failed unit is already out of ``available``, so counting
        # its item in ``held`` would keep a good unit idle (#786).
        self.held = 0
        self.reserved = 0
        self._seized = 0
        self._started = 0
        self._services = 0  # of these, without those that go on after an interruption
        self.may_interrupt = settings.get("interrupts")
        self.interrupts = self.may_interrupt is True
        self._interrupted: dict[int, _Interrupted] = {}  # by the identity of the item
        self.interruptions = 0
        # Holds in service by start order, and holds waiting for the pool by seizing order.
        self._serving: dict[int, _Hold] = {}
        self._reserving: dict[int, _Hold] = {}
        # Failed units in the order they failed; free slowed units (#356); finished holds by
        # start order.
        self._out: deque[_Down] = deque()
        self._slow_free: deque[_Slow] = deque()
        self._done: dict[int, _Hold] = {}
        self._setup_units(int(settings["capacity"]), self._capacity_rose)
        self.queue_length = TimeWeighted(self.context.window)
        self.waiting_units = TimeWeighted(self.context.window)
        self.waits = Tally(self.context.window.reached(settings.get("wait_target")))
        self.patience = _Patience(self, settings.get("patience"))
        self._setup_types(settings)

    def _setup_types(self, settings: Mapping[str, Any]) -> None:
        self.setting_up = TimeWeighted(self.context.window)
        self.types: ServerTypes | None = None
        self.by_type: TypeResults | None = None
        types = settings.get("types")
        if types is not None:
            target = self.context.window.reached(settings.get("wait_target"))
            self.types = ServerTypes(types, self.service, self.capacity)
            self.by_type = TypeResults(types, lambda: Tally(target))

    def in_use(self) -> int:
        return self.held

    def held_up(self) -> int:
        return sum(1 for down in self._out if down.hold is not None)

    def _note_waiting_units(self) -> None:
        """Records the good units whose item waits for a pool unit."""
        self.waiting_units.set(self.now, self.held - self.busy)

    def bind(self, blocks: Mapping[str, Block]) -> None:
        by_id = _pools_named((*self.units_of, *self.keep, *self.give_back), blocks)
        self.pools = {by_id[name]: units for name, units in self.units_of.items()}
        self.keeps = tuple(by_id[name] for name in self.keep)
        self.gives = tuple(by_id[name] for name in self.give_back)
        if self.interrupts:
            for pool in self.pools:
                pool.interrupting.append(self)

    def accepts(self) -> bool:
        return (
            self.queue_capacity is None
            or self.held < self.available
            or len(self.waiting) < self.queue_capacity
        )

    def waiting_items(self) -> int:
        return len(self.waiting) + self.reserved

    def load(self, ahead: int) -> tuple[float, int]:
        """0 with a free unit for the item; otherwise the items for each unit with it, and
        without a unit, no end and then the items. An item on a failed unit is left out of
        ``held``, as its unit is of ``available``."""
        items = len(self.waiting) + self.held + ahead + 1
        units = self.available
        if items <= units:
            return (0.0, 0)
        return (items / units, 0) if units > 0 else (math.inf, items)

    def _note_queue(self) -> None:
        """Records the number waiting when it has changed."""
        waiting = len(self.waiting) + self.reserved
        if waiting != self.queue_length.value:
            self.queue_length.set(self.now, waiting)

    def receive(self, item: Item) -> None:
        item.arrived = self.now
        if not self.waiting and self.held < self.available:
            self._seize(item)
            if self.interrupts and self._reserving:
                self._fill()  # it can take pool units as well
        elif self.interrupts and self._interrupt(item):
            pass  # it is served at once
        else:
            self.waiting.append(item)
            self.patience.start(item)
        self._note_queue()

    def renege(self, item: Item) -> None:
        """A waiting item whose patience ran out leaves the model."""
        self.waiting.remove(item)
        self._note_queue()
        self.space_freed()

    def _interrupt(self, item: Item) -> bool:
        """Whether ``item`` takes the unit of an item in service now, and the pool units with
        it. Not while a shift has fewer units than are in use, as one of them leaves."""
        first = self.waiting.first()
        urgency = self.waiting.priority
        if self.held != self.available or not self._serving:
            return False
        if first is not None and first is not item and urgency(first) <= urgency(item):
            return False
        needs = self._needs(item)
        hold = self._less_urgent(item, needs)
        if hold is None:
            return False
        if first is item:
            self.waiting.take()
            self.patience.stop(item)
        self._put_aside(hold)
        self._seize(item, has_pools=True)
        _hand_over(hold.taken, needs)
        return True

    def _less_urgent(self, item: Item, needs: Mapping[ResourcePool, int]) -> _Hold | None:
        """Whom ``item`` interrupts: the least urgent item in service, the one that began last,
        if it is less urgent than ``item``, has the pool units that ``item`` needs and has work
        left. Nobody where a pool's shift has fewer units than are held, as one of them leaves."""
        if any(pool.free() < 0 for pool in needs):
            return None
        urgency = self.waiting.priority
        able = [
            hold
            for hold in self._serving.values()
            if urgency(hold.item) > urgency(item)
            and all(hold.taken.get(pool, 0) >= units for pool, units in needs.items())
            and (hold.setting_up or hold.ends > self.now)
        ]
        return max(able, key=lambda each: (urgency(each.item), each.started), default=None)

    def _interrupt_for_pools(self) -> bool:
        """Whether an item that has a unit and waits for pools takes the pool units of an item
        in service now: the most urgent that can. The unit of the other is then free."""
        for hold in sorted(self._reserving.values(), key=self._turn):
            other = self._less_urgent(hold.item, hold.taken)
            if other is not None:
                self._put_aside(other)
                self.context.waiting.leave(hold)
                self._has_its_pools(hold)
                _hand_over(other.taken, hold.taken)
                for pool in hold.taken:  # those behind it may have been held up by it alone
                    pool.look_again()
                return True
        return False

    def _interrupt_any(self) -> bool:
        """Whether an item in service is interrupted now, by the most urgent that can."""
        first = self.waiting.first()
        turn = min(map(self._turn, self._reserving.values()), default=(math.inf, 0))
        if first is not None and self.waiting.priority(first) < turn[0]:
            return self._interrupt_first() or self._interrupt_for_pools()
        return self._interrupt_for_pools() or self._interrupt_first()

    def _interrupt_first(self) -> bool:
        """Whether the next item of the line takes the unit of an item in service now."""
        first = self.waiting.first()
        return first is not None and self._interrupt(first)

    def _put_aside(self, hold: _Hold) -> None:
        """The item in service waits again, and its unit is free. A set-up that was not done
        starts again with the next item that needs one."""
        del self._serving[hold.started]
        hold.timer += 1  # cancels its end
        left = hold.service if hold.setting_up else self._work_left(hold)
        before = self._interrupted.get(id(hold.item))
        rank = hold.started if before is None else before.rank
        self._interrupted[id(hold.item)] = _Interrupted(left, rank)
        self.waiting.put_back(hold.item, rank)
        if self.context.window.observes(self.now):
            self.interruptions += 1
        self.held -= 1
        self.busy -= 1
        self.busy_units.set(self.now, self.busy)
        kind = hold.kind
        if hold.setting_up:
            self.setting_up.add(self.now, -1)
            kind = hold.before
        self._free_unit(hold, kind)

    def _seize(self, item: Item, *, has_pools: bool = False) -> None:
        """The item takes a unit, then pool units when the server has a pool; it
        ``has_pools`` from the item that it interrupts."""
        # ``_idle`` is read only when a unit is slowed: it is a cost on every item
        free = self._idle() if self._slow_free else 0
        self.held += 1
        self._seized += 1
        hold = _Hold(item, self._seized)
        if self.types is not None and self.by_type is not None:
            hold.kind = self.types.of(self.by_type.name(item.attributes))
        if self._slow_free and free <= len(self._slow_free):  # no free full-speed unit
            hold.slow = self._take_slowed(hold.kind)
            hold.slow.hold = hold
            hold.speed = hold.slow.speed
            hold.before = None if hold.slow.unit is None else hold.slow.unit.kind
        elif self.types is not None:
            hold.before = self.types.take(hold.kind).kind
        if not self.pools or self._take_pools(hold, has_pools):
            hold.granted = bool(self.pools)
            self._begin(hold)
        else:
            self.reserved += 1
            self._reserving[hold.seized] = hold
            self._note_waiting_units()
            self.track()

    def _take_slowed(self, kind: ItemType | None) -> _Slow:
        """Takes a free slowed unit, for an item of ``kind`` or for a failure to stop."""
        if self.types is None:
            return self._slow_free.popleft()
        known = [
            (slow.unit.suits(kind), at) for at, slow in enumerate(self._slow_free) if slow.unit
        ]
        slow = self._slow_free[min(known)[1] if known else 0]
        self._slow_free.remove(slow)
        if slow.unit is None:  # it slowed while an item that had finished was still on it
            slow.unit = self.types.take(kind)
        return slow

    def _needs(self, item: Item) -> dict[ResourcePool, int]:
        """The pool units that ``item`` needs beyond those it keeps."""
        kept = _kept_units(item)
        return {
            pool: units - kept.get(pool, 0)
            for pool, units in self.pools.items()
            if units > kept.get(pool, 0)
        }

    def _take_pools(self, hold: _Hold, has_pools: bool) -> bool:
        """Whether the hold has now every pool unit it needs, which it gets all at once;
        otherwise it joins the line of each pool."""
        hold.taken = self._needs(hold.item)
        return has_pools or self.context.waiting.serves(self.pool_granted, hold)

    def _served(self, hold: _Hold) -> None:
        """The hold's service has ended: what its item keeps stays with it, and what it kept
        for this step to give back goes with the units taken here."""
        for pool in self.keeps:
            _keep(hold.item, pool, hold.taken.get(pool, 0))
        taken = {pool: n for pool, n in hold.taken.items() if pool not in self.keeps}
        for pool, units in _let_go(hold.item, self.gives).items():
            taken[pool] = taken.get(pool, 0) + units
        if self.release_at_end:
            _give_back(taken)
            taken = {}
        hold.granted, hold.taken = True, taken

    def pool_granted(self, hold: _Hold) -> None:
        """The pools have given ``hold`` its units; its service begins unless its server unit
        has failed meanwhile, and then begins at the repair."""
        if hold.down is not None:
            hold.granted = True
            self._pool_stuck(hold, 1)
            call = hold.down.call
            if call is not None and self.lends(hold.down, call):
                self.context.waiting.leave(call)
                call.served()
            return
        if not (self.interrupts and self._more_urgent_gets(hold)):
            self._has_its_pools(hold)
        self.look_for_urgent()  # one can have come while it waited for the pools

    def lends(self, down: _Down, call: _Call) -> bool:
        """Whether the item on the failed unit ``down`` has a person of the pool, who then does
        the repair: that one could do nothing else meanwhile, and another may never come. Not
        where the item is finished, as it can leave with its person before the repair ends."""
        hold = down.hold
        if hold is None or hold.state == "finished":
            return False
        kept, taken = _kept_units(hold.item), hold.taken if hold.granted else {}
        call.counted = all(taken.get(pool, 0) >= n for pool, n in call.taken.items())
        call.own = call.counted or all(kept.get(pool, 0) >= n for pool, n in call.taken.items())
        if call.counted:
            call.at_work(1)
        return call.own

    def _more_urgent_gets(self, hold: _Hold) -> bool:
        """Whether a more urgent item, which came while ``hold`` waited for the pools, gets in
        its place the units that it needs as well. ``hold``, whose service has not begun, then
        waits on for pools with its unit. An item that had no unit takes that of the last of
        those who have one and wait for the same."""
        alike = [each for each in self._reserving.values() if each.taken == hold.taken]
        alike.sort(key=self._turn)
        first = self.waiting.first()
        if (
            first is not None
            and self.waiting.priority(first) < self.waiting.priority(alike[0].item)
            and self.held == self.available
            and self._needs(first) == hold.taken
        ):
            self.waiting.take()
            self.patience.stop(first)
            if alike[-1] is not hold:
                self.context.waiting.replace(alike[-1], hold)
            self._back_in_line(alike[-1])
            self._seize(first, has_pools=True)
            self._note_queue()
            self._note_waiting_units()
            return True
        if alike[0] is not hold:
            self.context.waiting.replace(alike[0], hold)
            self._has_its_pools(alike[0])
            return True
        return False

    def _turn(self, hold: _Hold) -> tuple[float, int]:
        """The order of those who have a unit: the most urgent, and then the first to have it."""
        return (self.waiting.priority(hold.item), hold.seized)

    def _back_in_line(self, hold: _Hold) -> None:
        """The item has a unit and has not begun: it waits again, at the place it had."""
        del self._reserving[hold.seized]
        self.reserved -= 1
        self.held -= 1
        before = self._interrupted.get(id(hold.item))
        rank = _AFTER_INTERRUPTED + hold.seized if before is None else before.rank
        self.waiting.put_back(hold.item, rank)
        self._free_unit(hold, hold.before)

    def _has_its_pools(self, hold: _Hold) -> None:
        hold.granted = True
        del self._reserving[hold.seized]
        self.reserved -= 1
        self._note_queue()
        self._begin(hold)
        self._note_waiting_units()

    def look_for_urgent(self) -> None:
        """With ``interrupts``, what kept an urgent item from interrupting can have ended."""
        if self.interrupts:
            self.context.transfers.run(self._fill)

    def _pool_stuck(self, hold: _Hold, change: int) -> None:
        """The hold's pool units are held by an item that cannot go on, or goes on again."""
        for pool, units in hold.taken.items():
            pool.stuck(change * units)

    def _refused(self, hold: _Hold) -> None:
        """The next block has refused the hold's finished item."""
        hold.refused = True
        if hold.down is None:
            self.stuck(1)
            if hold.granted:
                self._pool_stuck(hold, 1)

    def _begin(self, hold: _Hold) -> None:
        now = self.now
        interrupted = self._interrupted.get(id(hold.item)) if self._interrupted else None
        if interrupted is None and self.context.window.observes(now):
            self.waits.observe(now - hold.item.arrived)
            if self.by_type is not None and hold.kind is not None:
                self.by_type.observe(hold.kind.name, now - hold.item.arrived)
        self.busy += 1
        self.busy_units.set(now, self.busy)
        self._started += 1
        hold.started = self._started
        hold.state = "serving"
        self._serving[hold.started] = hold
        self.track()
        work: float | Fraction = self._draw(hold) if interrupted is None else interrupted.left
        if self.types is not None and hold.kind is not None:
            setup = self.types.setup(hold.before, hold.kind, self.rng)
            if setup > 0.0:
                hold.setting_up, hold.service = True, work
                self.setting_up.add(now, 1)
                work = setup
        self._serve(hold, work)

    def _draw(self, hold: _Hold) -> float:
        """The time that the service of the hold's item takes."""
        self._services += 1
        service = self.service if hold.kind is None else hold.kind.service
        work = service(self.rng)
        if self.factor is not None:
            work = multiplied(work, self.factor(hold.item.attributes))
        if self.learning is not None:
            work = _learned(work, self._services, self.learning)
        return work

    def _serve(self, hold: _Hold, work: float | Fraction) -> None:
        """Serves ``work`` seconds of full-speed service on the hold's unit. At full speed
        with float work, as before #356; otherwise the end is computed exactly and rounded
        once, so a subnormal work is not lost (review of PR #390), and at a speed so slow
        that the end is beyond the floats, no end is scheduled until the speed changes."""
        now = self.now
        hold.work, hold.since = work, now
        if hold.speed == 1.0 and isinstance(work, float) and now + work < math.inf:
            hold.ends, duration = now + work, work  # as before #356, at its cost per item
        else:
            hold.ends = _HoldTime.end(now, work, hold.speed)
            if not math.isfinite(hold.ends):
                hold.timer += 1  # cancels any end already scheduled
                return
            duration = delay_until(now, hold.ends)  # fires at the exact end
        hold.timer += 1
        timer = hold.timer

        def done(_event: simpy.Event) -> None:
            if hold.timer == timer:  # not suspended since
                self._end(hold)

        self.context.env.timeout(duration).callbacks.append(done)

    def _end(self, hold: _Hold) -> None:
        if hold.setting_up:  # its unit is ready: the service follows at once
            hold.setting_up = False
            self.setting_up.add(self.now, -1)
            self._serve(hold, hold.service)
            return
        # The item leaves before its unit is released (spec 2 "Blocking"); a refused item
        # keeps the unit until it moves.
        del self._serving[hold.started]
        hold.state = "finished"
        if self._interrupted:
            self._interrupted.pop(id(hold.item), None)
        if self.keeps or self.gives or self.release_at_end:
            self._served(hold)
        if self.has_failure:  # only ``fail`` reads it; kept off the path of every item
            self._done[hold.started] = hold
        self.send(
            hold.item,
            self.target("out"),
            lambda: self._release(hold),
            lambda: self._refused(hold),
        )

    def _release(self, hold: _Hold) -> None:
        if hold.granted and (hold.refused or hold.down is not None):
            self._pool_stuck(hold, -1)
        if hold.down is not None:  # its unit is out of service until the repair, now empty
            hold.down.hold = None
        else:
            if hold.refused:
                self.stuck(-1)
            if self.has_failure:
                del self._done[hold.started]
            self.held -= 1
            self.busy -= 1
            self.busy_units.set(self.now, self.busy)
        self._free_unit(hold, hold.kind)
        _give_back(hold.taken)
        self.track()
        self._fill()
        self.space_freed()

    def _free_unit(self, hold: _Hold, kind: ItemType | None) -> None:
        """The hold's unit is free again, set up for ``kind``, or None if it served nothing."""
        unit = None if self.types is None else self.types.served(kind)
        slow = hold.slow
        if slow is not None:  # the slowed unit is free again, or stopped while free
            slow.hold, slow.unit = None, unit
        if hold.down is not None:
            hold.down.slow, hold.down.unit = slow, unit
            if slow is not None:
                slow.down = hold.down
        elif slow is not None:
            self._slow_free.append(slow)
        elif self.types is not None and unit is not None:
            self.types.give(unit)

    def _fill(self) -> None:
        """Waiting items take units while units are available, and then those of less urgent
        items in service, with ``interrupts``."""
        self._fill_free_units()
        # bound: each turn serves a more urgent item in place of a less urgent one
        while self.interrupts and self._interrupt_any():
            self._fill_free_units()
            self._note_queue()

    def _fill_free_units(self) -> None:
        while self.waiting and self.held < self.available:
            item = self.waiting.take()
            self.patience.stop(item)
            self._seize(item)
            self._note_queue()

    def _capacity_rose(self) -> None:
        self._fill()
        self.space_freed()

    def _idle(self) -> int:
        """The units holding no item that a failure may take or slow: every unit that works
        when the crew moves between them, else those the crew on shift has left (#809). A
        stopped block has them too."""
        crew = self.capacity if self.crew_moves else min(self.scheduled, self.capacity)
        return crew - self.failed - self.held

    def fail(self) -> _Down:
        """One unit fails now (spec 2 "Failure"); ``repair`` takes it back."""
        idle = self._idle()
        self.failed += 1
        down = _Down()
        if idle > 0:  # a free unit fails: a slowed one only if none is at full speed
            self._stop_free(down, slowed=idle <= len(self._slow_free))
        elif self._serving:  # no unit is free
            hold = self._serving.pop(max(self._serving))
            hold.timer += 1  # cancels its end
            hold.remaining = self._work_left(hold)
            hold.state = "suspended"
            self._break(hold, down)
        elif self._done:  # the unit holds a finished item, which still moves on
            self._break(self._done.pop(max(self._done)), down)
        elif self._reserving:
            self._break(self._reserving.pop(max(self._reserving)), down)
        elif self.types is not None:  # one that the crew on shift has left
            self._stop_free(down, slowed=not self.types.has_free())
        self._out.append(down)
        self.track_failures()
        self.look_for_urgent()  # fewer units are in use than a shift may have had too many
        return down

    def _stop_free(self, down: _Down, *, slowed: bool) -> None:
        """The failed unit ``down`` is a free one, and one of the ``slowed`` or not."""
        if slowed:
            down.slow = self._take_slowed(None)
            down.slow.down = down
        elif self.types is not None:
            down.unit = self.types.take(None)

    def _break(self, hold: _Hold, down: _Down) -> None:
        """The hold's unit is the failed one: neither counts among the units in use, so the
        other units go on taking items (#786)."""
        hold.down, down.hold = down, hold
        self.held -= 1
        if hold.state != "reserved":
            self.busy -= 1
            self.busy_units.set(self.now, self.busy)
        if hold.setting_up:
            self.setting_up.add(self.now, -1)
        self._stuck_as_broken(hold, 1)

    def _stuck_as_broken(self, hold: _Hold, change: int) -> None:
        """The hold's unit is down (``change`` 1) or good again (-1): it is then not blocked
        itself, and holds up the pool unit it has."""
        if hold.refused:
            self.stuck(-change)
        elif hold.granted:
            self._pool_stuck(hold, change)
        self._note_waiting_units()

    def _mend(self, hold: _Hold) -> None:
        """The hold's unit is repaired, and counts among the units in use again."""
        hold.down = None
        self.held += 1
        if hold.state != "reserved":
            self.busy += 1
            self.busy_units.set(self.now, self.busy)
        if hold.setting_up:
            self.setting_up.add(self.now, 1)
        self._stuck_as_broken(hold, -1)

    def repair(self, down: _Down | None = None) -> None:
        """The failed unit ``down`` is repaired now and the item it held goes on; without
        ``down``, the one that failed first of those with an item, and then of the others."""
        before = self.available
        self.failed -= 1
        if down is None:
            down = next((each for each in self._out if each.hold is not None), self._out[0])
        self._out.remove(down)
        slow = down.slow
        if down.hold is not None:
            self._mend(down.hold)
            self._goes_on(down.hold)
        elif slow is not None:  # a slowed unit stopped while free: slowed again
            slow.down = None
            if self.types is not None and slow.unit is not None:
                slow.unit = self.types.repaired(slow.unit)
            self._slow_free.append(slow)
        elif self.types is not None and down.unit is not None:
            self.types.give(self.types.repaired(down.unit))
        self.track_failures()
        if self.available > before:
            self.context.transfers.run(self._capacity_rose)
        else:  # one on the repaired unit can take the pool units of a less urgent item
            self.look_for_urgent()

    def _goes_on(self, hold: _Hold) -> None:
        """The hold's unit works again."""
        if hold.state == "suspended":
            hold.state = "serving"
            self._serving[hold.started] = hold
            self._serve(hold, hold.remaining)
        elif hold.state == "finished":
            self._done[hold.started] = hold
        elif hold.granted:  # it got its pool unit while its server unit was failed
            self.reserved -= 1
            self._note_queue()
            self._begin(hold)
            self._note_waiting_units()
        else:
            self._reserving[hold.seized] = hold

    def _slowed_and_failed(self) -> int:
        """Units a failure with ``speed`` slowed that another failure has also stopped,
        from each unit's own state, not from free capacity (reviews of PR #390)."""
        return sum(
            1
            for down in self._out
            if (down.slow if down.hold is None else down.hold.slow) is not None
        )

    def degrade(self, speed: float) -> _Slow:
        """A unit slows to ``speed`` now (#356; judge decision on #359): a free full-speed
        unit if there is one, otherwise the full-speed unit of the item in service that
        started last, whose remaining work goes on at the new speed, otherwise that of the
        item waiting for a pool that seized last; nothing is suspended."""
        slow = _Slow(speed)
        self.degraded += 1
        fast = [hold for hold in self._serving.values() if hold.slow is None]
        # Then the unit of the item waiting for a pool that seized last, whose service
        # begins slowed (review of PR #390).
        waiting = [hold for hold in self._reserving.values() if hold.slow is None]
        is_free = self._idle() > len(self._slow_free)
        if is_free or not (fast or waiting):
            if is_free and self.types is not None:
                slow.unit = self.types.take(None)
            self._slow_free.append(slow)
        else:
            hold = (
                max(fast, key=lambda each: each.started)
                if fast
                else max(waiting, key=lambda each: each.seized)
            )
            hold.slow, slow.hold = slow, hold
            self._rescale(hold, speed)
        self.track_failures()
        return slow

    def restore(self, slow: _Slow) -> None:
        """The slowed unit works at full speed again."""
        before = self.available
        self.degraded -= 1
        if slow.down is not None:  # still failed, now at full speed
            slow.down.slow, slow.down.unit = None, slow.unit
            slow.down = None
        elif slow.hold is None:
            self._slow_free.remove(slow)
            if self.types is not None and slow.unit is not None:
                self.types.give(slow.unit)
        else:
            hold, slow.hold = slow.hold, None
            hold.slow = None
            self._rescale(hold, 1.0)
        self.track_failures()
        if self.available > before:  # the block was stopped (#809)
            self.context.transfers.run(self._capacity_rose)

    def _rescale(self, hold: _Hold, speed: float) -> None:
        """The hold's unit works at ``speed`` from now; its service in progress keeps its
        remaining work."""
        if hold.state == "serving":
            work = self._work_left(hold)
            hold.speed = speed
            self._serve(hold, work)
        else:
            hold.speed = speed

    def _work_left(self, hold: _Hold) -> float | Fraction:
        """The full-speed work a hold in service has left now: its time to its end at full
        speed with float work, as before #356; otherwise, exactly, its work less what its
        rate has done since (review of PR #390)."""
        return _HoldTime.left(hold, self.now)

    def metrics(self) -> dict[str, float]:
        return {
            **self.waits.metrics("wait"),
            "utilization": self.utilization(),
            "utilization.working": self.working_utilization(),
            "availability": self.up.mean() if self.has_failure else 1.0,
            "scheduled_fraction": (
                self.scheduled_units.integral() / (self.capacity * self.context.window.period)
                if self.has_schedule
                else 1.0
            ),
            "queue_length.mean": self.queue_length.mean(),
            "queue_length.max": self.queue_length.maximum(),
            "reneged": self.patience.rate(),
            **self._interruptions(),
            **self.shares(
                self.waiting_units.integral(),
                None if self.by_type is None else self.setting_up.integral(),
            ),
            **({} if self.by_type is None else self.by_type.metrics("wait")),
        }

    def _interruptions(self) -> dict[str, float]:
        """Spec 2 ``<server>.interrupted``, where the setting is given."""
        if self.may_interrupt is None:
            return {}
        return {"interrupted": self.interruptions / self.context.window.period}

    def levels(self) -> dict[str, float]:
        # Units holding a refused item are busy (spec 2 "Blocking").
        return {
            "queue_length": float(len(self.waiting) + self.reserved),
            "utilization": self.utilization_level(),
        }


class Delay(Block):
    """Holds each item for a time drawn when it arrives; no queue and no capacity limit, so
    it always accepts. An item the next block refuses stays until space frees there. With
    ``give_back`` the item lets go of the units of those pools that it has kept as it moves on
    (#924)."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.time = sampler_from_json(settings["time"])
        self.factor = factor_from_json(self.id, settings, "time_factor")
        self.give_back = tuple(settings.get("give_back") or ())
        self.gives: tuple[ResourcePool, ...] = ()

    def bind(self, blocks: Mapping[str, Block]) -> None:
        self.gives = tuple(_pools_named(self.give_back, blocks).values())

    def receive(self, item: Item) -> None:
        time = self.time(self.rng)
        if self.factor is not None:
            time = multiplied(time, self.factor(item.attributes))
        done = self.context.env.timeout(time)
        if self.gives:
            done.callbacks.append(lambda _event: self._move_on(item))
        else:
            done.callbacks.append(lambda _event: self.send(item, self.target("out"), _nothing))

    def _move_on(self, item: Item) -> None:
        given = _let_go(item, self.gives)
        waits: list[bool] = []

        def stuck(change: int) -> None:
            for pool, units in given.items():
                pool.stuck(change * units)

        def refused() -> None:
            waits.append(True)
            stuck(1)

        def moved() -> None:
            if waits:
                stuck(-1)
            _give_back(given)

        self.send(item, self.target("out"), moved, refused)


class _PassThrough(Block):
    """A block that items only pass through, such as an ``assign``: it has room when the block
    after it has, so that putting one on a connection changes no wait and no route (#1172).

    ``bind`` finds the ``beyond``: the first block after it of another kind. An item that this
    block takes is handed on at once, so ``accepts`` is read against what ``beyond`` holds, and
    the moves it refuses wait in ``beyond``'s own ``blocked`` line. Where such blocks lead round
    to each other there is none, and an item goes round until the run is stopped ("Zero-time
    loops")."""

    outputs = ("out",)
    beyond: Block | None = None
    #: This block and those of its kind that follow, as far as ``beyond``.
    passing: tuple[_PassThrough, ...] = ()

    def bind(self, blocks: Mapping[str, Block]) -> None:
        passing: dict[_PassThrough, None] = {}
        target: Block = self
        while isinstance(target, _PassThrough):  # bound: the blocks of a model
            if target in passing:
                return
            passing[target] = None
            target = target.target("out")
        self.beyond, self.passing = target, tuple(passing)
        self.blocked = target.blocked

    @property
    def coming(self) -> int:
        """Those on their way to ``beyond``, whichever way they come."""
        return self._coming if self.beyond is None else self.beyond.coming

    @coming.setter
    def coming(self, items: int) -> None:
        if self.beyond is None:
            self._coming = items
        else:
            self.beyond.coming = items

    def accepts(self) -> bool:
        return self.beyond is None or self.beyond.accepts()

    def waiting_items(self) -> int:
        return 0 if self.beyond is None else self.beyond.waiting_items()

    def receive(self, item: Item) -> None:
        if self.beyond is None:
            self.note(item)
            self.send(item, self.target("out"), _nothing)
            return
        for block in self.passing:
            block.note(item)
        self.beyond.receive(item)

    def note(self, item: Item) -> None:
        """What the block does to an item that passes."""
        raise NotImplementedError


class Assign(_PassThrough):
    """Gives each item attributes calculated from those it has, in the order written, so that
    one can use those before it (spec 2 "Item expressions"; #1168); it takes no time. Each item
    of a batch is given its own; the batch reads its first item's, which it shares."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.given = [
            (name, calculation_from_json(self.id, ("set", name), written))
            for name, written in settings["set"].items()
        ]

    def note(self, item: Item) -> None:
        for unit in item.singles():
            for name, value in self.given:
                unit.attributes[name] = value(unit.attributes)


class Measure(_PassThrough):
    """Counts the units that pass and measures each (spec 2 "Measures"; #1172): an expression
    on it, and the time since it last came to the ``measure`` that ``since`` names, which may be
    this one. A unit that never came there has no such time. It takes no time, and a batch is
    measured once, by its first item."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.count = 0
        self.value: Callable[[Mapping[str, float]], float] | None = None
        if "value" in settings:
            self.value = calculation_from_json(self.id, ("value",), settings["value"])
        self.values = Values()
        self.since: str | None = settings.get("since")
        self.times = Tally(self.context.window.reached(settings.get("time_target")))

    def note(self, item: Item) -> None:
        now = self.now
        value = None if self.value is None else self.value(item.attributes)
        if self.context.window.observes(now):
            self.count += 1
            if value is not None:
                self.values.observe(value)
            if self.since in item.passed:
                self.times.observe(now - item.passed[self.since])
        for unit in item.singles():
            unit.passed[self.id] = now

    def metrics(self) -> dict[str, float]:
        metrics = {
            "passed": float(self.count),
            "rate": self.count / self.context.window.period,
        }
        if self.value is not None:
            metrics |= self.values.metrics("value")
        if self.since is not None:
            metrics |= self.times.metrics("time")
        return metrics


#: The disciplines of spec 2 "Discipline".
DISCIPLINES = ("fifo", "lifo")


#: The ``on_full`` words of a ``queue`` (spec 2 "Block reference").
ON_FULL = ("block", "discard")


#: The branch rules of spec 2 "Branch rules".
BRANCH_RULES = ("probability", "least_busy", "shortest_queue", "attribute", "condition")


class Branch(Block):
    """Sends each item down one route, chosen when the item arrives (spec 2 "Branch
    rules"); one output port per route. It always accepts; an item its route's block
    refuses waits at the branch until space frees there."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.routes = tuple(str(route) for route in settings["routes"])
        self.rule = str(settings["rule"])
        if self.rule not in BRANCH_RULES:
            raise ValueError(f"'{self.id}' has rule {self.rule!r}")
        weights = [float((settings.get("weights") or {}).get(route, 0.0)) for route in self.routes]
        # Running sums of the weights in route order; the other rules ignore them. The
        # weights are divided by the largest first, which keeps every ratio, so that the
        # sum of valid finite weights (two of 1e308) cannot overflow to infinity.
        largest = max(weights)
        # ``attribute`` (#358): the attribute read, and each route's value, in route order.
        self.attribute = str(settings.get("attribute", ""))
        matches = settings.get("matches") or {}
        self._matches = [
            (route, float(matches[route])) for route in self.routes if route in matches
        ]
        # ``condition`` (#1168): each route's condition, in route order.
        conditions = settings.get("conditions") or {}
        self._conditions = [
            (route, condition_from_json(self.id, ("conditions", route), conditions[route]))
            for route in self.routes
            if self.rule == "condition" and route in conditions
        ]
        self._sums: list[float] = []
        total = 0.0
        for weight in weights:
            total += weight / largest if largest > 0.0 else 0.0
            self._sums.append(total)

    def ports(self) -> tuple[str, ...]:
        return self.routes

    def receive(self, item: Item) -> None:
        if self.rule == "attribute":
            route = self._by_attribute(item)
        elif self.rule == "condition":
            route = self._by_condition(item)
        elif self.rule == "least_busy":
            route = self._least_busy()
        else:
            route = self._by_weight() if self.rule == "probability" else self._shortest()
        self.send(item, self.target(route), _nothing, counted=self.rule == "least_busy")

    def _by_weight(self) -> str:
        """One draw u in [0, 1): the first route whose running sum of weights exceeds u
        times the total. A float u below 1 times a positive total stays below the total,
        so when no earlier route qualifies the last does, and its weight is above 0."""
        point = self.rng.random() * self._sums[-1]
        for route, running in zip(self.routes[:-1], self._sums[:-1], strict=True):
            if point < running:
                return route
        return self.routes[-1]

    def _by_attribute(self, item: Item) -> str:
        """The first route whose value equals the item's attribute; else the last route."""
        value = attribute_of(item, self.attribute)
        return next((route for route, match in self._matches if match == value), self.routes[-1])

    def _by_condition(self, item: Item) -> str:
        """The first route whose condition holds for the item; else the last route."""
        holding = (route for route, holds in self._conditions if holds(item.attributes))
        return next(holding, self.routes[-1])

    def _shortest(self) -> str:
        """The route whose next block has the fewest waiting items; the earliest on a tie."""
        return min(self.routes, key=lambda route: self.target(route).waiting_items())

    def _least_busy(self) -> str:
        """The first route on which the item would not wait; otherwise the one with the fewest
        items for each unit, the earliest on a tie (#827)."""
        return min(self.routes, key=self._load)

    def _load(self, route: str) -> tuple[float, int]:
        """The ``load`` of the first block on ``route`` that is no ``queue`` and that items do
        not only pass through, with every item on its way there: in the queues before it,
        refused by a full one, or sent at this instant and not yet there."""
        target = self.target(route)
        ahead = 0
        passed: set[str] = set()
        while isinstance(target, Queue | _PassThrough) and target.id not in passed:
            passed.add(target.id)
            if isinstance(target, Queue):  # a block passed through has ``beyond``'s counts
                ahead += target.coming + len(target.blocked) + target.held_back()
            target = target.target("out")
        return target.load(ahead + target.coming + len(target.blocked))


class Queue(Block):
    """A standalone buffer of ``capacity`` units. An item moves on as soon as the next block
    accepts it, so one passing straight through waits 0 s and is never counted as waiting;
    the others wait, and ``discipline`` ``fifo`` (default) or ``lifo`` picks the one that
    moves when space frees. When full, ``on_full`` ``block`` (default) refuses an item, and
    ``discard`` takes it and throws it away, counted in ``discarded``.

    Every onward move is a step of the replication's ``Transfers``, and ``accepts`` only
    reads the queue, so no call nests one level per block. A queue full only because its
    offer to the next block is still due at this instant decides about an arriving item
    after that offer: a blocking queue refuses it, and it moves in at the same instant when
    the offer frees space (spec 2 "Blocking"); a discarding queue holds it until then
    (``_arrivals``) and discards it only if the queue is still full with its offer refused.

    ``queue_length`` records the units that could not move on at once: it rises only while
    the queue's offer waits in the next block's ``blocked`` line, so after every instant it
    equals the number of units held."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.capacity = int(settings["capacity"])
        on_full = settings.get("on_full", "block")
        if on_full not in ON_FULL:
            raise ValueError(f"'{self.id}' has on_full {on_full!r}")
        self.discards = on_full == "discard"
        self.waiting = _Line(self.id, settings)
        # Items that reached a discarding queue while it was full with its offer still due,
        # oldest first, waiting for that offer before the queue decides about them.
        self._arrivals: deque[Item] = deque()
        # An offer to the next block is due among the transfers (``pending``); the queue's
        # step waits in the next block's ``blocked`` line (``stalled``); a decision about
        # ``_arrivals`` is due among the transfers (``deciding``).
        self._pending = False
        self._stalled = False
        self._deciding = False
        self.queue_length = TimeWeighted(self.context.window)
        self.waits = Tally(self.context.window.reached(settings.get("wait_target")))
        self.discarded = 0
        self.patience = _Patience(self, settings.get("patience"))

    def accepts(self) -> bool:
        return self.discards or len(self.waiting) < self.capacity

    def renege(self, item: Item) -> None:
        """A held item whose patience ran out leaves the model; the queue has room again."""
        self.waiting.remove(item)
        self.queue_length.set(self.now, len(self.waiting))
        self.space_freed()

    def waiting_items(self) -> int:
        return len(self.waiting) + len(self._arrivals)

    def held_back(self) -> int:
        """The items here that are not in the next block's ``blocked`` line, where the queue
        has one place for all it holds."""
        return self.waiting_items() - self._stalled

    def load(self, ahead: int) -> tuple[float, int]:
        """Read only where queues lead round to each other (``Branch._load``)."""
        return (float(ahead + 1), 0)

    def receive(self, item: Item) -> None:
        item.arrived = self.now
        if self._arrivals:
            self._arrivals.append(item)  # behind the items not yet decided about
        elif len(self.waiting) < self.capacity:
            self._enter(item)
        elif self._stalled:
            assert self.discards  # a blocking queue refuses when full (``accepts``)
            self._discard(item)
        else:
            # Full, but the offer to the next block has not been tried yet; a blocking
            # queue refuses here (``accepts``).
            assert self.discards
            self._arrivals.append(item)
            self._decide_later()

    def _enter(self, item: Item) -> None:
        self.waiting.append(item)
        if self._stalled:
            self.queue_length.set(self.now, len(self.waiting))
            self.patience.start(item)
            return
        self.patience.hold(item)
        if not self._pending:
            self._pending = True
            self.context.transfers.run(self._offer)

    def _discard(self, item: Item) -> None:
        now = self.now
        self.context.wip.add(now, -item.count())
        _give_back(_kept_units(item))
        if self.context.window.observes(now):
            self.discarded += 1

    def _decide_later(self) -> None:
        if not self._deciding:
            self._deciding = True
            self.context.transfers.run(self._decide)

    def _decide(self) -> None:
        """After the offer that was due: each held item enters while there is room; with the
        queue full and its offer refused it is discarded; with an offer due again it waits
        for that one."""
        self._deciding = False
        while self._arrivals:
            if len(self.waiting) < self.capacity:
                self._enter(self._arrivals.popleft())
            elif self._stalled:
                self._discard(self._arrivals.popleft())
            else:
                assert self._pending  # held units always have a step due to move them
                self._decide_later()
                return

    def _offer(self) -> None:
        """Moves on the units held now while the next block accepts them; when it refuses,
        waits in its ``blocked`` line. A unit arriving meanwhile (a queue that feeds itself)
        gets an offer of its own, so an endless zero-time loop still reaches
        ``should_stop``."""
        self._pending = False
        target = self.target("out")
        for _ in range(len(self.waiting)):
            if self._stalled:
                break
            if target.accepts():
                self._take()
            else:
                self._stalled = True
                self.queue_length.set(self.now, len(self.waiting))
                self.patience.start_held()  # these wait: they join the line (#353)
                target.blocked.append(self._pull)

    def _pull(self) -> None:
        """The step in the next block's ``blocked`` line: space has freed there."""
        self._stalled = False
        if not self.waiting:  # every held item reneged meanwhile
            return
        self._take()
        if self.waiting and not self._pending:
            self._pending = True
            self.context.transfers.run(self._offer)

    def _take(self) -> None:
        """Moves the unit the discipline picks to the next block, which accepts it now."""
        now = self.now
        item = self.waiting.take()
        self.patience.stop(item)
        self.queue_length.set(now, min(self.queue_length.value, len(self.waiting)))
        if self.context.window.observes(now):
            self.waits.observe(now - item.arrived)
        self.target("out").receive(item)
        self.context.transfers.run(self.space_freed)

    def metrics(self) -> dict[str, float]:
        return {
            "queue_length.mean": self.queue_length.mean(),
            "queue_length.max": self.queue_length.maximum(),
            **self.waits.metrics("wait"),
            "discarded": self.discarded / self.context.window.period,
            "reneged": self.patience.rate(),
        }

    def levels(self) -> dict[str, float]:
        return {"queue_length": self.queue_length.value}


class _Inlet(Block):
    """One input of an ``assemble``: it always accepts and passes each item on with its
    port; it counts 0 waiting items for ``shortest_queue`` (judge decision on #359)."""

    def __init__(self, owner: Assemble, port: str) -> None:
        super().__init__(f"{owner.id}.{port}", {}, owner.context, owner.rng)
        self.owner = owner
        self.port = port

    def receive(self, item: Item) -> None:
        self.owner.take(self.port, item)


class Assemble(Block):
    """Takes ``parts[port]`` items from each input port and makes one item of them (spec 2
    "Assembly"; #354, D11; judge decision on #359): a batch holding the parts, by port name
    (code point) and then in arrival order, created at the earliest part's creation time.
    Parts wait first in, first out per input, and the inputs always accept; an assembled
    item the next block refuses waits for space there, as a formed batch does."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.parts = {str(port): int(count) for port, count in settings["parts"].items()}
        self.held: dict[str, deque[Item]] = {port: deque() for port in self.parts}
        self._inlets: dict[str, _Inlet] = {}

    def inlet(self, port: str) -> Block:
        if port not in self.parts:
            raise ValueError(f"'{self.id}' has no input port '{port}'")
        if port not in self._inlets:
            self._inlets[port] = _Inlet(self, port)
        return self._inlets[port]

    def take(self, port: str, item: Item) -> None:
        item.arrived = self.now
        self.held[port].append(item)
        if all(len(self.held[name]) >= count for name, count in self.parts.items()):
            self._assemble()

    def _assemble(self) -> None:
        parts: list[Item] = []
        for port in sorted(self.parts):
            line = self.held[port]
            parts += [line.popleft() for _ in range(self.parts[port])]
        made = Item(
            created=min(part.created for part in parts),
            arrived=self.now,
            contents=tuple(parts),
            attributes=parts[0].attributes,
            passed=parts[0].passed,
        )
        self.send(made, self.target("out"), _nothing)


class Batch(Block):
    """Collects ``size`` units and releases them as one batch, created when its first unit
    was. With ``timeout``, a batch still collecting when that time has passed since its
    first unit arrived is released as it is. It always accepts: a formed batch the next
    block refuses waits for space there while the next batch collects. Each unit's wait
    runs from its arrival to the moment its batch moves on."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.size = int(settings["size"])
        timeout = settings.get("timeout")
        self.timeout: float | None = None if timeout is None else float(timeout)
        self.collecting: list[Item] = []
        # Batches formed so far: a timeout releases only the batch it was started for.
        self._formed = 0
        self.waits = Tally()

    def receive(self, item: Item) -> None:
        item.arrived = self.now
        self.collecting.append(item)
        if len(self.collecting) == 1 and self.timeout is not None:
            batch = self._formed
            timer = self.context.env.timeout(self.timeout)
            timer.callbacks.append(lambda _event: self._expire(batch))
        if len(self.collecting) >= self.size:
            self._release()

    def _expire(self, batch: int) -> None:
        if batch == self._formed:  # still collecting, so it holds at least its first unit
            self._release()

    def _release(self) -> None:
        parts = tuple(self.collecting)
        arrivals = [part.arrived for part in parts]
        self.collecting = []
        self._formed += 1
        unit = Item(
            created=parts[0].created,
            arrived=self.now,
            contents=parts,
            attributes=parts[0].attributes,
            passed=parts[0].passed,
        )

        def moved() -> None:
            now = self.now
            if self.context.window.observes(now):
                for arrived in arrivals:
                    self.waits.observe(now - arrived)

        self.send(unit, self.target("out"), moved)

    def metrics(self) -> dict[str, float]:
        return self.waits.metrics("wait")


class Unbatch(Block):
    """Splits whatever it receives into the units it holds, one level of batching, and
    sends them on in order; a single item passes through. It always accepts; units the next
    block refuses wait here, in order, until space frees there."""

    outputs = ("out",)

    def receive(self, item: Item) -> None:
        target = self.target("out")
        for part in item.contents or (item,):
            self.send(part, target, _nothing)


class Store(Block):
    """Stock of one kind, drawn one unit per item (spec 2 "Block reference" and "Store").

    Each item arriving takes one unit of stock and is sent on at once; an item the next
    block refuses keeps its unit and waits in that block's ``blocked`` line. An item that
    finds the stock at zero is a stock-out, counted when it arrives, and waits, first in
    first out, for a delivery. The store reviews its inventory position, the textbook one
    (stock on hand plus on order minus the items waiting for stock; #72, owner decision
    D12), at time 0 (``start``) and at every demand, whether the item takes a unit or
    waits: when the position is at or below ``reorder_point``, it places one order of
    ``order_quantity``, drawing its lead time from the store's own stream then; several
    orders may be outstanding. A delivery leaves the position as it was (units come off
    order, and each waiting item it serves takes one of them), so it reviews nothing. It
    always accepts.

    A delivery runs as one ``Transfers`` step: it adds the units and withdraws one for each
    waiting item it can serve, in order, and their moves on are later steps, so no call
    nests one level per block downstream."""

    outputs = ("out",)

    def configure(self, settings: Mapping[str, Any]) -> None:
        # The policy (#355): with ``order_up_to`` S an order lifts the position to S, and the
        # reorder point is S - 1 unless given; otherwise an order is ``order_quantity``, or
        # with ``multiples`` the least multiple of it that lifts the position above the
        # point. With ``review_period`` the store reviews at its multiples, not at demands.
        level = settings.get("order_up_to")
        self.order_up_to = None if level is None else int(level)
        point = settings.get("reorder_point")
        self.reorder_point = int(point) if point is not None else int(settings["order_up_to"]) - 1
        self.order_quantity = int(settings.get("order_quantity", 0))
        self.multiples = bool(settings.get("multiples", False))
        period = settings.get("review_period")
        self.review_period = None if period is None else float(period)
        self.lead_time = sampler_from_json(settings["lead_time"])
        self.on_hand = int(settings["initial"])
        self.on_order = 0
        # Items waiting for stock, oldest first.
        self.waiting: deque[Item] = deque()
        self.stock = TimeWeighted(self.context.window, float(self.on_hand))
        # The items waiting for stock, over time (#255).
        self.queue_length = TimeWeighted(self.context.window)
        self.stockouts = 0
        self.orders = 0

    def start(self) -> None:
        if self.review_period is None:
            self._review()
        else:
            self.context.env.process(self._reviews(self.review_period))

    def _reviews(self, period: float) -> Generator[simpy.Event, Any, None]:
        """Reviews at 0 and at each multiple of ``period``, timed from 0 so no error adds
        up (``clock.delay_until``)."""
        env = self.context.env
        count = 0
        while True:  # bound: none; SimPy stops it at the run's end
            self._review()
            count += 1
            yield env.timeout(delay_until(env.now, count * period))

    def waiting_items(self) -> int:
        return len(self.waiting)

    def load(self, ahead: int) -> tuple[float, int]:
        """0 with a unit in stock for the item; otherwise the items without one."""
        return (float(max(0, self.waiting_items() + ahead + 1 - self.on_hand)), 0)

    def receive(self, item: Item) -> None:
        item.arrived = self.now
        if self.on_hand > 0:
            self._take_unit()
            self._demanded()
            self.send(item, self.target("out"), _nothing)
        else:
            if self.context.window.observes(self.now):
                self.stockouts += 1
            self.waiting.append(item)
            self.queue_length.set(self.now, len(self.waiting))
            self._demanded()

    def _demanded(self) -> None:
        """A demand reviews the position under continuous review only."""
        if self.review_period is None:
            self._review()

    def _take_unit(self) -> None:
        self.on_hand -= 1
        self.stock.set(self.now, self.on_hand)

    def position(self) -> int:
        """The inventory position: on hand plus on order minus the items waiting for stock
        (#72)."""
        return self.on_hand + self.on_order - len(self.waiting)

    def _review(self) -> None:
        position = self.position()
        if position > self.reorder_point:
            return
        amount = self._amount(position)
        self.on_order += amount
        if self.context.window.observes(self.now):
            self.orders += 1
        delivery = self.context.env.timeout(self.lead_time(self.rng))
        delivery.callbacks.append(
            lambda _event: self.context.transfers.run(lambda: self._deliver(amount))
        )

    def _amount(self, position: int) -> int:
        """The units one order brings, at a position at or below the reorder point."""
        if self.order_up_to is not None:
            return self.order_up_to - position
        if self.multiples:
            return (
                (self.reorder_point - position) // self.order_quantity + 1
            ) * self.order_quantity
        return self.order_quantity

    def _deliver(self, amount: int) -> None:
        self.on_order -= amount
        self.on_hand += amount
        self.stock.set(self.now, self.on_hand)
        while self.waiting and self.on_hand > 0:
            item = self.waiting.popleft()
            self.queue_length.set(self.now, len(self.waiting))
            self._take_unit()
            self.send(item, self.target("out"), _nothing)

    def metrics(self) -> dict[str, float]:
        return {
            "stock.mean": self.stock.mean(),
            "stockouts": float(self.stockouts),
            "orders": self.orders / self.context.window.period,
            "queue_length.mean": self.queue_length.mean(),
            "queue_length.max": self.queue_length.maximum(),
        }

    def levels(self) -> dict[str, float]:
        return {"stock": float(self.on_hand), "queue_length": float(len(self.waiting))}


#: The most units one binomial draw takes: numpy's generator counts in 64-bit integers.
MOST_DRAWN = 2**63 - 1


class _Absence:
    """A pool's ``absenteeism`` (spec 2 "Absenteeism"; #782): each unit of a shift is absent
    for all of it with ``probability``, independently, so the number absent is one binomial
    draw at the shift's start; ``shift`` is the shifts' length in a pool no schedule
    targets."""

    def __init__(self, setting: Mapping[str, Any], rng: numpy.random.Generator) -> None:
        self.probability = float(setting["probability"])
        self.shift = float(setting.get("shift", DEFAULT_PERIOD_S))
        self._rng = rng

    def present(self, units: int) -> int:
        """How many of a shift's ``units`` are there; a shift without units draws nothing. A
        shift beyond ``MOST_DRAWN`` units, which a model may hold, is drawn at that size and
        scaled."""
        if units == 0:
            return 0
        drawn = min(units, MOST_DRAWN)
        absent = int(self._rng.binomial(drawn, self.probability))
        return units - (absent if drawn == units else absent * units // drawn)


#: The units of each pool that an item asks for.
_Asked = tuple[tuple["ResourcePool", int], ...]


#: Who waits for pools: its turn, itself and what is called with it when it has its units.
_Waits = tuple[tuple[bool, int], _Asks, Callable[[Any], None]]


def _when(waits: _Waits) -> tuple[bool, int]:
    return waits[0]


def _goes_first(waits: _Waits) -> bool:
    return not waits[0][0]


def _insert[T](line: deque[T], new: T, goes_first: Callable[[T], bool]) -> None:
    """``new`` is the last of the line or, if it goes first, the last of those at its front."""
    at = sum(1 for _ in itertools.takewhile(goes_first, line)) if goes_first(new) else len(line)
    line.insert(at, new)


class _Waiting:
    """The items that wait for units of pools, in the order they asked, and whose turn it is
    (spec 2 "Pool"; #924).

    An item is served when the units of every pool it asks for are free and nobody before it
    holds it up. One before it does in the pool whose units alone it waits for. In the others it
    does not: it would not be served with their units either, and what it waits for may be held
    by those behind it, who would wait for ever (reviews of #924).

    While everyone asks for one pool, the line of each pool is enough, and each looks at its
    own first."""

    def __init__(self, env: simpy.Environment, transfers: Transfers) -> None:
        self._env = env
        self._transfers = transfers
        # By what they ask for, those who ask for the same: each with when it asked and where.
        # Only the first of them counts, as the others have to wait at least as long.
        self._alike: dict[_Asked, deque[_Waits]] = {}
        self._count = itertools.count()
        self.several = 0  # of them, those that ask for more pools than one
        self._looking = False
        self._due = False

    def serves(self, granted: Callable[[Any], None], hold: _Asks) -> bool:
        """Whether ``hold``, which asks now, gets its units at once; otherwise it waits: after
        those who wait already or, where it goes ``first``, after those who do too."""
        several = len(hold.taken) > 1
        if several or self.several:
            _, held_up = self._look_through(to_serve=False, first=hold.first)
        else:
            held_up = {pool for pool in hold.taken if pool.line and pool.holds_up(hold)}
        if all(pool not in held_up and pool.free() >= n for pool, n in hold.taken.items()):
            _give(hold.taken)
            self.look_again()
            return True
        alike = self._alike.setdefault(tuple(hold.taken.items()), deque())
        _insert(alike, ((not hold.first, next(self._count)), hold, granted), _goes_first)
        self.several += several
        for pool in hold.taken:
            _insert(pool.line, hold, lambda each: each.first)
        return False

    def _look_through(
        self, *, to_serve: bool, first: bool = False
    ) -> tuple[_Asks | None, set[ResourcePool]]:
        """The first whose turn has come, if it is ``to_serve``, and the pools where those
        before it, or all, hold up who comes next, who can be one that goes ``first``."""
        held_up: set[ResourcePool] = set()
        for _, hold, _ in sorted((alike[0] for alike in self._alike.values()), key=_when):
            if first and not hold.first:
                break
            lacks = [pool for pool, n in hold.taken.items() if pool in held_up or pool.free() < n]
            if to_serve and not lacks:
                return hold, held_up
            if len(lacks) < 2:
                held_up.update(lacks or hold.taken)
        return None, held_up

    def serve(self, hold: _Asks) -> None:
        """``hold``, the first of those who ask for the same, leaves the lines with its units."""
        for pool in hold.taken:
            pool.line.remove(hold)
        self.several -= len(hold.taken) > 1
        asked = tuple(hold.taken.items())
        _, _, granted = self._alike[asked].popleft()
        if not self._alike[asked]:
            del self._alike[asked]
        _give(hold.taken)
        granted(hold)

    def replace(self, hold: _Hold, other: _Hold) -> None:
        """``other``, which needs the same, waits in the place of ``hold``."""
        for pool in hold.taken:
            pool.line[pool.line.index(hold)] = other
        alike = self._alike[tuple(hold.taken.items())]
        at = next(at for at, each in enumerate(alike) if each[1] is hold)
        alike[at] = (alike[at][0], other, alike[at][2])

    def leave(self, hold: _Asks) -> None:
        """``hold`` has its units from an item that it interrupted, and waits no more."""
        for pool in hold.taken:
            pool.line.remove(hold)
        self.several -= len(hold.taken) > 1
        asked = tuple(hold.taken.items())
        others = deque(each for each in self._alike.pop(asked) if each[1] is not hold)
        if others:
            self._alike[asked] = others

    def look_again(self) -> None:
        """What is free has changed: with someone who asks for several pools, the turn of any
        item may have come."""
        if self.several and not self._looking:
            self._looking = True
            self._transfers.run(self._look)

    def look_at_the_end(self) -> None:
        """The same after the other changes of this instant, such as another pool that opens."""
        if self.several and not self._due:
            self._due = True
            event = self._env.timeout(0)
            event.callbacks.append(self._end)

    def _end(self, _: simpy.Event) -> None:
        self._due = False
        self.look_again()

    def _look(self) -> None:
        self._looking = False
        while True:  # bound: each that is served leaves the lines
            hold, _ = self._look_through(to_serve=True)
            if hold is None:
                return
            self.serve(hold)


class ResourcePool(Units):
    """Shared units that servers name in their ``pool`` or ``pools`` (spec 2 "Pool"). A server's
    item gets what it needs at once when nobody waits for those pools and the units are free,
    and otherwise waits in the ``line`` of each pool, first come first served across servers:
    it is served when its turn has come in every one of them and all its units are free, so that
    nobody takes some while waiting for others. One that also waits for another pool holds up
    nobody here meanwhile (``_Waiting``).
    ``release`` gives units back; the next item in line gets them in a transfer step.
    ``utilization`` is over the pool's units, as a server's; a schedule may change them.

    With ``absenteeism`` the scheduled capacity of each shift is drawn at its start
    (``_Absence``): the shifts are those of the schedule that targets the pool, or, without
    one, shifts of a set length one after another from time 0."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        absence = settings.get("absenteeism")
        self.absence = None if absence is None else _Absence(absence, self.rng)
        # ``busy`` counts the units held.
        self.line: deque[_Asks] = deque()
        #: The servers where an urgent item can take its units (spec 2 "Discipline"; #1180).
        self.interrupting: list[Server] = []
        self._short = False  # while the shift has fewer units than are held
        self._granting = False
        self._setup_units(int(settings["capacity"]), self._opened)

    def start(self) -> None:
        if self.absence is not None and not self.has_schedule:
            self.has_schedule = True  # its capacity varies as under a schedule
            self.set_scheduled(self.capacity)
            self.context.env.process(self._shifts(self.absence.shift))

    def _shifts(self, length: float) -> Generator[simpy.Event, Any, None]:
        """A shift starts at each multiple of ``length`` after 0, timed from 0 so no error
        adds up (``clock.delay_until``)."""
        env = self.context.env
        count = 0
        while True:  # bound: none; SimPy stops it at the run's end
            count += 1
            yield env.timeout(delay_until(env.now, count * length))
            self.set_scheduled(self.capacity)

    def set_scheduled(self, capacity: int) -> None:
        """A shift of ``capacity`` units starts now, less its absent units."""
        if self.absence is not None:
            capacity = self.absence.present(min(capacity, self.capacity))
        self._short = self.free() < 0
        super().set_scheduled(capacity)
        self._is_short_no_more()
        self.context.waiting.look_at_the_end()

    def holds_up(self, asker: _Asks) -> bool:
        """Whether someone in the line goes before ``asker``, who asks now."""
        return self.line[0].first or not asker.first

    def free(self) -> int:
        """The units that an item can have now; below 0 while a shift has fewer than are held."""
        return self.available - self.busy

    def give(self, units: int) -> None:
        """An item has ``units`` more from now."""
        self.busy += units
        self.busy_units.set(self.now, self.busy)
        self.track()

    def release(self, units: int) -> None:
        """``units`` come back now; ``look_again`` gives them to the line."""
        self._short = self._short or self.free() < 0
        self.busy -= units
        self.busy_units.set(self.now, self.busy)
        self.track()

    def _is_short_no_more(self) -> None:
        """Once a shift that had fewer units than are held has enough, urgent items can take
        them again."""
        if self._short and self.free() >= 0:
            self._short = False
            for server in self.interrupting:
                server.look_for_urgent()

    def look_again(self) -> None:
        """Units may be free for the line."""
        self._is_short_no_more()
        if self.context.waiting.several:
            self.context.waiting.look_again()
        elif self.line and not self._granting:
            self._granting = True
            self.context.transfers.run(self._capacity_rose)

    def _opened(self) -> None:
        """A shift with more units starts: ``set_scheduled`` has asked for a later look where
        someone waits for several pools."""
        if not self.context.waiting.several:
            self._capacity_rose()

    def _capacity_rose(self) -> None:
        """Gives units to the line, in order, while there are enough for the first."""
        self._granting = False
        waiting = self.context.waiting
        while self.line and not waiting.several and self.free() >= self.line[0].taken[self]:
            waiting.serve(self.line[0])
        waiting.look_again()

    def metrics(self) -> dict[str, float]:
        return {"utilization": self.utilization(), **self.shares()}

    def levels(self) -> dict[str, float]:
        return {"utilization": self.utilization_level()}


class Schedule(Block):
    """Sets the scheduled capacity of its ``target``, a server or a pool, over time (spec 2
    "Schedule"): the sum of the ``shifts`` covering the time within each ``period``, 0
    where none does. The capacity at time 0 is set when the blocks are bound, before any
    event; each later change is a SimPy timeout of this block's process. SimPy's resource
    capacity cannot change, so the adapter does this itself (the M2 "Engine gap"). For a
    pool with ``absenteeism`` every shift is a change, since each has its own draw (#782)."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.target_id = str(settings["target"])
        self.period = float(settings["period"])
        shifts = [
            (float(shift["start"]), float(shift["end"]), int(shift["capacity"]))
            for shift in settings["shifts"]
        ]
        cuts = sorted(
            {0.0}
            | {start for start, _, _ in shifts}
            | {end for _, end, _ in shifts if end < self.period}
        )
        # (offset within the period, capacity from there): each shift and each gap, and then
        # merging equal neighbours.
        self.each = [
            (cut, sum(units for start, end, units in shifts if start <= cut < end)) for cut in cuts
        ]
        self.segments: list[tuple[float, int]] = []
        for cut, capacity in self.each:
            if not self.segments or self.segments[-1][1] != capacity:
                self.segments.append((cut, capacity))
        self.redraws = False
        self.subject: Units | None = None

    def bind(self, blocks: Mapping[str, Block]) -> None:
        subject = blocks[self.target_id]
        assert isinstance(subject, Units)  # validation checks the type (E124)
        self.subject = subject
        subject.has_schedule = True
        if isinstance(subject, ResourcePool) and subject.absence is not None:
            self.segments, self.redraws = self.each, True
        subject.set_scheduled(self.segments[0][1])

    def start(self) -> None:
        if len(self.segments) > 1 or self.redraws:
            self.context.env.process(self._run())

    def _run(self) -> Generator[simpy.Event, Any, None]:
        env = self.context.env
        assert self.subject is not None
        for due, capacity in self.changes():
            yield event_at(env, due)
            self.subject.set_scheduled(capacity)

    def changes(self) -> Iterator[tuple[float, int]]:
        """Each change after time 0 and the capacity from there."""
        cycle = 0.0
        index = 0
        while True:  # bound: none; SimPy stops the process that reads it at the run's end
            index += 1
            if index == len(self.segments):
                index = 0
                cycle += self.period
            offset, capacity = self.segments[index]
            yield cycle + offset, capacity


class _Openings(Schedule):
    """A ``Schedule`` whose changes are at the very times of ``OpenClock``, so that a server and
    a source open at one instant however many periods have been added up (#823)."""

    def changes(self) -> Iterator[tuple[float, int]]:
        period = exact(self.period)
        for index in itertools.count(1):
            cycle, at = divmod(index, len(self.segments))
            offset, capacity = self.segments[at]
            yield floated(cycle * period + exact(offset)), capacity


class OpeningHours(Block):
    """Opens and closes the blocks it names at the same hours (spec 2 "Opening hours"; #823): a
    server or pool as a ``Schedule`` of all its units would, a source by its ``OpenClock``."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.target_ids = [str(name) for name in settings["targets"]]
        self.period = float(settings["period"])
        self.hours = [(float(span["start"]), float(span["end"])) for span in settings["hours"]]
        self.schedules: list[_Openings] = []

    def bind(self, blocks: Mapping[str, Block]) -> None:
        for name in self.target_ids:
            subject = blocks[name]
            if isinstance(subject, Source):
                subject.hours = OpenClock(self.hours, self.period)
                continue
            assert isinstance(subject, Units)  # validation checks the type (E124)
            shifts = [
                {"start": start, "end": end, "capacity": subject.capacity}
                for start, end in self.hours
            ]
            settings = {"target": name, "period": self.period, "shifts": shifts}
            schedule = _Openings(self.id, settings, self.context, self.rng)
            schedule.bind(blocks)
            self.schedules.append(schedule)

    def start(self) -> None:
        for schedule in self.schedules:
            schedule.start()


class Failure(Block):
    """Fails one unit of its ``target`` server at a time (spec 2 "Failure"): a
    ``time_to_failure`` drawn from this block's own stream at time 0 and after each repair,
    on calendar time, then a ``time_to_repair`` drawn at the failure. With ``per_unit`` one
    such process runs for each unit of the target's nominal capacity; with ``preventive``
    a process whose drawn life reaches ``age`` takes its unit down at ``age`` for a drawn
    ``duration`` instead (#357, D13, #239). With ``speed`` above 0 a failure slows a unit to
    that fraction of its rate until the repair instead of stopping it (#356). ``crew`` says
    whether the units on shift move to units that work (``moves``) or are short of the failed
    ones (``stays``), and with ``stop_at_failed`` the target takes no item while that many
    units are down (#809)."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.target_id = str(settings["target"])
        self.time_to_failure = sampler_from_json(settings["time_to_failure"])
        self.time_to_repair = sampler_from_json(settings["time_to_repair"])
        self.per_unit = bool(settings.get("per_unit", False))
        preventive = settings.get("preventive")
        self.age: float | None = None if preventive is None else float(preventive["age"])
        self.duration = None if preventive is None else sampler_from_json(preventive["duration"])
        self.speed = float(settings.get("speed", 0.0))
        self.crew_moves = settings.get("crew", "moves") == "moves"
        stop_at = settings.get("stop_at_failed")
        self.stop_at: int | None = None if stop_at is None else int(stop_at)
        self.subject: Server | None = None
        pool = settings.get("repair_pool")
        self.person: tuple[str, ...] = () if pool is None else (str(pool),)
        self.needs: Mapping[ResourcePool, int] = {}
        self.first = bool(settings.get("repair_first", False))
        self.waits = Tally(None)
        self.queue_length = TimeWeighted(self.context.window)

    def bind(self, blocks: Mapping[str, Block]) -> None:
        self.needs = {pool: 1 for pool in _pools_named(self.person, blocks).values()}
        subject = blocks[self.target_id]
        assert isinstance(subject, Server)  # validation checks the type (E124)
        self.subject = subject
        subject.has_failure = True
        subject.crew_moves = self.crew_moves
        subject.stop_at = self.stop_at

    def start(self) -> None:
        assert self.subject is not None
        # One process, or one per unit of the nominal capacity, started in order so that
        # their time-0 draws come in process order (judge decision on #359).
        for _ in range(self.subject.capacity if self.per_unit else 1):
            self.context.env.process(self._run())

    def _run(self) -> Generator[simpy.Event, Any, None]:
        env = self.context.env
        assert self.subject is not None
        while True:  # bound: none; SimPy stops it at the run's end
            life = self.time_to_failure(self.rng)
            if self.age is not None and self.duration is not None and life >= self.age:
                # Preventive replacement at ``age``: the drawn life is dropped (#357).
                yield env.timeout(self.age)
                yield from self._repair(self.subject.fail(), self.duration)
            elif self.speed > 0.0:  # the unit slows instead of stopping (#356)
                yield env.timeout(life)
                slow = self.subject.degrade(self.speed)
                call = yield from self._person(None)
                yield env.timeout(self.time_to_repair(self.rng))
                self._done(call)
                self.subject.restore(slow)
            else:
                yield env.timeout(life)
                yield from self._repair(self.subject.fail(), self.time_to_repair)

    def _repair(
        self, down: _Down, time: Callable[[numpy.random.Generator], float]
    ) -> Generator[simpy.Event, Any, None]:
        """The repair of a stopped unit: of ``down`` itself where a person does it, and
        otherwise of the unit whose turn it is."""
        assert self.subject is not None
        call = yield from self._person(down)
        yield self.context.env.timeout(time(self.rng))
        self._done(call)
        self.subject.repair(None if call is None else down)

    def _person(self, down: _Down | None) -> Generator[simpy.Event, Any, _Call | None]:
        """Waits for a person of the pool, where the repair needs one: the item's own on the
        failed unit ``down``, or the next that is free."""
        if not self.needs:
            return None
        assert self.subject is not None
        call = _Call(self.needs, self.context.env.event(), self.first, down)
        since = self.now
        if not (down is not None and self.subject.lends(down, call)):
            if not self.context.waiting.serves(self.pool_granted, call):
                if down is not None:
                    down.call = call
                self.queue_length.add(since, 1)
                yield call.came
                self.queue_length.add(self.now, -1)
        if self.context.window.observes(self.now):
            self.waits.observe(self.now - since)
        return call

    def _done(self, call: _Call | None) -> None:
        """The person of the repair is free again, or has the item again."""
        if call is None:
            return
        if call.counted:
            call.at_work(-1)
        if not call.own:
            _give_back(call.taken)

    def pool_granted(self, call: _Call) -> None:
        call.served()

    def metrics(self) -> dict[str, float]:
        if not self.needs:
            return {}
        return {
            **self.waits.metrics("wait"),
            "queue_length.mean": self.queue_length.mean(),
            "queue_length.max": self.queue_length.maximum(),
        }


class Sink(Block):
    """Removes the unit and records its statistics; a batch counts once, with its own
    creation time, and every item it holds leaves work in progress."""

    def configure(self, settings: Mapping[str, Any]) -> None:
        self.count = 0
        self.items = 0
        target = self.context.window.reached(settings.get("time_target"))
        self.cycle_times = Tally(target)
        types = settings.get("types")
        self.by_type = None if types is None else TypeResults(types, lambda: Tally(target))

    def receive(self, item: Item) -> None:
        now = self.now
        items = item.count()
        self.context.wip.add(now, -items)
        _give_back(_kept_units(item))
        if self.context.window.observes(now):
            self.count += 1
            self.items += items
            self.cycle_times.observe(now - item.created)
            if self.by_type is not None:
                self.by_type.observe(self.by_type.name(item.attributes), now - item.created)

    def metrics(self) -> dict[str, float]:
        return {
            "throughput": self.count / self.context.window.period,
            **self.cycle_times.metrics("cycle_time"),
            "count": float(self.count),
            "items": float(self.items),
            **self._type_metrics(),
        }

    def _type_metrics(self) -> dict[str, float]:
        if self.by_type is None:
            return {}
        metrics = self.by_type.metrics("cycle_time")
        for name, count in self.by_type.counts.items():
            metrics[f"{name}.count"] = float(count)
            metrics[f"{name}.throughput"] = count / self.context.window.period
        return metrics


#: The block types the process adapter runs, by spec 2 type name.
BLOCK_TYPES: Mapping[str, type[Block]] = MappingProxyType(
    {
        "source": Source,
        "server": Server,
        "delay": Delay,
        "assign": Assign,
        "measure": Measure,
        "branch": Branch,
        "queue": Queue,
        "batch": Batch,
        "unbatch": Unbatch,
        "assemble": Assemble,
        "store": Store,
        "resource_pool": ResourcePool,
        "schedule": Schedule,
        "opening_hours": OpeningHours,
        "failure": Failure,
        "sink": Sink,
    }
)
