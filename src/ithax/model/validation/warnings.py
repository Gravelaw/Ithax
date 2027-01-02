"""The meaning pass's warnings: W200 (unreachable), W201 (load against capacity),
W202 (a clipped normal), W203 (a failure on a server above capacity 1), W204, W206 (a capacity
and its shifts that do not match), W208 (a stop that never comes) and W213 (a pool that can
lock the model).
"""

from __future__ import annotations

import functools
import itertools
import math
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from ithax.model.catalogue import (
    DISTRIBUTIONS,
    PASSED_THROUGH,
    PROCESS_TYPES,
    FieldKind,
)
from ithax.model.domain import component_types
from ithax.model.exact import to_float
from ithax.model.hours import OPENING_HOURS, schedules
from ithax.model.issues import Issue
from ithax.model.model import (
    Component,
    Distribution,
    Model,
    ParameterValue,
    ParamRef,
    SettingValue,
)
from ithax.model.plan_numbers import used_parameters
from ithax.model.pools import pool_units
from ithax.model.references import item_texts, model_references
from ithax.model.units import Dimension, Quantity
from ithax.model.validation._common import (
    Expects,
    _Case,
    _duration,
    _exact,
    _figures,
    _first_by_id,
    _issue,
    _quote,
    _rate_text,
    _scalar,
    _setting_values,
    _Use,
    scenario_lists,
)

# A flow into a block: the mean rate, per second, of the units arriving, by what each unit
# holds. ``()`` is one item; ``(5,)`` a batch of 5 items; ``(2, 3)`` a batch of 3 batches
# of 2 (the last size is the outermost). Rates are exact fractions, so that "at least its
# capacity" is decided exactly; every step is closed-form arithmetic (guide rule 7).
_Flow = dict[tuple[int, ...], Fraction]
#: The most failure processes under a schedule whose chances are worked out for W201: with
#: more the mean capacity counts as unknown.
_MOST_PROCESSES = 100
_NONE = Fraction(0)


@dataclass(frozen=True)
class _Graph:
    """The connection graph the warnings walk."""

    # (index in the file, component) for the first component of each id.
    nodes: tuple[tuple[int, Component], ...]
    by_id: Mapping[str, Component]
    # (component id, output port) -> the id of the component that port feeds. Only the
    # first connection from a port counts (a second is E132), and only one whose two ends
    # are valid (E130, E161 otherwise).
    feeds: Mapping[tuple[str, str], str]
    # The ``schedule`` and the ``failure`` blocks of each target id, in file order (#73), an
    # ``opening_hours`` as the schedule it is there (``model.hours``, #823).
    schedules: Mapping[str, tuple[Component, ...]]
    failures: Mapping[str, tuple[Component, ...]]
    # The share of the time that an ``opening_hours`` is open, by its id and the case, which is
    # kept so that its ``id`` stays its own: every block it names has the same.
    open_shares: dict[tuple[str, int], tuple[_Case, Fraction | None]] = field(default_factory=dict)

    def beyond(self, origin: str, port: str = "out") -> str | None:
        """The block whose room an item at ``port`` of ``origin`` waits for: the one that the
        port feeds, or behind the blocks that items only pass through (spec 2 "Blocking";
        #1172). ``None`` where nothing is fed, or where such blocks lead round."""
        target = self.feeds.get((origin, port))
        for _ in self.nodes:
            if target is None or self.by_id[target].type not in PASSED_THROUGH:
                return target
            target = self.feeds.get((target, "out"))
        return None


def _graph(model: Model) -> _Graph:
    by_id = _first_by_id(model.components)
    nodes = tuple(
        (index, component)
        for index, component in enumerate(model.components)
        if by_id[component.id] is component
    )
    feeds: dict[tuple[str, str], str] = {}
    seen: set[tuple[str, str]] = set()
    for connection in model.connections:
        origin, destination = connection.origin, connection.destination
        start = by_id.get(origin.component)
        if start is None or not start.has_output(origin.port):
            continue
        key = (origin.component, origin.port)
        if key in seen:
            continue
        seen.add(key)
        end = by_id.get(destination.component)
        if end is not None and end.has_input(destination.port):
            feeds[key] = destination.component
    blocks = [component for _, component in nodes]
    return _Graph(
        nodes,
        by_id,
        feeds,
        _by_target(schedules(blocks), by_id),
        _by_target((block for block in blocks if block.type == "failure"), by_id),
    )


def _by_target(
    changers: Iterable[Component], by_id: Mapping[str, Component]
) -> dict[str, tuple[Component, ...]]:
    found: defaultdict[str, list[Component]] = defaultdict(list)
    for changer in changers:
        target = changer.settings.get("target")
        if isinstance(target, str) and target in by_id:
            found[target].append(changer)
    return {name: tuple(each) for name, each in found.items()}


def _successors(graph: _Graph) -> dict[str, list[tuple[str, str]]]:
    """For each component id, its (output port, component fed) pairs."""
    successors: dict[str, list[tuple[str, str]]] = {
        component.id: [] for _, component in graph.nodes
    }
    for (origin, port), destination in graph.feeds.items():
        successors[origin].append((port, destination))
    return successors


def _run_cases(model: Model) -> list[_Case]:
    """The cases a warning is checked in: the parameters at their ``value``, then each
    scenario that sets a parameter. Unlike the errors, not at ``min`` and ``max``: a
    search tries values the modeller may expect to be poor (DECISIONS, AKS-91)."""
    cases = [_Case({}, "")]
    for experiment in model.experiments:
        if experiment.default_scenario_added:
            continue
        cases += [
            _Case(
                scenario.set,
                f" in scenario {_quote(scenario.id)} of experiment {_quote(experiment.id)}",
            )
            for scenario in experiment.scenarios
            if scenario.set
        ]
    return cases


def ran_case(values: Mapping[str, ParameterValue], length: Fraction | None) -> _Case:
    """The case of a run of ``length`` seconds that has ended, with ``values`` in place of the
    written ones."""
    return _Case(values, " with the values that ran" if values else "", length)


def _field_expects(distribution: Distribution, name: str, dimension: Dimension) -> Expects:
    spec = DISTRIBUTIONS[distribution.dist]
    kind = next(field.kind for form in spec.forms for field in form if field.name == name)
    plain = kind is FieldKind.NUMBER or dimension is Dimension.DIMENSIONLESS
    return "number" if plain else "quantity"


def _fields(
    model: Model, distribution: Distribution, dimension: Dimension, case: _Case
) -> dict[str, Fraction] | None:
    """The named fields of ``distribution`` in the case; ``None`` if one cannot be read or
    is beyond the floats, so every field it gives converts with ``_admitted``."""
    fields: dict[str, Fraction] = {}
    for name, value in distribution.fields.items():
        number = _exact(
            model, value, _field_expects(distribution, name, dimension), case, dimension
        )
        if number is None or to_float(number) is None:
            return None  # beyond the floats: E123 already (review of PR #402)
        fields[name] = number
    return fields


def _admitted(field: Fraction) -> float:
    """A field ``_fields`` gave, as a float: within the floats by its check."""
    converted = to_float(field)
    assert converted is not None
    return converted


def _normal_below_zero(mean: float, sd: float) -> float:
    """P(X < 0) for X normal with ``mean`` and ``sd``: Φ(-mean/sd)."""
    return 0.5 * math.erfc(mean / sd / math.sqrt(2))


def _clipped_normal_mean(mean: float, sd: float) -> float:
    """E[max(X, 0)] for X normal with ``mean`` and ``sd``: mean·Φ(z) + sd·φ(z), z =
    mean/sd. The closed form of the mean of a normal clipped at zero (spec 1
    "Distributions": negative samples are set to zero)."""
    z = mean / sd
    density = math.exp(-z * z / 2) / math.sqrt(2 * math.pi)
    return mean * 0.5 * math.erfc(-z / math.sqrt(2)) + sd * density


def _mean(
    model: Model, distribution: Distribution, dimension: Dimension, case: _Case
) -> Fraction | None:
    fields = _fields(model, distribution, dimension, case)
    if fields is None:
        return None
    values: list[Fraction] = []
    for value in distribution.values or ():
        number = _exact(
            model, value, _field_expects(distribution, "values", dimension), case, dimension
        )
        if number is None:
            return None
        values.append(number)
    try:
        return _theoretical_mean(distribution, fields, values)
    except (OverflowError, ValueError):
        return None  # a mean beyond the range of a float (a weibull's gamma function)


def _theoretical_mean(
    distribution: Distribution, fields: Mapping[str, Fraction], values: Sequence[Fraction]
) -> Fraction | None:
    """The theoretical means of spec 1 "Distributions" (the sampling test); ``None`` for
    fields that are inconsistent (E160) and for a ``data`` column, which is not read."""
    name = distribution.dist
    mean: Fraction | float | None = None
    if name == "constant":
        mean = fields["value"]
    elif name == "exponential":
        mean = fields["mean"] if fields["mean"] > 0 else None
    elif name == "uniform":
        low, high = fields["min"], fields["max"]
        mean = (low + high) / 2 if low <= high else None
    elif name == "triangular":
        low, mode, high = fields["min"], fields["mode"], fields["max"]
        mean = (low + mode + high) / 3 if low <= mode <= high else None
    elif name == "normal":
        if fields["sd"] > 0:
            mean = _clipped_normal_mean(_admitted(fields["mean"]), _admitted(fields["sd"]))
    elif name == "lognormal":
        mean = fields["mean"] if fields["mean"] > 0 and fields["sd"] > 0 else None
    elif name == "weibull":
        shape, scale = fields["shape"], fields["scale"]
        if shape > 0 and scale > 0:
            mean = _admitted(scale) * math.gamma(1 + 1 / _admitted(shape))
    elif values:  # empirical with `values`; with `data` the column is not read here
        mean = sum(values, Fraction(0)) / len(values)
    if isinstance(mean, float):
        return Fraction(mean) if math.isfinite(mean) else None
    return mean


def distribution_mean(
    model: Model,
    distribution: Distribution,
    values: Mapping[str, ParameterValue] | None = None,
    *,
    dimension: Dimension = Dimension.TIME,
) -> Fraction | None:
    """The theoretical mean of ``distribution`` in SI units, as spec 1 "Distributions"
    gives it for the sampling test, with ``values`` replacing the ``value`` of the
    parameters it names. A ``normal`` is sampled clipped at zero, so its mean is that of
    the clipped variable, mean·Φ(mean/sd) + sd·φ(mean/sd), which is ``mean`` to within
    one part in 10⁷ when ``mean`` ≥ 5 ``sd``.

    ``None`` when the mean cannot be known: inconsistent fields (E160), a reference with
    E150 or E152, a mean beyond the range of a float, or an ``empirical`` ``data`` column
    (the model layer reads no values). Phase 1 distributions are times, so ``dimension``
    is a time unless stated.
    """
    return _mean(model, distribution, dimension, _Case(values or {}, ""))


def unreachable_issues(model: Model) -> list[Issue]:
    """W200 for each component with an input port that no chain of connections reaches
    from a ``source`` (spec 1 "Validation issues"). A connection counts when both its ends
    are valid and it is the first from its output port."""
    graph = _graph(model)
    successors = _successors(graph)
    stack = [component.id for _, component in graph.nodes if component.type == "source"]
    reached: set[str] = set()
    while stack:
        for _, destination in successors[stack.pop()]:
            if destination not in reached:
                reached.add(destination)
                stack.append(destination)
    return [
        _issue(
            "W200",
            ("components", index),
            f"{_quote(component.id)} (a {component.type}) cannot be reached from any source: "
            "no chain of connections leads from a source to its 'in' port, so no item will "
            "arrive there.",
            "Connect it to a source, or to a block that a source reaches; or remove it.",
            component.id,
        )
        for index, component in graph.nodes
        if component.input_ports and component.id not in reached
    ]


def _admits_less(component: Component) -> bool:
    """A block that can refuse an item: a ``queue``, or a server with a ``queue_capacity``.
    A source feeding one is a loss point (spec 1 "Validation")."""
    return component.type == "queue" or (
        component.type == "server" and "queue_capacity" in component.settings
    )


def _bounded(settings: Mapping[str, SettingValue]) -> bool:
    """Whether a server's queue cannot grow without limit: a ``queue_capacity`` caps it, or
    a ``patience`` empties it (a loss point, judge decision on #359)."""
    return "queue_capacity" in settings or "patience" in settings


def _outputs(
    model: Model, graph: _Graph, component: Component, inflow: _Flow | None, case: _Case
) -> dict[str, _Flow | None]:
    """The flow out of each output port of ``component``, given the flow into it.

    Spec 1 "Validation": a probability branch multiplies by weight/total, a batch divides
    by ``size``, an unbatch multiplies by it; a branch by another rule, a store, a block with
    ``patience``, a batch
    with a ``timeout``, and a loss point (a discarding ``queue``, a source feeding a block
    that can refuse an item) give a flow that cannot be propagated (``None``). A server
    passes its flow on, with a schedule or failure too (#73), as it does when overloaded; in
    the case of a run that ended, no more than it can serve (``_served``, #1022).
    """
    ports = component.output_ports
    settings = component.settings
    if component.type == "source":
        fed = graph.beyond(component.id)
        rate = _source_rate(model, graph, component, case)
        if (fed is not None and _admits_less(graph.by_id[fed])) or rate is None:
            return {"out": None}
        return {"out": {(): rate}}
    if inflow is None or not inflow:
        return {port: inflow for port in ports}  # nothing known, or nothing arrives
    stops = (
        component.type in ("store", "assemble")  # an assembly's rate is not propagated
        or "patience" in settings  # a loss point (#353)
        or (component.type == "queue" and settings.get("on_full") == "discard")
        or (component.type == "batch" and "timeout" in settings)
        or (component.type == "branch" and settings.get("rule") != "probability")
    )
    if stops:
        return {port: None for port in ports}
    if component.type == "server" and case.length is not None:
        inflow = _served(model, graph, component, inflow, case)
    if component.type == "batch":
        size = _exact(model, _scalar(settings["size"]), "integer", case, None)
        if size is None or size < 1:
            return {"out": None}
        whole = int(size)
        return {"out": {(*held, whole): rate / whole for held, rate in inflow.items()}}
    if component.type == "unbatch":
        flow: _Flow = {}
        for held, rate in inflow.items():
            inner, count = (held[:-1], held[-1]) if held else ((), 1)
            flow[inner] = flow.get(inner, Fraction(0)) + rate * count
        return {"out": flow}
    if component.type == "branch":
        return _branch_outputs(model, component, inflow, case)
    return {port: inflow for port in ports}  # server, delay, blocking queue


def _horizon(model: Model, period: Fraction, case: _Case) -> Fraction:
    """The time a setting that repeats every ``period`` is averaged over: one period, or the
    run when that is shorter, which is the longest experiment unless the case names one."""
    lengths = [Fraction(experiment.length.magnitude) for experiment in model.experiments]
    longest = max(lengths, default=period) if case.length is None else case.length
    return min(period, longest)


def _served(model: Model, graph: _Graph, server: Component, inflow: _Flow, case: _Case) -> _Flow:
    """What of ``inflow`` a server can pass on: at most its mean capacity over its mean service
    time, so a station behind a slower one is not judged by items that never reach it."""
    capacity = _mean_capacity(model, graph, server, case)
    mean = _service_mean(model, server, case)
    rate = _total(inflow)
    if capacity is None or not mean or not rate or rate * mean <= capacity[0]:
        return inflow
    share = capacity[0] / (rate * mean)
    return {held: part * share for held, part in inflow.items()}


def unsure_servers(model: Model, case: _Case) -> set[str]:
    """The servers whose own pace cannot be worked out, so what they pass on is not known: one
    that shares its pool, lets items keep units (#924) or learns, or whose mean service time or
    capacity cannot be known."""
    graph = _graph(model)
    servers = [component for _, component in graph.nodes if component.type == "server"]
    pools = Counter(pool for server in servers for pool in pool_units(server.settings))
    return {
        server.id
        for server in servers
        if any(pools[pool] > 1 for pool in pool_units(server.settings))
        or _kept_by(server)
        or not _service_mean(model, server, case)
        or _mean_capacity(model, graph, server, case) is None
    }


def _overloaded(load: Fraction, capacity: Fraction, case: _Case) -> bool:
    """Whether ``load`` is at least ``capacity``; for a run that ended, above it: a station that
    gets just what it can serve, as behind one of the same speed, does not fall behind."""
    if case.length is not None and capacity > 0:
        return load > capacity
    return load >= capacity


def _source_rate(model: Model, graph: _Graph, source: Component, case: _Case) -> Fraction | None:
    """A source's mean arrival rate per second (``_arrival_rate``), and 0 when the case is a run
    that ended after the source had created its ``max_items``: no queue it fed still grows."""
    rate = _arrival_rate(model, graph, source, case)
    most = source.settings.get("max_items")
    if not rate or most is None or case.length is None:
        return rate
    items = _exact(model, _scalar(most), "integer", case, None)
    first = _scalar(source.settings.get("first_arrival", Quantity(0.0, Dimension.TIME)))
    start = _exact(model, first, "quantity", case, Dimension.TIME)
    if items is None or start is None:
        return rate
    return Fraction(0) if items <= rate * (case.length - start) else rate


def _arrival_rate(model: Model, graph: _Graph, source: Component, case: _Case) -> Fraction | None:
    """A source's mean arrival rate per second: 1 over the mean interarrival time, or with an
    ``arrival_rate`` the expected arrivals of a period over the period (judge decision on #359),
    or of the run over the run when that is shorter (``_horizon``), 0 when every rate is 0;
    ``None`` when it cannot be read. ``opening_hours`` leave the share of it that they are open."""
    table = source.settings.get("arrival_rate")
    if not isinstance(table, Mapping):
        interarrival = source.settings["interarrival"]
        assert isinstance(interarrival, Distribution)
        mean = _mean(model, interarrival, Dimension.TIME, case)
        share = _open_share(model, graph, source, case)
        return None if mean is None or mean <= 0 or share is None else share / mean
    period = table.get("period", _DAY)
    assert isinstance(period, Quantity | ParamRef)
    length = _exact(model, period, "quantity", case, Dimension.TIME)
    if length is None or length <= 0:
        return None
    horizon = _horizon(model, length, case)
    arrivals = _arrivals(model, table, case, horizon)
    return None if arrivals is None or horizon <= 0 else arrivals / horizon


def _open_share(model: Model, graph: _Graph, source: Component, case: _Case) -> Fraction | None:
    """The share of the time that a source creates items: 1 without ``opening_hours``; ``None``
    when it cannot be read, or with two of them (E125)."""
    hours = graph.schedules.get(source.id, ())
    if len(hours) != 1:
        return None if hours else Fraction(1)
    key = (hours[0].id, id(case))
    if key not in graph.open_shares:
        found = _shift_segments(model, hours[0], Fraction(1), case)
        share = None if found is None else sum((part * units for part, units in found), _NONE)
        graph.open_shares[key] = case, share
    return graph.open_shares[key][1]


_DAY = Quantity(86_400.0, Dimension.TIME)


def _arrivals(
    model: Model, table: Mapping[str, SettingValue], case: _Case, horizon: Fraction
) -> Fraction | None:
    """The expected arrivals of an ``arrival_rate`` before ``horizon``, at most a period, in the
    case: the sum of rate times length over its pieces; ``None`` when a piece cannot be read (an
    error says so)."""
    pieces = table["pieces"]
    assert isinstance(pieces, tuple)
    total = Fraction(0)
    for piece in pieces:
        assert isinstance(piece, Mapping)
        values = [
            _exact(model, _scalar(piece[key]), "quantity", case, _PIECE_DIMENSIONS[key])
            for key in _PIECE
        ]
        if any(value is None for value in values):
            return None
        start, end, rate = (value for value in values if value is not None)
        if end <= start or rate < 0:
            return None
        total += rate * max(min(end, horizon) - start, Fraction(0))
    return total


_PIECE = ("start", "end", "rate")
_PIECE_DIMENSIONS = {"start": Dimension.TIME, "end": Dimension.TIME, "rate": Dimension.RATE}


def _silent(table: Mapping[str, SettingValue]) -> bool:
    """Whether every piece's ``rate`` is 0 (a rate is never a parameter)."""
    pieces = table["pieces"]
    assert isinstance(pieces, tuple)
    return all(
        isinstance(piece, Mapping)
        and isinstance(piece["rate"], Quantity)
        and piece["rate"].magnitude == 0
        for piece in pieces
    )


def silent_source_issues(model: Model) -> list[Issue]:
    """W500 (#352; judge decision on #359) for a source whose ``arrival_rate`` has every
    rate zero (or no pieces): it creates no items."""
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        table = component.settings.get("arrival_rate") if component.type == "source" else None
        if not isinstance(table, Mapping) or not _silent(table):
            continue
        issues.append(
            _issue(
                "W500",
                ("components", index, "params", "arrival_rate"),
                f"Every rate in the 'arrival_rate' of {_quote(component.id)} is 0, so it "
                "creates no items.",
                "Give at least one piece a 'rate' above 0, or remove the source.",
                component.id,
            )
        )
    return issues


def _branch_outputs(
    model: Model, component: Component, inflow: _Flow, case: _Case
) -> dict[str, _Flow | None]:
    """A probability branch sends weight/total of the flow down each route."""
    routes = list(dict.fromkeys(component.output_ports))
    weights = component.settings.get("weights")
    shares: dict[str, Fraction] = {}
    for route in routes:
        weight = weights.get(route) if isinstance(weights, Mapping) else None
        number = None if weight is None else _exact(model, _scalar(weight), "number", case, None)
        if number is None or number < 0:
            return {route: None for route in routes}
        shares[route] = number
    total = sum(shares.values(), Fraction(0))
    if total <= 0:
        return {route: None for route in routes}
    return {
        route: {held: rate * share / total for held, rate in inflow.items()}
        for route, share in shares.items()
    }


def _inflows(model: Model, graph: _Graph, case: _Case) -> dict[str, _Flow | None]:
    """The flow into every component, propagated from the sources in topological order
    (Kahn's algorithm). Merges add. A block on a loop, or after one, is never reached by
    the order and gets ``None``: a rate on a loop would need the traffic equations
    solved, which is a linear system (guide rule 7)."""
    successors = _successors(graph)
    waiting = {component.id: 0 for _, component in graph.nodes}
    for destination in graph.feeds.values():
        waiting[destination] += 1
    inflow: dict[str, _Flow | None] = {component.id: {} for _, component in graph.nodes}
    ready = deque(component.id for _, component in graph.nodes if waiting[component.id] == 0)
    done: set[str] = set()
    while ready:
        name = ready.popleft()
        done.add(name)
        outputs = _outputs(model, graph, graph.by_id[name], inflow[name], case)
        for port, destination in successors[name]:
            out, current = outputs[port], inflow[destination]
            if out is None or current is None:
                inflow[destination] = None
            else:
                for held, rate in out.items():
                    current[held] = current.get(held, Fraction(0)) + rate
            waiting[destination] -= 1
            if waiting[destination] == 0:
                ready.append(destination)
    return {name: flow if name in done else None for name, flow in inflow.items()}


def _total(flow: _Flow | None) -> Fraction | None:
    return None if flow is None else sum(flow.values(), Fraction(0))


def flow_rates(
    model: Model, values: Mapping[str, ParameterValue] | None = None
) -> dict[str, Fraction | None]:
    """The mean arrival rate, in units per second, at each component with an input port,
    with ``values`` replacing the ``value`` of the parameters they name (spec 1
    "Validation", W201). A batch counts as one unit. ``None`` where the rate cannot be
    propagated: after a branch by another rule, a store, a batch with a ``timeout``, a loss
    point, on or after a loop, or after a value that cannot be read. A component no source
    reaches has rate 0."""
    graph = _graph(model)
    inflow = _inflows(model, graph, _Case(values or {}, ""))
    return {
        component.id: _total(inflow[component.id])
        for _, component in graph.nodes
        if component.input_ports
    }


def load_issues(model: Model, ran: _Case | None = None) -> list[Issue]:
    """W201 for a server whose mean arrival rate times its mean service time is at least
    its mean available capacity while its queue is unlimited (no ``queue_capacity``), so
    the queue will grow without limit (spec 1 "Validation issues"); and for a pool whose
    servers together need at least its mean capacity while one of them has an unlimited
    queue (#73).

    The rate is propagated by ``flow_rates``. The mean available capacity is the
    ``capacity``, or under a schedule and failures its time average (``_mean_capacity``);
    a server or pool whose rate or capacity cannot be known is not checked. A server
    that learns counts with a service time of 0 (``_service_mean``). Each is
    checked with the parameters at their ``value`` and in each scenario; the first case
    that fails is named. With ``ran``, only the case of that run is checked (the finding
    ``unstable``, #804).
    """
    graph = _graph(model)
    found: dict[int, Issue] = {}
    cases = _run_cases(model) if ran is None else [ran]
    for case in cases:
        inflow = _inflows(model, graph, case)
        for index, component in graph.nodes:
            if index in found:
                continue
            issue = None
            if component.type == "server":
                issue = _load_issue(model, graph, index, component, inflow[component.id], case)
            elif component.type == "resource_pool":
                issue = _pool_load_issue(model, graph, index, component, inflow, case)
            if issue is not None:
                found[index] = issue
    return [found[index] for index in sorted(found)]


def _schedule_segments(
    model: Model, graph: _Graph, target: Component, nominal: Fraction, case: _Case
) -> list[tuple[Fraction, Fraction]] | None:
    """``_shift_segments`` of the one schedule on ``target``; under ``opening_hours`` all its
    units for the share of the time that they are open, and none for the rest (#823)."""
    schedule = graph.schedules[target.id][0]
    if schedule.type != OPENING_HOURS:
        return _shift_segments(model, schedule, nominal, case)
    share = _open_share(model, graph, target, case)
    return None if share is None else [(share, nominal), (1 - share, _NONE)]


def _shift_segments(
    model: Model, schedule: Component, nominal: Fraction, case: _Case
) -> list[tuple[Fraction, Fraction]] | None:
    """The scheduled capacity as (share of the time, capacity) pieces over the first ``period``
    of the run, or over the run when that is shorter (a day shift in a run of one shift is
    never off), which is the longest experiment unless the case names one: the sum of the
    shifts covering each instant, at most ``nominal`` (spec 2 "Schedule"). ``None`` when a
    value cannot be read or the shifts do not lie within a period above 0 s (E123 then)."""
    period_spec = PROCESS_TYPES["schedule"].setting("period")
    assert period_spec is not None and isinstance(period_spec.default, Quantity)
    period = _exact(
        model,
        _scalar(schedule.settings.get("period", period_spec.default)),
        "quantity",
        case,
        Dimension.TIME,
    )
    shifts = schedule.settings["shifts"]
    assert isinstance(shifts, tuple)
    spans: list[tuple[Fraction, Fraction, Fraction]] = []
    for shift in shifts:
        assert isinstance(shift, Mapping)
        start = _exact(model, _scalar(shift["start"]), "quantity", case, Dimension.TIME)
        end = _exact(model, _scalar(shift["end"]), "quantity", case, Dimension.TIME)
        units = _exact(model, _scalar(shift.get("capacity", 1)), "integer", case, None)
        if period is None or start is None or end is None or units is None:
            return None
        if not 0 <= start < end <= period or units < 0:
            return None
        spans.append((start, end, units))
    if period is None or period <= 0:
        return None
    horizon = _horizon(model, period, case)
    moves: defaultdict[Fraction, Fraction] = defaultdict(Fraction)
    for start, end, units in spans:
        moves[start] += units
        moves[end] -= units
    edges = sorted({_NONE, horizon, *(at for at in moves if at < horizon)})
    levels = itertools.accumulate(moves.get(at, _NONE) for at in edges)
    return [
        ((high - low) / horizon, min(nominal, level))
        for (low, high), level in zip(itertools.pairwise(edges), levels, strict=False)
    ]


def _age_cycle(
    distribution: Distribution, fields: Mapping[str, Fraction], age: Fraction, replacing: Fraction
) -> tuple[Fraction, Fraction, Fraction] | None:
    """For a life X of ``distribution`` replaced at ``age``: E[min(X, age)], the mean time
    up in a cycle, P(X < age), the chance the cycle ends in a failure, and P(X >= age), each
    kept apart (age replacement as a renewal-reward process: Barlow and Proschan, chapter
    4). ``None`` for a
    distribution other than constant, uniform or exponential."""
    if distribution.dist == "constant":
        value = fields["value"]
        return (value, Fraction(1), Fraction(0)) if value < age else (age, Fraction(0), Fraction(1))
    if distribution.dist == "uniform":
        low, high = fields["min"], fields["max"]
        if high <= low:  # E160 when below; equal is the constant ``low``
            return (low, Fraction(1), Fraction(0)) if low < age else (age, Fraction(0), Fraction(1))
        if age <= low:
            return age, Fraction(0), Fraction(1)
        if age >= high:
            return (low + high) / 2, Fraction(1), Fraction(0)
        width = high - low
        failed = (age - low) / width
        return low + (width**2 - (high - age) ** 2) / (2 * width), failed, 1 - failed
    if distribution.dist == "exponential" and fields["mean"] > 0:
        failed, survived = _failed_before(age / fields["mean"], replacing / fields["mean"])
        return fields["mean"] * failed, failed, survived
    return None


#: Below this ratio of age to mean life, 1 - exp(-r) is summed exactly as r - r^2/2 + r^3/6:
#: the next term is below r^4/24, under a float's precision relative to r.
_SERIES_BELOW = Fraction(1, 100_000)


#: A survival whose part of the down share, survival times the replacement over the mean
#: life, is below 2^-1200 is taken as 0: far below any float, so it cannot move a
#: comparison of means built from floats (review of PR #388).
_NEGLIGIBLE_LOG = 1200 * math.log(2)


def _ln(value: Fraction) -> float:
    """The natural log of a positive fraction, from its whole numerator and denominator, so
    it neither overflows nor underflows."""
    return math.log(value.numerator) - math.log(value.denominator)


def _failed_before(ratio: Fraction, weight: Fraction) -> tuple[Fraction, Fraction]:
    """P(X < age) = 1 - exp(-ratio) and P(X >= age) = exp(-ratio) for an exponential life,
    ratio = age / mean, each kept apart so neither is lost by rounding the other (reviews
    of PR #388): a small ratio by its series, exactly; otherwise the survival as a power of
    a float ``exp`` of a part of the ratio no larger than 700, which a float holds to full
    precision. ``weight`` is the replacement over the mean life, by which the survival enters
    the down share: the survival is taken as 0 only where that product is below 2^-1200,
    a bound from the cycle's own inputs."""
    if ratio < _SERIES_BELOW:
        failed = ratio - ratio**2 / 2 + ratio**3 / 6
        return failed, 1 - failed
    if ratio <= 700:  # each from its own float function, both to full precision
        shown = float(ratio)
        return Fraction(-math.expm1(-shown)), Fraction(math.exp(-shown))
    # Beyond 700 the survival is below 1e-304 of a cycle's uptime; it still counts where
    # the replacement is long enough to bring it into the down share.
    limit = Fraction(max(700.0, _ln(weight) + _NEGLIGIBLE_LOG)) if weight > 0 else Fraction(700)
    if ratio > limit:
        return Fraction(1), Fraction(0)
    parts = math.ceil(ratio / 700)
    survived = Fraction(math.exp(-float(ratio / parts))) ** parts
    return 1 - survived, survived


def _down_share(model: Model, failure: Component, case: _Case) -> Fraction | None:
    """The share of time one unit of a failure process is down: mean time down over mean
    cycle, an alternating renewal process on calendar time (spec 2 "Failure"); with
    ``preventive``, the cycle ends at a failure or at the replacement age, whichever comes
    first (review of PR #388). ``None`` when a mean cannot be known."""
    up, down = (failure.settings[name] for name in ("time_to_failure", "time_to_repair"))
    assert isinstance(up, Distribution) and isinstance(down, Distribution)
    up_mean = _mean(model, up, Dimension.TIME, case)
    down_mean = _mean(model, down, Dimension.TIME, case)
    if up_mean is None or down_mean is None:
        return None
    preventive = failure.settings.get("preventive")
    if isinstance(preventive, Mapping):
        age = _exact(model, _scalar(preventive["age"]), "quantity", case, Dimension.TIME)
        duration = preventive["duration"]
        assert isinstance(duration, Distribution)
        fields = _fields(model, up, Dimension.TIME, case)
        replacing = _mean(model, duration, Dimension.TIME, case)
        cycle = None
        if age is not None and age > 0 and fields is not None:  # E123 otherwise
            cycle = _age_cycle(up, fields, age, replacing if replacing is not None else Fraction(0))
        if cycle is None or replacing is None:
            return None
        up_mean, failed, survived = cycle
        down_mean = failed * down_mean + survived * replacing
    if up_mean + down_mean <= 0:
        return None
    return down_mean / (up_mean + down_mean)


def _down_shares(
    model: Model, failures: Sequence[Component], nominal: Fraction, case: _Case
) -> list[tuple[Fraction, Fraction]] | None:
    """The down share of each failure's processes and how many it runs: one, or one per unit
    of ``nominal`` capacity with ``per_unit`` (#357), counted, not listed, since a capacity
    has no upper bound (review of PR #388). ``None`` when a share cannot be known."""
    shares: list[tuple[Fraction, Fraction]] = []
    for failure in failures:
        share = _down_share(model, failure, case)
        if share is None:
            return None
        shares.append((share, nominal if failure.settings.get("per_unit") is True else Fraction(1)))
    return shares


def _slowed_speed(model: Model, failures: Sequence[Component], case: _Case) -> Fraction | None:
    """The ``speed`` of a block's failure, 0 without one (E125 allows one failure per
    target); ``None`` when it cannot be known, or with ``preventive``, whose downtime is a
    full stop while a repair is slowed (#356)."""
    speeds = [failure.settings.get("speed") for failure in failures]
    given = [speed for speed in speeds if speed is not None]
    if not given:
        return Fraction(0)
    if len(failures) != 1 or "preventive" in failures[0].settings:
        return None
    return _exact(model, _scalar(given[0]), "number", case, None)


def _present_share(model: Model, component: Component, case: _Case) -> Fraction | None:
    """The mean share of a pool's units that are there: 1 less the ``probability`` of its
    ``absenteeism`` (#782), 1 for any other block; ``None`` when it cannot be known."""
    absence = component.settings.get("absenteeism")
    if not isinstance(absence, Mapping):
        return Fraction(1)
    absent = _exact(model, _scalar(absence["probability"]), "number", case, None)
    return None if absent is None or not 0 <= absent <= 1 else 1 - absent


def _mean_capacity(
    model: Model, graph: _Graph, component: Component, case: _Case
) -> tuple[Fraction, bool] | None:
    """``_mean_on_shift`` less the units absent: a pool, the only block with
    ``absenteeism``, is never a failure's target, so the mean is the scheduled one times the
    share there."""
    share = _present_share(model, component, case)
    found = _mean_on_shift(model, graph, component, case)
    if share is None or found is None:
        return None
    return found[0] * share, found[1] or share < 1


def _mean_on_shift(
    model: Model, graph: _Graph, component: Component, case: _Case
) -> tuple[Fraction, bool] | None:
    """The mean available capacity of a server or pool, and whether a schedule or failure
    reduced it from ``capacity`` (#73): the time average over the schedule's period of
    E[min(scheduled, capacity - failed units)], or E[max(scheduled - failed units, 0)] when
    the ``crew`` ``stays`` (#809), the failures independent of the schedule and of each other
    (spec 2 "Schedule", "Failure"). ``None`` when it cannot be known, or when
    two schedules or two failures target the block."""
    nominal = _exact(model, _scalar(component.settings["capacity"]), "integer", case, None)
    schedules = graph.schedules.get(component.id, ())
    failures = graph.failures.get(component.id, ())
    if nominal is None or nominal < 1 or len(schedules) > 1 or len(failures) > 1:  # E125
        return None
    segments = [(Fraction(1), nominal)]
    if schedules:
        found = _schedule_segments(model, graph, component, nominal, case)
        if found is None:
            return None
        segments = found
    shares = _down_shares(model, failures, nominal, case)
    speed = _slowed_speed(model, failures, case)
    if shares is None or speed is None or _may_stop(model, failures, shares, case):
        return None
    if not schedules:  # never more failed units than units
        # A slowed unit still gives ``speed`` of a unit (#356).
        lost = sum((share * count for share, count in shares), Fraction(0)) * (1 - speed)
        return nominal - lost, bool(failures)
    moves = _crew_moves(failures)
    processes = sum((count for _, count in shares), Fraction(0))
    if speed > 0 or processes > (_MOST_PROCESSES if moves else 1):
        # A crew that stays works past its shift on a repaired unit, by an unknown time.
        return None
    weights, there = _down_weights(shares), int(nominal)
    # In whole numbers, with one division for each number of units on shift: the weights are
    # long, and scenarios and shifts repeat this (review of #809).
    working = {
        units: sum(
            weight * max(min(units, there - failed) if moves else units - failed, 0)
            for failed, weight in enumerate(weights)
        )
        for units in dict.fromkeys(int(units) for _, units in segments)
    }
    whole = sum(weights)
    mean = sum((part * Fraction(working[int(units)], whole) for part, units in segments), _NONE)
    return mean, True


def _crew_moves(failures: Sequence[Component]) -> bool:
    """Whether a failure acts on the block and its ``crew`` moves to working units (#809)."""
    return any(failure.settings.get("crew", "moves") == "moves" for failure in failures)


def _may_stop(
    model: Model,
    failures: Sequence[Component],
    shares: Sequence[tuple[Fraction, Fraction]],
    case: _Case,
) -> bool:
    """Whether a ``stop_at_failed`` (#809) can stop the block, or cannot be known. What such a
    block can do is then not worked out: the items in service at a stop finish, so it does
    more than its mean available capacity says."""
    for failure, (_, processes) in zip(failures, shares, strict=True):
        given = failure.settings.get("stop_at_failed")
        if given is not None:
            stop = _exact(model, _scalar(given), "integer", case, None)
            if stop is None or stop <= processes:
                return True
    return False


def _down_weights(shares: Sequence[tuple[Fraction, Fraction]]) -> list[int]:
    """The chance of each number of units down at once, from 0, as whole numbers whose sum
    stands for 1: a binomial for the processes of the block's failure, 0 without one. The
    share of several processes is taken to nine figures: raised to a power of up to
    ``_MOST_PROCESSES``, one from floats would take seconds (review of #809)."""
    if not shares:
        return [1]
    [(share, count)] = shares
    if count > 1:
        share = share.limit_denominator(10**9)
    processes, down, up = int(count), share.numerator, share.denominator - share.numerator
    return [
        math.comb(processes, failed) * down**failed * up ** (processes - failed)
        for failed in range(processes + 1)
    ]


def _capacity_text(graph: _Graph, component: Component, mean: Fraction) -> str:
    changers = [*graph.schedules.get(component.id, ()), *graph.failures.get(component.id, ())]
    names = [f"{changer.type.replace('_', ' ')} {_quote(changer.id)}" for changer in changers]
    if "absenteeism" in component.settings:
        names.append("its 'absenteeism'")
    if not names:
        return f"its 'capacity' of {_figures(mean)}"
    return f"its mean available capacity of {_figures(mean)} (under {', '.join(names)})"


def _service_mean(model: Model, server: Component, case: _Case) -> Fraction | None:
    """A server's mean service time in the long run; ``None`` when it cannot be known. With a
    ``learning_rate`` below 1 it is 0, which the times fall towards however long the first
    (#781): such a server loads neither itself nor its pool, but what else loads the pool, or
    a capacity of 0, still grows a queue (review of PR 869). With a ``service_factor`` it is
    counted as 0 too, the least it can be: it depends on the items (#1168)."""
    if "service_factor" in server.settings:
        return Fraction(0)
    learns = _learns(model, server, case)
    if learns is not False:
        return None if learns is None else Fraction(0)
    least, one = _type_means(model, server, case)
    return least if one else None


def _least_service_mean(
    model: Model, server: Component, case: _Case
) -> tuple[Fraction | None, bool]:
    """``_service_mean``, or the least of a server's item types where they differ, and whether
    it is that (#1164)."""
    mean = _service_mean(model, server, case)
    if mean is not None or _learns(model, server, case) is not False:
        return mean, False
    return _type_means(model, server, case)[0], True


def _type_means(model: Model, server: Component, case: _Case) -> tuple[Fraction | None, bool]:
    """The least mean service time of a server's item types, ``None`` when one cannot be known,
    and whether it is the mean of every item: how many come of each type is not worked out, and
    set-ups come on top of it (#1164)."""
    service = server.settings["service"]
    assert isinstance(service, Distribution)
    if "service_factor" in server.settings:  # it depends on the items (#1168)
        return None, False
    means = [_mean(model, service, Dimension.TIME, case)]
    types = server.settings.get("types")
    each = types["each"] if isinstance(types, Mapping) else {}
    assert isinstance(each, Mapping)
    for entry in each.values():
        assert isinstance(entry, Mapping)
        own = entry.get("service")
        if isinstance(own, Distribution):
            means.append(_mean(model, own, Dimension.TIME, case))
    known = [mean for mean in means if mean is not None]
    return min(known) if len(known) == len(means) else None, len(set(means)) == 1


def _learns(model: Model, server: Component, case: _Case) -> bool | None:
    """Whether a server's ``learning_rate`` is below 1; ``None`` when it cannot be known."""
    given = server.settings.get("learning_rate")
    if given is None:
        return False
    rate = _exact(model, _scalar(given), "number", case, None)
    return None if rate is None else rate < 1


def _shift_units(
    model: Model, graph: _Graph, target: Component, case: _Case
) -> tuple[Component, list[Fraction]] | None:
    """The one schedule on ``target`` and each of its shifts' ``capacity``, the target's own
    under ``opening_hours``; ``None`` without one, or when a capacity cannot be read (an error
    says so)."""
    schedules = graph.schedules.get(target.id, ())
    if len(schedules) != 1:
        return None
    shifts = schedules[0].settings["shifts"]
    if schedules[0].type == OPENING_HOURS:
        shifts = (target.settings,)
    assert isinstance(shifts, tuple)
    units: list[Fraction] = []
    for shift in shifts:
        assert isinstance(shift, Mapping)
        found = _exact(model, _scalar(shift["capacity"]), "integer", case, None)
        if found is None:
            return None
        units.append(found)
    return schedules[0], units


def _more_capacity(model: Model, graph: _Graph, component: Component, case: _Case) -> str:
    """The setting to raise for ``component`` to have more units on shift, which are the
    smaller of its ``capacity`` and the shift's (#803): the start of W201's hint."""
    name = _quote(component.id)
    capacity = _exact(model, _scalar(component.settings["capacity"]), "integer", case, None)
    found = _shift_units(model, graph, component, case)
    if found is None or capacity is None or max(found[1], default=capacity) > capacity:
        return f"Raise the 'capacity' of {name}"
    schedule = _quote(found[0].id)
    if found[0].type == OPENING_HOURS:
        # Longer hours bring more items too where they open a source (#823).
        feeds = any(
            graph.by_id[target].type == "source"
            for target, each in graph.schedules.items()
            if any(one.id == found[0].id for one in each)
        )
        share = _open_share(model, graph, component, case)
        longer = "" if feeds or share is None or share >= 1 else ", make the opening hours longer"
        return f"Raise the 'capacity' of {name}{longer}"
    if not found[1]:
        return f"Add a shift to schedule {schedule}"
    segments = _schedule_segments(model, graph, component, capacity, case) or []
    off = min(found[1]) > 0 and any(units == 0 for _, units in segments)
    longer = ", make the shifts longer" if off else ""
    if min(found[1]) < capacity:
        return (
            f"Raise the 'capacity' of the shifts in schedule {schedule} that are below "
            f"{_figures(capacity, 15)}{longer}"
        )
    return (
        f"Raise the 'capacity' of {name} and of the shifts in schedule {schedule} together{longer}"
    )


def shift_capacity_issues(model: Model) -> list[Issue]:
    """W206 (#803) for a ``schedule`` whose shifts all have a ``capacity`` below its
    target's, or one of whose shifts asks for more than its target has: the units on shift
    are the smaller of the two (spec 2 "Schedule"), so the rest of the larger number does
    nothing, unless they are spare units a crew moves to when others fail (#809). Checked with
    the parameters at their ``value`` and in each scenario; the first case that fails is
    named."""
    graph = _graph(model)
    cases = _run_cases(model)
    issues: list[Issue] = []
    for index, component in graph.nodes:
        target = component.settings.get("target") if component.type == "schedule" else None
        block = graph.by_id.get(target) if isinstance(target, str) else None
        if block is None or block.type not in ("server", "resource_pool"):
            continue
        for case in cases:
            issue = _shift_capacity_issue(model, graph, index, block, case)
            if issue is not None:
                issues.append(issue)
                break
    return issues


def _shift_capacity_issue(
    model: Model, graph: _Graph, index: int, block: Component, case: _Case
) -> Issue | None:
    capacity = _exact(model, _scalar(block.settings["capacity"]), "integer", case, None)
    found = _shift_units(model, graph, block, case)
    if capacity is None or found is None:
        return None
    schedule, units = found
    most = max(units, default=Fraction(0))
    if most == capacity or capacity < 1 or min(units, default=0) < 0:  # E123 below those
        return None
    if to_float(most) is None or to_float(capacity) is None:  # E123 beyond the floats
        return None
    name, shifts = _quote(block.id), f"the 'shifts' of schedule {_quote(schedule.id)}"
    if 0 < most < capacity and _crew_moves(graph.failures.get(block.id, ())):
        return None  # the units off shift take over from failed ones (#809)
    if most < capacity:
        message = (
            f"The 'capacity' of {name} is {_figures(capacity, 15)}, but {shifts} put at most "
            f"{_figures(most, 15)} to work{case.text}, so the rest never work."
        )
        hint = f"Raise the 'capacity' of the shifts, or lower that of {name}."
        if not units:
            hint = f"Add a shift to schedule {_quote(schedule.id)}."
    else:
        message = (
            f"One of {shifts} asks for {_figures(most, 15)}, but the 'capacity' of {name} is "
            f"{_figures(capacity, 15)}{case.text}, so only {_figures(capacity, 15)} can work."
        )
        hint = f"Raise the 'capacity' of {name}, or lower that of the shift."
    return _issue("W206", ("components", index, "params", "shifts"), message, hint, schedule.id)


def _load_issue(
    model: Model,
    graph: _Graph,
    index: int,
    component: Component,
    inflow: _Flow | None,
    case: _Case,
) -> Issue | None:
    settings = component.settings
    rate = _total(inflow)
    if _bounded(settings) or rate is None or rate == 0:
        # No item arrives: no queue, even where a schedule leaves no unit (review of #159).
        return None
    capacity = _mean_capacity(model, graph, component, case)
    mean, is_least = _least_service_mean(model, component, case)
    of_types = ", that of its quickest item type" if is_least else ""
    if capacity is None or mean is None or not _overloaded(rate * mean, capacity[0], case):
        return None
    name = _quote(component.id)
    learnt = ""
    if "service_factor" in settings:
        learnt = ", counted as 0 since its items decide it"
    elif _learns(model, component, case):
        learnt = ", counted as 0 since it learns"
    return _issue(
        "W201",
        ("components", index),
        f"The mean arrival rate at {name} ({_rate_text(rate)}) times its mean "
        f"service time ({_duration(mean)}{learnt}{of_types}) is {_figures(rate * mean)}, "
        f"which is at least {_capacity_text(graph, component, capacity[0])}, and its queue is "
        f"unlimited, so the queue will grow without limit{case.text}.",
        f"{_more_capacity(model, graph, component, case)}, shorten its service time, or send "
        "less work to it.",
        component.id,
    )


def _pool_load(
    model: Model,
    pool: str,
    servers: Sequence[Component],
    inflow: Mapping[str, _Flow | None],
    case: _Case,
) -> tuple[Fraction, Fraction, str] | None:
    """The units of ``pool`` that ``servers`` need on average, the items they get per second and
    what is to be said of their item types; ``None`` where one cannot be known."""
    load = arrivals = Fraction(0)
    of_types = ""
    for server in servers:
        rate = _total(inflow[server.id])
        mean, is_least = _least_service_mean(model, server, case)
        of_types = "; with item types, of the quickest" if is_least else of_types
        units = _units_taken(model, server, pool, case)
        if rate is None or mean is None or units is None:
            return None
        load += rate * mean * units
        arrivals += rate
    return load, arrivals, of_types


def _pool_load_issue(
    model: Model,
    graph: _Graph,
    index: int,
    pool: Component,
    inflow: Mapping[str, _Flow | None],
    case: _Case,
) -> Issue | None:
    """W201 for a pool whose servers' loads (mean arrival rate times mean service time, and
    times the units each item takes; #924) add up to at least its mean capacity while one of
    them has an unlimited queue: each item holds its pool units for its service (spec 2 "Pool";
    #73). Silent where items keep a unit for longer than a service."""
    servers = [
        component
        for _, component in graph.nodes
        if component.type == "server" and pool.id in pool_units(component.settings)
    ]
    if any(pool.id in _kept_by(server) for server in servers):
        return None
    if not servers or all(_bounded(server.settings) for server in servers):
        return None
    if any("patience" in server.settings for server in servers):
        # Items that renege leave before they ask for a pool unit: the demand that reaches
        # the pool is unknown (review of PR #386).
        return None
    found = _pool_load(model, pool.id, servers, inflow, case)
    capacity = _mean_capacity(model, graph, pool, case)
    if found is None:
        return None
    load, arrivals, of_types = found
    if capacity is None or arrivals == 0 or not _overloaded(load, capacity[0], case):
        # No item reaches the pool's servers: no queue (review of #159).
        return None
    name = _quote(pool.id)
    users = ", ".join(_quote(server.id) for server in servers)
    scaled = [server for server in servers if "service_factor" in server.settings]
    learning = [each for each in servers if each not in scaled and _learns(model, each, case)]
    several = ", times its units for an item" if any("pools" in s.settings for s in servers) else ""
    learnt = "".join(
        f"; {', '.join(_quote(server.id) for server in counted)} counted as 0 {why}"
        for counted, why in ((learning, "for learning"), (scaled, "as the items decide it"))
        if counted
    )
    return _issue(
        "W201",
        ("components", index),
        f"The servers that use the pool {name} ({users}) together need {_figures(load)} of "
        f"its units on average (each server's mean arrival rate times its mean service "
        f"time{several}, added up{learnt}{of_types}), which is at least "
        f"{_capacity_text(graph, pool, capacity[0])}, so their queues will grow "
        f"without limit{case.text}.",
        f"{_more_capacity(model, graph, pool, case)}, shorten the servers' service times, or "
        "send less work to them.",
        pool.id,
    )


#: W202's bound (#69, M2-1): a ``normal`` with more than this share of its samples below
#: zero, that is with ``mean`` below about 2.326 times ``sd``, is reported.
CLIPPED_SHARE = 0.01


def clipping_issues(model: Model) -> list[Issue]:
    """W202 for a ``normal`` distribution with more than ``CLIPPED_SHARE`` (1%) of its
    samples below zero, which are set to zero (spec 1 "Distributions"; #69). Checked with
    the parameters at their ``value`` and in each scenario; the first case that fails is
    named. A normal with an ``sd`` not above zero (E160) or a reference with E150 or E152
    is not checked."""
    issues: list[Issue] = []
    cases = _run_cases(model)
    for index, component in enumerate(model.components):
        _, uses, _ = _setting_values(index, component)
        for use in uses:
            if use.distribution.dist != "normal":
                continue
            for case in cases:
                fields = _fields(model, use.distribution, use.dimension, case)
                if fields is None:
                    break
                mean, sd = fields["mean"], fields["sd"]
                if sd <= 0 or _normal_below_zero(_admitted(mean), _admitted(sd)) <= CLIPPED_SHARE:
                    continue
                issues.append(_clipping_issue(use, _admitted(mean), _admitted(sd), case))
                break
    return issues


def _clipping_issue(use: _Use, mean: float, sd: float, case: _Case) -> Issue:
    below = 100 * _normal_below_zero(mean, sd)
    share = f"{below:.0f}" if below >= 10 else f"{below:.2g}"
    # Not a Fraction: with `mean` and `sd` near the largest float, the clipped mean is
    # infinite (review of PR #10).
    raised = _duration(_clipped_normal_mean(mean, sd), 3)
    return _issue(
        "W202",
        use.at,
        f"The 'normal' distribution in {use.where} has a 'mean' ({_duration(mean, 3)}) "
        f"and an 'sd' ({_duration(sd, 3)}){case.text} that put about {share}% of its "
        f"samples below zero; they are set to zero, which raises its mean to {raised}.",
        "Use a 'mean' of at least 2.33 times the 'sd', or a distribution that is never "
        "negative, such as 'lognormal' with the same mean and sd.",
        use.component,
    )


def failure_capacity_issues(model: Model) -> list[Issue]:
    """W203 (#84; D13, M4-34) for a ``failure`` whose target server has a ``capacity``
    above 1: one failure block takes one unit down at a time (spec 2 "Failure"), so the
    other units keep working while it is down; silent with a ``stop_at_failed`` of 1, which
    stops them (#809). Checked with the parameters at their
    ``value`` and in each scenario; the first case that fails is named. A target that is
    not a server, or a capacity that cannot be read, is not checked (an error says so)."""
    servers = {
        component.id: component
        for component in reversed(model.components)
        if component.type == "server"
    }
    cases = _run_cases(model)
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        target = component.settings.get("target") if component.type == "failure" else None
        server = servers.get(target) if isinstance(target, str) else None
        if server is None or component.settings.get("per_unit") is True:  # #357: each unit
            continue
        for case in cases:
            capacity = _exact(model, _scalar(server.settings["capacity"]), "integer", case, None)
            if capacity is None or capacity <= 1:
                continue
            stop = component.settings.get("stop_at_failed")
            if stop is not None and _exact(model, _scalar(stop), "integer", case, None) == 1:
                continue  # the one unit down stops the others too (#809)
            issues.append(_failure_capacity_issue(index, component, server, capacity, case))
            break
    return issues


def _failure_capacity_issue(
    index: int, failure: Component, server: Component, capacity: Fraction, case: _Case
) -> Issue:
    name = _quote(server.id)
    return _issue(
        "W203",
        ("components", index, "params", "target"),
        f"The 'target' of failure {_quote(failure.id)} is {name}, whose 'capacity' is "
        f"{_figures(capacity)}{case.text}: a failure takes one unit down at a time, so the "
        "other units keep working while it is down.",
        "To have each unit fail on its own, set the failure's 'per_unit' to true.",
        failure.id,
    )


def stop_issues(model: Model) -> list[Issue]:
    """W208 (#809) for a ``failure`` whose ``stop_at_failed`` is more units than it can have
    down at once, so its target never stops: one, or with ``per_unit`` the target's
    ``capacity``. Checked with the parameters at their ``value`` and in each scenario; the
    first case that fails is named."""
    servers = {
        component.id: component
        for component in reversed(model.components)
        if component.type == "server"
    }
    cases = _run_cases(model)
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        given = component.settings.get("stop_at_failed") if component.type == "failure" else None
        server = servers.get(str(component.settings.get("target")))
        if given is None or server is None:
            continue
        per_unit = component.settings.get("per_unit") is True
        for case in cases:
            stop = _exact(model, _scalar(given), "integer", case, None)
            capacity = _exact(model, _scalar(server.settings["capacity"]), "integer", case, None)
            if stop is None or capacity is None or stop <= (capacity if per_unit else 1):
                continue
            issues.append(_stop_issue(index, component, server, (stop, capacity), case))
            break
    return issues


def unused_parameter_issues(model: Model) -> list[Issue]:
    """W209 (#887) for each parameter that a scenario or a search changes and no component uses:
    every option is then the same model."""
    plan = model.declared
    used = {item.target for item in model_references(model) if item.kind == "parameter"}
    used |= frozenset() if plan is None else used_parameters(plan)
    user, place = (
        ("block", "the setting it stands for, or take it out of the experiment")
        if plan is None
        else ("number of the plan", "the number it stands for, or take it out of the scenario")
    )
    changed: dict[str, str] = {}
    for _, owner, scenarios in scenario_lists(model):
        for scenario in scenarios:
            for name in scenario.set:
                changed.setdefault(name, f"Scenario {_quote(scenario.id)} of {owner}")
    for experiment in model.experiments:
        of = f"of experiment {_quote(experiment.id)}"
        for name in experiment.search.variables if experiment.search else ():
            changed.setdefault(name, f"The search {of}")
    return [
        _issue(
            "W209",
            ("parameters", name),
            f"{changed[name]} changes {_quote(name)}, which no {user} uses, so it makes no "
            "difference to the results.",
            f"Use {_quote(name)} in {place}.",
        )
        for name in model.parameters
        if name in changed and name not in used
    ]


def _stop_issue(
    index: int,
    failure: Component,
    server: Component,
    numbers: tuple[Fraction, Fraction],
    case: _Case,
) -> Issue:
    stop, capacity = numbers
    name = _quote(server.id)
    if failure.settings.get("per_unit") is True:
        units = _figures(capacity, 15)
        most, hint = f"{name} has {units}", f"at most {units}"
    else:
        most = "a failure without 'per_unit' takes down one at a time"
        hint = "1, or set 'per_unit' to true so that each unit fails on its own"
    return _issue(
        "W208",
        ("components", index, "params", "stop_at_failed"),
        f"The 'stop_at_failed' of failure {_quote(failure.id)} is {_figures(stop, 15)}{case.text}, "
        f"but {most}, so {name} never stops.",
        f"Set 'stop_at_failed' to {hint}.",
        failure.id,
    )


def _units_taken(model: Model, server: Component, pool: str, case: _Case) -> Fraction | None:
    """How many units of ``pool`` an item at ``server`` is served with (#924)."""
    return _exact(model, _scalar(pool_units(server.settings)[pool]), "integer", case, None)


def _kept_by(server: Component) -> tuple[str, ...]:
    """The pools whose units an item keeps after ``server`` (#924)."""
    kept = server.settings.get("keep", ())
    return tuple(map(str, kept)) if isinstance(kept, tuple) else ()


def _keeps_waiting(model: Model, component: Component, case: _Case) -> bool:
    """Whether a finished item can wait for ever for room in ``component``: a blocking
    ``queue`` or a server with a ``queue_capacity``, unless ``patience`` empties its line."""
    settings = component.settings
    if component.type == "queue":
        return settings.get("on_full") != "discard" and "patience" not in settings
    if component.type != "server" or "queue_capacity" not in settings:
        return False
    places = _exact(model, _scalar(settings["queue_capacity"]), "integer", case, None)
    return places is not None and ("patience" not in settings or places < 1)


#: How many blocks on from a server W213 looks for its pool, so that a long line of servers is
#: read in a time that grows as its length.
_FARTHEST = 50


@dataclass(frozen=True)
class _Keeper:
    """A server whose finished items can keep their pool units: the blocks from the next one to
    the first server that needs the same pool, each of which can refuse an item."""

    index: int
    server: Component
    way: tuple[Component, ...]

    @property
    def after(self) -> Component:
        return self.way[-1]


def _keeper(
    graph: _Graph, pool: str, index: int, server: Component, keeps: Callable[[str], bool]
) -> _Keeper | None:
    """What ``server`` can lock ``pool`` with; ``None`` when an item always has somewhere to go
    before a server of the same pool."""
    way: list[Component] = []
    for _ in range(_FARTHEST):
        after = graph.beyond(way[-1].id if way else server.id)
        if after is None or not keeps(after):
            return None
        way.append(graph.by_id[after])
        if way[-1].type == "server" and pool in pool_units(way[-1].settings):
            return _Keeper(index, server, tuple(way))
    return None


def locking_pool_issues(model: Model) -> list[Issue]:
    """W213 (#810) for a ``resource_pool`` whose every unit can be kept by finished items that
    wait for room at a block that needs a unit of the same pool: then none of them moves again
    (spec 2 "Pool", "Blocking"). One for each pool, at the first such server's ``pool``; silent
    when the pool has enough units (``_enough``). Checked with the parameters at their ``value``
    and in each scenario; the first case that fails is named."""
    graph = _graph(model)
    pooled: dict[str, list[tuple[int, Component]]] = {}
    for index, component in graph.nodes:
        # One that gives its units back at the end of its service, or lets the item keep them,
        # holds none while the item waits for room (#924; ``kept_units``).
        if component.type != "server" or component.settings.get("release_at_end") is True:
            continue
        for name in pool_units(component.settings):
            pool = graph.by_id.get(name)
            is_kept = name in _kept_by(component)
            if pool is not None and pool.type == "resource_pool" and not is_kept:
                pooled.setdefault(pool.id, []).append((index, component))
    feeders: dict[str, set[str]] = {}
    for origin, port in graph.feeds:
        room = graph.beyond(origin, port)
        if room is not None and graph.by_id[origin].type not in PASSED_THROUGH:
            feeders.setdefault(room, set()).add(origin)
    found: dict[str, Issue] = {}
    for case in _run_cases(model) if pooled else []:

        @functools.cache
        def keeps(name: str, case: _Case = case) -> bool:
            return _keeps_waiting(model, graph.by_id[name], case)

        for name, servers in pooled.items():
            keepers = [_keeper(graph, name, *each, keeps) for each in servers if name not in found]
            issue = _lock_issue(model, graph, name, [k for k in keepers if k], feeders, case)
            if issue is not None:
                found[name] = issue
    return sorted(found.values(), key=lambda issue: int(issue.place[1]))


def _most_units(model: Model, graph: _Graph, block: Component, case: _Case) -> Fraction | None:
    """The most units of ``block`` at work at once: its ``capacity``, or its fullest shift's."""
    capacity = _exact(model, _scalar(block.settings["capacity"]), "integer", case, None)
    found = _shift_units(model, graph, block, case)
    if capacity is None or found is None:
        return capacity
    return min(capacity, max(found[1], default=Fraction(0)))


def _enough(
    model: Model,
    graph: _Graph,
    pool: str,
    keepers: Sequence[_Keeper],
    feeders: Mapping[str, set[str]],
    case: _Case,
) -> Fraction | None:
    """With how many units of ``pool`` an item that waits for some always finds them free: those
    that its ``keepers`` can have, and the most that one item asks for anywhere, since those behind
    it in the line wait too. ``None`` where one of these cannot be read.

    Fewer do in a plain line, where one block alone feeds each block on the way. Items ask for
    units in the order they move, and each that a keeper serves then moves on into a room, so the
    servers waited for must fill up too: the places of the smallest of them count for the pool,
    each with what an item had before it came. Where ways join, an item from another way can
    fill a room without that.
    """
    at_work = [_most_units(model, graph, keeper.server, case) for keeper in keepers]
    places = [_most_units(model, graph, keeper.after, case) for keeper in keepers]
    each = [_units_taken(model, keeper.server, pool, case) for keeper in keepers]
    users = [
        block
        for block in graph.by_id.values()
        if block.type == "server" and pool in pool_units(block.settings)
    ]
    wanted = [_units_taken(model, user, pool, case) for user in users]
    given = (at_work, places, each, wanted)
    read = [[n for n in numbers if n is not None] for numbers in given]
    if not keepers or any(len(a) < len(b) for a, b in zip(read, given, strict=True)):
        return None
    had = sum((n * units for n, units in zip(read[0], read[2], strict=True)), max(read[3]))
    ways = {block.id for keeper in keepers for block in keeper.way}
    is_line = all(len(feeders[name]) == 1 for name in ways)
    # An item elsewhere that asks for several can be before them and wait for more than is free.
    theirs = {block.id for keeper in keepers for block in (keeper.server, keeper.after)}
    for user, units in zip(users, read[3], strict=True):
        is_line = is_line and (units == 1 or user.id in theirs)
    # One that waits for another pool too lets others take units before it.
    is_line = is_line and all(len(pool_units(each.after.settings)) == 1 for each in keepers)
    return had - (min(read[1]) * min(read[2]) if is_line else 0)


def _lock_issue(
    model: Model,
    graph: _Graph,
    pool: str,
    keepers: Sequence[_Keeper],
    feeders: Mapping[str, set[str]],
    case: _Case,
) -> Issue | None:
    given = _most_units(model, graph, graph.by_id[pool], case)

    enough = _enough(model, graph, pool, keepers, feeders, case)
    if given is None or enough is None:
        return None
    if not 1 <= given < enough:
        return None  # a pool without a unit at work is W201's and W206's
    index, server, after = keepers[0].index, keepers[0].server, _quote(keepers[0].after.id)
    every = "the pool's one unit is" if given == 1 else f"all {_figures(given, 15)} units are"
    cure = f"give {_quote(pool)} a 'capacity' of {_figures(enough, 15)} or more"
    if any(each.type == "schedule" for each in graph.schedules.get(pool, ())):
        cure += ", its shifts too"
    return _issue(
        "W213",
        ("components", index, "params", "pool")
        if server.settings.get("pool") == pool
        else ("components", index, "params", "pools", pool),
        f"A finished item at {_quote(server.id)} keeps its unit of {_quote(pool)}, its 'pool', "
        f"until there is room at the next block, and {after}, which can be full, needs a unit of "
        f"the same pool: once {every} kept like this{case.text}, no item moves again.",
        f"Remove the 'queue_capacity' of {after}, so that items can always wait there, or {cure}.",
        server.id,
    )


def empty_model_issues(model: Model) -> list[Issue]:
    """W204 (#95; owner decision #188, option A) for a ``process`` model with no
    components: it loads, and a new project starts this way, but a run has nothing to
    simulate. A warning, not an error, so a ``/v1`` run of it still runs (F7); the Canvas
    holds Run back instead (spec 3 "Canvas behaviour")."""
    if model.domain != "process" or model.components:
        return []
    return [
        _issue(
            "W204",
            ("components",),
            "The model has no blocks: 'components' is empty, so a run has nothing to simulate.",
            "Add blocks from the palette: a source, a server and a sink connected in a line "
            "are the smallest model that runs.",
        )
    ]


# The setting that names the attribute an item is read by, per type and its word (#358).
_ATTRIBUTE_READERS = {
    "server": ("discipline", "priority", "priority_attribute"),
    "queue": ("discipline", "priority", "priority_attribute"),
    "branch": ("rule", "attribute", "attribute"),
}


def unknown_attribute_issues(model: Model) -> list[Issue]:
    """W501 (#358) for a ``priority_attribute``, a branch's ``attribute`` or that of item types
    (#1164) that no source gives: every item reads it as 0, so a priority serves first in first
    out and a branch sends every item down the route that matches 0, else its last route."""
    given = {
        str(name)
        for component in model.components
        if component.type == "source" and isinstance(component.settings.get("attributes"), Mapping)
        for name in component.settings["attributes"]  # type: ignore[union-attr]
    }
    for component in model.components:
        made = component.settings.get("set")
        if component.type == "assign" and isinstance(made, Mapping):
            given |= set(made)
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        issues += [
            _issue(
                "W501",
                ("components", index, "params", *at),
                f"No block gives the attribute {_quote(name)} that the '{at[0]}' of "
                f"{_quote(component.id)} {verb}, so every "
                "item reads it as 0.",
                f"Add {_quote(name)} to a source's 'attributes' or an assign's 'set', or correct "
                "its spelling.",
                component.id,
            )
            for at, name in _attributes_read(component)
            if name not in given
            for verb in ("name" if at[0] in ("types", "conditions") else "names",)
        ]
    return issues


def _attributes_read(component: Component) -> list[tuple[tuple[str, ...], str]]:
    """The attributes of an item that a block reads, each with the setting that names it."""
    read: list[tuple[tuple[str, ...], object]] = []
    setting, word, name_setting = _ATTRIBUTE_READERS.get(component.type, ("", "", ""))
    if setting and component.settings.get(setting) == word:
        read.append(((name_setting,), component.settings.get(name_setting)))
    types = component.settings.get("types")
    if isinstance(types, Mapping):
        read.append((("types", "attribute"), types["attribute"]))
    for spec in component_types()[component.type][1].settings:
        for path, attributes, _ in item_texts(spec, component.settings.get(spec.name)):
            read += [((spec.name, *path), name) for name in attributes]
    return [(at, name) for at, name in read if isinstance(name, str)]
