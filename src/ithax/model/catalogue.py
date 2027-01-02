"""The ``process`` type catalogue and the distribution table, kept as data.

Spec 1 "Validation": component type descriptions (settings, ports) come from the adapter's
``Capabilities``; until the process adapter exists (M2) the model layer carries the
``process`` type catalogue from spec 2 "Block reference", and at M2 the adapter's
``capabilities()`` must equal it (tested). This module is that catalogue. It holds only
data; the loader (``ithax.model.loading``) and the meaning pass read it.

Sources, all binding text:

- spec 2 "Block reference": the twelve types, their ports and settings, and the rules that
  apply across blocks (`discipline` `fifo` by default, `on_full` `block` by default,
  `period` 24 h by default);
- spec 1 "Components and ports": a source has only `out`, a sink only `in`, a branch one
  output port per entry of `routes`;
- spec 1 "Distributions": the eight distributions and their fields;
- spec 2 "Statistic definitions": the metrics each type reports (spec 1 "Metric names",
  E174), and what each is measured in (a time, a rate per second, or a plain number);
- the smallest value each number or time setting takes, and the distribution fields that
  must be above zero or in order (spec 1 "Distributions", E160), read by the meaning pass.

Where spec 2 leaves a setting's kind open, the simplest reading is taken and recorded in
``docs/DECISIONS.md`` (2026-11-06 · M1, AKS-88): counts, capacities and stock levels are
whole numbers; `first_arrival` and `timeout` are time quantities; a branch's output port
is named by its route. The smallest values are readings of the same kind (AKS-90): a
capacity, size, order quantity or `max_items` is at least 1, since a smaller one never
passes an item; a `queue_capacity`, stock level or shift capacity is at least 0; a weight
is at least 0; `first_arrival` is at least 0 s; `timeout` and `period` are above 0 s; a
branch has at least one route.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType

from ithax.model.units import Dimension, Quantity

__all__ = [
    "AGENT_TYPES",
    "DATA_FIELDS",
    "DISTRIBUTIONS",
    "MEASURE_KINDS",
    "MODEL_METRICS",
    "PROCESS_TYPES",
    "ROUTING_TYPES",
    "STEPPED_STATISTICS",
    "SYSTEM_DYNAMICS_TYPES",
    "TIME_UNITS",
    "BlockType",
    "DistributionSpec",
    "FieldKind",
    "FieldSpec",
    "MeasureKind",
    "SettingKind",
    "SettingSpec",
    "component_metrics",
    "item_types",
    "measure_kind",
    "output_ports",
]

#: Spec 5: the words of `time_unit` (`system_dynamics`).
TIME_UNITS: tuple[str, ...] = ("s", "min", "h", "d")


class SettingKind(Enum):
    """What a setting takes (spec 1 "Components and ports"; spec 2 "Block reference")."""

    NUMBER = "number"  # a plain JSON number, or a {"$param": id} reference
    QUANTITY = "quantity"  # a quantity of `dimension`, or a {"$param": id} reference
    DISTRIBUTION = "distribution"  # a distribution object of spec 1 "Distributions"
    IDENTIFIER = "identifier"  # a name: a component, a route, or a word from `choices`
    OBJECT = "object"  # an object with fixed `fields`, or keyed by another setting
    BOOLEAN = "boolean"  # true or false (a failure's `per_unit`, #357)
    EXPRESSION = "expression"  # a system dynamics expression, written as text (spec 5; #438)
    # An expression on the item, and a condition (spec 2 "Item expressions"; #1168).
    ITEM_EXPRESSION = "item_expression"
    CONDITION = "condition"


@dataclass(frozen=True)
class SettingSpec:
    """One setting of a component type, or one field of an object setting."""

    name: str
    kind: SettingKind
    required: bool
    # QUANTITY and DISTRIBUTION: the dimension of the value (of each field of a
    # distribution that is not a plain number).
    dimension: Dimension | None = None
    # NUMBER: whether only whole numbers are allowed.
    integer: bool = False
    # Any kind: the setting is an array of values of this kind.
    many: bool = False
    # IDENTIFIER: the words allowed; empty means any identifier.
    choices: tuple[str, ...] = ()
    # IDENTIFIER: the component types the name must refer to; empty for none.
    refers_to: tuple[str, ...] = ()
    # OBJECT with free keys (`values`): the component types its keys must name; empty for keys
    # that name no component (`distance_to`, by place; #627).
    keys_refer_to: tuple[str, ...] = ()
    # Whether a key is something the block needs, so that it stays when its component is removed.
    keys_needed: bool = False
    # OBJECT with fixed keys: one spec per key.
    fields: tuple[SettingSpec, ...] = ()
    # OBJECT keyed by the entries of another setting (`weights` by `routes`), with each
    # value described by `values`.
    keyed_by: str | None = None
    values: SettingSpec | None = None
    # Not required in general, but required when the setting named first holds the word
    # named second (`weights` when `rule` is `probability`).
    required_when: tuple[str, str] | None = None
    # NUMBER and QUANTITY: the smallest value allowed (in SI units for a quantity), or
    # None; with `exclusive_minimum`, the value must be above it.
    minimum: int | float | None = None
    exclusive_minimum: bool = False
    # NUMBER: the largest value allowed, or None; with `exclusive_maximum`, the value must
    # be below it (a failure's `speed`, below 1; #356).
    maximum: int | float | None = None
    exclusive_maximum: bool = False
    # `many`: the fewest entries allowed.
    min_items: int = 0
    # The default the spec states for an optional setting, if any; the loader leaves an
    # absent setting absent, and the engine applies this.
    default: str | Quantity | None = None
    # Required unless the setting named here is given (`interarrival` unless
    # `arrival_rate`; #352).
    required_unless: str | None = None
    # Settings that may not be given with this one (`arrival_rate` excludes `interarrival`
    # and `first_arrival`): each given is E123 (#352).
    excludes: tuple[str, ...] = ()
    # NUMBER and QUANTITY: whether a {"$param": id} reference is allowed (not for an
    # `arrival_rate` piece's `rate` in M19, judge decision on #359).
    takes_parameter: bool = True
    # IDENTIFIER: whether JSON null is allowed, meaning "nothing named" (a flow's `from`
    # and `to`, outside the model; spec 5, #438). A null setting is left out of the
    # loaded component.
    nullable: bool = False
    # The format minor that added the setting, for one added after format 0.3: in a file of
    # an older minor it is E100. A new setting takes the minor of
    # `ithax.model.migration.FORMAT_VERSION` (spec 1 "Versioning"; #903).
    since: str | None = None


@dataclass(frozen=True)
class BlockType:
    """One component type of the ``process`` domain."""

    name: str
    inputs: tuple[str, ...]
    # Fixed output ports; empty when there are none or when they come from a setting.
    outputs: tuple[str, ...]
    # The setting whose entries name the output ports (`routes` for a branch), or None.
    outputs_from: str | None
    settings: tuple[SettingSpec, ...]
    # Metric names after `<component id>.` (spec 2 "Statistic definitions").
    metrics: tuple[str, ...]
    # One sentence on what the type does, from spec 2 "Block reference" (its Behaviour
    # column), served by GET /v1/schema/components/{type} (spec 3; AKS-110).
    description: str = ""
    # The setting whose keys name the input ports (`parts` for an assemble, #354), or None.
    inputs_from: str | None = None
    # The setting whose entries name further measures, each with the stepped statistics
    # (spec 5 "New engine adapters"; #439): a population's `states`. None for none.
    metrics_from: str | None = None
    # The measure that each of these settings adds when it is given (spec 2 "Percentiles";
    # #819): a server's `wait_target` its `wait.within_target`.
    metrics_if: Mapping[str, str] = MappingProxyType({})
    # The measures that each of these settings adds when it is given, where they are several
    # (#1172): a `measure`'s `value` its mean, smallest, largest and total.
    metrics_with: Mapping[str, tuple[str, ...]] = MappingProxyType({})
    # The measures also reported for each of the item types a `types` setting names, as
    # `<type>.<measure>` (spec 2 "Item types"; #1164), where the component reports them at all.
    metrics_by_type: tuple[str, ...] = ()
    # The format minor that added the type, as a setting's `since` (`assemble`, #354).
    since: str | None = None

    def setting(self, name: str) -> SettingSpec | None:
        """The setting called ``name``, or ``None`` when the type has no such setting."""
        return next((spec for spec in self.settings if spec.name == name), None)


def item_types(settings: Mapping[str, object]) -> tuple[str, ...]:
    """The names of the item types that a server or a sink tells apart (spec 2 "Item types";
    #1164)."""
    types = settings.get("types")
    each = types.get("each") if isinstance(types, Mapping) else None
    return tuple(each) if isinstance(each, Mapping) else ()


def component_metrics(block: BlockType, settings: Mapping[str, object]) -> tuple[str, ...]:
    """The metric names after ``<component id>.`` of a component of ``block`` with these
    ``settings``: its type's, then those of ``metrics_if`` and ``metrics_with`` whose setting is
    given, then for
    each entry of its ``metrics_from`` setting (a population's states) the entry with each
    stepped statistic (spec 5 "Statistic definitions"; #439); then, for each item type of its
    `types`, those of ``metrics_by_type`` (#1164)."""
    given = (at for name, at in block.metrics_if.items() if settings.get(name) is not None)
    more = (
        measure
        for name, measures in block.metrics_with.items()
        if settings.get(name) is not None
        for measure in measures
    )
    metrics: tuple[str, ...] = (*block.metrics, *given, *more)
    typed = tuple(measure for measure in block.metrics_by_type if measure in metrics)
    metrics += tuple(f"{name}.{measure}" for name in item_types(settings) for measure in typed)
    entries = settings.get(block.metrics_from) if block.metrics_from else None
    if not isinstance(entries, tuple):
        return metrics
    return (
        *metrics,
        *(
            f"{entry}.{statistic}"
            for entry in entries
            if isinstance(entry, str)
            for statistic in STEPPED_STATISTICS
        ),
    )


def output_ports(block: BlockType, routes: Sequence[str]) -> tuple[str, ...]:
    """The output ports of a component of ``block``; ``routes`` are its route entries.

    Spec 1 "Components and ports": a branch has one output port per entry of its
    ``routes`` setting, named by the entry. Other types have fixed ports.
    """
    if block.outputs_from is not None:
        return tuple(routes)
    return block.outputs


def _number(
    name: str,
    *,
    required: bool = True,
    integer: bool = True,
    minimum: int = 0,
    since: str | None = None,
) -> SettingSpec:
    return SettingSpec(
        name, SettingKind.NUMBER, required, integer=integer, minimum=minimum, since=since
    )


def _time(
    name: str,
    *,
    required: bool = True,
    default: Quantity | None = None,
    above_zero: bool = False,
    since: str | None = None,
) -> SettingSpec:
    return SettingSpec(
        name,
        SettingKind.QUANTITY,
        required,
        dimension=Dimension.TIME,
        default=default,
        minimum=0,
        exclusive_minimum=above_zero,
        since=since,
    )


def _stock(name: str, *, minimum: int) -> SettingSpec:
    """A store's whole-number level that ``order_up_to`` can take the place of (#355)."""
    return SettingSpec(
        name,
        SettingKind.NUMBER,
        False,
        integer=True,
        minimum=minimum,
        required_unless="order_up_to",
    )


def _distribution(name: str, *, required_unless: str | None = None) -> SettingSpec:
    return SettingSpec(
        name,
        SettingKind.DISTRIBUTION,
        required_unless is None,
        dimension=Dimension.TIME,
        required_unless=required_unless,
    )


_DAY = Quantity(86_400.0, Dimension.TIME)

# A source's `arrival_rate` (spec 2 "Block reference"; #352, D10; judge decision on #359):
# pieces of a piecewise-constant rate over a repeating period, as a schedule's shifts.
_ARRIVAL_RATE = SettingSpec(
    "arrival_rate",
    SettingKind.OBJECT,
    False,
    fields=(
        SettingSpec(
            "pieces",
            SettingKind.OBJECT,
            True,
            many=True,
            fields=(
                _time("start"),
                _time("end"),
                SettingSpec(
                    "rate",
                    SettingKind.QUANTITY,
                    True,
                    dimension=Dimension.RATE,
                    minimum=0,
                    takes_parameter=False,
                ),
            ),
        ),
        _time("period", required=False, default=_DAY, above_zero=True),
    ),
    excludes=("interarrival", "first_arrival"),
    since="8",
)


def _word(
    name: str, choices: tuple[str, ...], default: str | None, *, since: str | None = None
) -> SettingSpec:
    required = default is None
    return SettingSpec(
        name, SettingKind.IDENTIFIER, required, choices=choices, default=default, since=since
    )


def _reference(name: str, refers_to: tuple[str, ...], *, required: bool = True) -> SettingSpec:
    return SettingSpec(name, SettingKind.IDENTIFIER, required, refers_to=refers_to)


def _pools_list(name: str) -> SettingSpec:
    return SettingSpec(
        name, SettingKind.IDENTIFIER, False, many=True, refers_to=("resource_pool",), since="23"
    )


_DISCIPLINE = ("fifo", "lifo", "priority")
# The attribute a `priority` discipline serves by, smallest first (#358).
_PRIORITY = SettingSpec(
    "priority_attribute",
    SettingKind.IDENTIFIER,
    False,
    required_when=("discipline", "priority"),
    since="16",
)


def _item_expression(name: str) -> SettingSpec:
    """An optional expression on the item (spec 2 "Item expressions"; #1168)."""
    return SettingSpec(name, SettingKind.ITEM_EXPRESSION, False, since="23")


# Each item's attributes, by name: a distribution of plain numbers each (#358).
_ATTRIBUTES = SettingSpec(
    "attributes",
    SettingKind.OBJECT,
    False,
    values=SettingSpec(
        "attribute", SettingKind.DISTRIBUTION, True, dimension=Dimension.DIMENSIONLESS
    ),
    since="16",
)

# The wait, or the time in the system, that items should be within (spec 2 "Percentiles"; #819).
_WAIT_TARGET = _time("wait_target", required=False, above_zero=True, since="23")
_SERVER_METRICS_IF = MappingProxyType(
    {
        "wait_target": "wait.within_target",
        "types": "state.setup",
        "interrupts": "interrupted",
    }
)

# How long an item waits before it leaves (spec 2 "Reneging"; #353, D11).
_PATIENCE = SettingSpec(
    "patience", SettingKind.DISTRIBUTION, False, dimension=Dimension.TIME, since="11"
)

# The learning curve's rate: the share of the first unit's time that a doubling of the
# units leaves (spec 2 "Learning curve"; #781).
_LEARNING_RATE = SettingSpec(
    "learning_rate",
    SettingKind.NUMBER,
    False,
    minimum=0,
    exclusive_minimum=True,
    maximum=1,
    since="19",
)


def _optional_time(name: str) -> SettingSpec:
    return SettingSpec(name, SettingKind.DISTRIBUTION, False, dimension=Dimension.TIME)


def _item_types(
    of_type: tuple[SettingSpec, ...], of_all: tuple[SettingSpec, ...] = ()
) -> SettingSpec:
    """The item types a block tells apart by an attribute (spec 2 "Item types"; #1164):
    ``of_type`` is what each has beside its number, ``of_all`` what holds for all."""
    each = SettingSpec(
        "type",
        SettingKind.OBJECT,
        True,
        fields=(SettingSpec("equals", SettingKind.NUMBER, True), *of_type),
    )
    return SettingSpec(
        "types",
        SettingKind.OBJECT,
        False,
        fields=(
            SettingSpec("attribute", SettingKind.IDENTIFIER, True),
            *of_all,
            SettingSpec("each", SettingKind.OBJECT, True, values=each),
        ),
        since="23",
    )


# A server's service times and set-ups by item type (#1164).
_SERVER_TYPES = _item_types(
    (
        _optional_time("service"),
        _optional_time("setup"),
        SettingSpec("setup_after", SettingKind.OBJECT, False, values=_optional_time("set-up")),
    ),
    (_optional_time("setup"),),
)

# Units of a pool absent for whole shifts (spec 2 "Absenteeism"; #782). A schedule's shifts
# take the place of `shift` (E123 for both, `absenteeism_issues`).
_ABSENTEEISM = SettingSpec(
    "absenteeism",
    SettingKind.OBJECT,
    False,
    fields=(
        SettingSpec(
            "probability",
            SettingKind.NUMBER,
            True,
            minimum=0,
            maximum=1,
            exclusive_maximum=True,
        ),
        _time("shift", required=False, default=_DAY, above_zero=True),
    ),
    since="20",
)


# Spec 2 "Statistic definitions", by component type.
def _spread(name: str) -> tuple[str, ...]:
    """The statistics of a wait or a time in the system (spec 2 "Percentiles"; #819)."""
    return tuple(f"{name}.{statistic}" for statistic in ("mean", "p50", "p90", "p95", "max"))


#: What a `measure` reports of its `value` (spec 2 "Measures"; #1172).
_VALUES = ("value.mean", "value.min", "value.max", "value.total")

_SERVER_METRICS = (
    *_spread("wait"),
    "utilization",
    "utilization.working",
    "availability",
    "scheduled_fraction",
    "queue_length.mean",
    "queue_length.max",
    "reneged",
    "state.working",
    "state.blocked",
    "state.waiting",
    "state.down",
    "state.off_shift",
    "state.idle",
)

#: The blocks that items only pass through: one has room when the block after it has, and a
#: branch counts what waits there (spec 2 "Blocking", "Branch rules"; #1172).
PASSED_THROUGH = frozenset({"assign", "measure"})

PROCESS_TYPES: Mapping[str, BlockType] = MappingProxyType(
    {
        block.name: block
        for block in (
            BlockType(
                "source",
                inputs=(),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _distribution("interarrival", required_unless="arrival_rate"),
                    _time("first_arrival", required=False),
                    _number("max_items", required=False, minimum=1),
                    _ARRIVAL_RATE,
                    _ATTRIBUTES,
                ),
                metrics=("created", "discarded"),
                description=(
                    "Creates one item, waits one interarrival time, and repeats (or, with "
                    "arrival_rate, creates items at a rate that changes over a repeating "
                    "period); the first item arrives at first_arrival, and the source stops "
                    "after max_items items."
                ),
            ),
            BlockType(
                "server",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _number("capacity", minimum=1),
                    _distribution("service"),
                    # Absent: the server's queue is unlimited (spec 2 "Server queue").
                    _number("queue_capacity", required=False),
                    _word("discipline", _DISCIPLINE, "fifo"),
                    _reference("pool", ("resource_pool",), required=False),
                    # Several pools, and units kept after the service (#924).
                    SettingSpec(
                        "pools",
                        SettingKind.OBJECT,
                        False,
                        values=_number("units", minimum=1),
                        keys_refer_to=("resource_pool",),
                        keys_needed=True,
                        since="23",
                    ),
                    _pools_list("keep"),
                    _pools_list("give_back"),
                    SettingSpec("release_at_end", SettingKind.BOOLEAN, False, since="23"),
                    _PATIENCE,
                    _PRIORITY,
                    SettingSpec("interrupts", SettingKind.BOOLEAN, False, since="23"),
                    _LEARNING_RATE,
                    _WAIT_TARGET,
                    _SERVER_TYPES,
                    _item_expression("service_factor"),
                ),
                metrics=_SERVER_METRICS,
                metrics_if=_SERVER_METRICS_IF,
                metrics_by_type=(*_spread("wait"), "wait.within_target"),
                description=(
                    "Items wait in the server's own queue, then hold one unit of capacity for one "
                    "service time; with learning_rate, each doubling of the services started "
                    "multiplies the service time by that rate; with types, each type of item, "
                    "told by an attribute, has its own service time, and a unit is set up when "
                    "it goes from one type to another; with service_factor, an expression on "
                    "the item multiplies its service time; an item is served with a unit of pool, "
                    "or with the units that pools gives for each; they go back when it moves on, "
                    "with release_at_end when its service ends, and those of a pool in keep at a "
                    "later block that has the pool in give_back; with interrupts, a more urgent "
                    "item takes the unit of a less urgent one, which goes on later."
                ),
            ),
            BlockType(
                "delay",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _distribution("time"),
                    _item_expression("time_factor"),
                    _pools_list("give_back"),
                ),
                metrics=(),
                description=(
                    "Holds each item for the sampled time, with no queue and no capacity limit; "
                    "with time_factor, an expression on the item multiplies the time; with "
                    "give_back, the item returns the shared units of those names that it kept."
                ),
            ),
            BlockType(
                "assign",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    SettingSpec(
                        "set",
                        SettingKind.OBJECT,
                        True,
                        values=SettingSpec("value", SettingKind.ITEM_EXPRESSION, True),
                    ),
                ),
                metrics=(),
                description=(
                    "Gives each item attributes, each calculated from its other attributes and the "
                    "parameters, in the order written, and passes it on at once."
                ),
                since="23",
            ),
            BlockType(
                "measure",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _item_expression("value"),
                    SettingSpec(
                        "since", SettingKind.IDENTIFIER, False, refers_to=("measure",), since="23"
                    ),
                    _time("time_target", required=False, above_zero=True, since="23"),
                ),
                metrics=("passed", "rate"),
                metrics_if=MappingProxyType({"time_target": "time.within_target"}),
                metrics_with=MappingProxyType({"value": _VALUES, "since": _spread("time")}),
                description=(
                    "Counts the items that pass, on their way; with value, reports the mean, "
                    "smallest, largest and total of an expression on each item; with since, the "
                    "time since the item last came to the measure it names."
                ),
                since="23",
            ),
            BlockType(
                "branch",
                inputs=("in",),
                outputs=(),
                outputs_from="routes",
                settings=(
                    SettingSpec("routes", SettingKind.IDENTIFIER, True, many=True, min_items=1),
                    _word(
                        "rule",
                        ("probability", "least_busy", "shortest_queue", "attribute", "condition"),
                        None,
                    ),
                    SettingSpec(
                        "weights",
                        SettingKind.OBJECT,
                        False,
                        keyed_by="routes",
                        values=_number("weight", integer=False),
                        required_when=("rule", "probability"),
                    ),
                    # `attribute` (#358): an item takes the first route whose value in
                    # `matches` equals its attribute, else the last route.
                    SettingSpec(
                        "attribute",
                        SettingKind.IDENTIFIER,
                        False,
                        required_when=("rule", "attribute"),
                        since="16",
                    ),
                    SettingSpec(
                        "matches",
                        SettingKind.OBJECT,
                        False,
                        keyed_by="routes",
                        values=SettingSpec("match", SettingKind.NUMBER, True),
                        required_when=("rule", "attribute"),
                        since="16",
                    ),
                    # `condition` (#1168): an item takes the first route whose condition
                    # holds, in the order of `routes`, else the last route.
                    SettingSpec(
                        "conditions",
                        SettingKind.OBJECT,
                        False,
                        keyed_by="routes",
                        values=SettingSpec("condition", SettingKind.CONDITION, True),
                        required_when=("rule", "condition"),
                        since="23",
                    ),
                ),
                metrics=(),
                description=(
                    "Sends each item down one of its routes: by probability, to the least busy "
                    "next block (items waiting or in service for each unit), to the shortest "
                    "queue (items waiting only), by an attribute of the item, or by conditions on "
                    "its attributes."
                ),
            ),
            BlockType(
                "queue",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _number("capacity", minimum=1),
                    _word("discipline", _DISCIPLINE, "fifo"),
                    _word("on_full", ("block", "discard"), "block"),
                    _PATIENCE,
                    _PRIORITY,
                    _WAIT_TARGET,
                ),
                metrics=(
                    "queue_length.mean",
                    "queue_length.max",
                    *_spread("wait"),
                    "discarded",
                    "reneged",
                ),
                metrics_if=MappingProxyType({"wait_target": "wait.within_target"}),
                description=("A standalone buffer, for use ahead of a batch or branch."),
            ),
            BlockType(
                "batch",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _number("size", minimum=1),
                    _time("timeout", required=False, above_zero=True),
                ),
                metrics=_spread("wait"),
                description=("Collects size items and releases them as one."),
            ),
            BlockType(
                "unbatch",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(),
                metrics=(),
                description=("Splits a batch back into its items."),
            ),
            BlockType(
                "assemble",
                inputs=(),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    SettingSpec(
                        "parts",
                        SettingKind.OBJECT,
                        True,
                        values=_number("quantity", minimum=1),
                    ),
                ),
                metrics=(),
                description=(
                    "Takes a number of parts from each input and makes one item of them, "
                    "a batch of the parts."
                ),
                inputs_from="parts",
                since="12",
            ),
            BlockType(
                "store",
                inputs=("in",),
                outputs=("out",),
                outputs_from=None,
                settings=(
                    _number("initial"),
                    _stock("reorder_point", minimum=0),
                    _stock("order_quantity", minimum=1),
                    _distribution("lead_time"),
                    # The policy (#355): periodic review, an order-up-to level in place of
                    # the quantity (and, optionally, of the reorder point), and multiples.
                    _time("review_period", required=False, above_zero=True, since="15"),
                    _number("order_up_to", required=False, minimum=1, since="15"),
                    SettingSpec("multiples", SettingKind.BOOLEAN, False, since="15"),
                ),
                metrics=(
                    "stock.mean",
                    "stockouts",
                    "orders",
                    "queue_length.mean",
                    "queue_length.max",
                ),
                description=(
                    "Each arriving item takes one unit of stock and leaves at once, or waits for a"
                    " delivery when stock is zero; an order of order_quantity is placed when stock"
                    " on hand plus on order falls to reorder_point, or, with order_up_to, an order"
                    " that lifts it to that level; review_period reviews only at its multiples."
                ),
            ),
            BlockType(
                "resource_pool",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(_number("capacity", minimum=1), _ABSENTEEISM),
                metrics=(
                    "utilization",
                    "state.working",
                    "state.blocked",
                    "state.off_shift",
                    "state.idle",
                ),
                description=(
                    "Shared staff or tools; servers name it in their pool setting; with "
                    "absenteeism, each unit is absent for a whole shift with a probability."
                ),
            ),
            BlockType(
                "schedule",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    _reference("target", ("server", "resource_pool")),
                    SettingSpec(
                        "shifts",
                        SettingKind.OBJECT,
                        True,
                        many=True,
                        fields=(_time("start"), _time("end"), _number("capacity")),
                    ),
                    _time(
                        "period",
                        required=False,
                        default=Quantity(86_400.0, Dimension.TIME),
                        above_zero=True,
                    ),
                ),
                metrics=(),
                description=("Changes the capacity of a server or pool over time."),
            ),
            BlockType(
                "opening_hours",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    SettingSpec(
                        "targets",
                        SettingKind.IDENTIFIER,
                        True,
                        many=True,
                        min_items=1,
                        refers_to=("source", "server", "resource_pool"),
                    ),
                    SettingSpec(
                        "hours",
                        SettingKind.OBJECT,
                        True,
                        many=True,
                        min_items=1,
                        fields=(_time("start"), _time("end")),
                    ),
                    _time("period", required=False, default=_DAY, above_zero=True),
                ),
                metrics=(),
                description=(
                    "Opens and closes several blocks at the same hours: outside them a source "
                    "creates no items and a server or pool starts no work."
                ),
                since="23",
            ),
            BlockType(
                "failure",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    _reference("target", ("server",)),
                    _distribution("time_to_failure"),
                    _distribution("time_to_repair"),
                    # One process per unit, and preventive replacement (#357, D13, #239).
                    SettingSpec("per_unit", SettingKind.BOOLEAN, False, since="13"),
                    SettingSpec(
                        "speed",
                        SettingKind.NUMBER,
                        False,
                        since="14",
                        minimum=0,
                        maximum=1,
                        exclusive_maximum=True,
                    ),
                    SettingSpec(
                        "preventive",
                        SettingKind.OBJECT,
                        False,
                        since="13",
                        fields=(
                            _time("age", above_zero=True),
                            SettingSpec(
                                "duration",
                                SettingKind.DISTRIBUTION,
                                True,
                                dimension=Dimension.TIME,
                            ),
                        ),
                    ),
                    # What the crew on shift does, and when the target stops (#809).
                    _word("crew", ("moves", "stays"), "moves", since="21"),
                    _number("stop_at_failed", required=False, minimum=1, since="21"),
                    # A person of a pool does each repair (#922).
                    SettingSpec(
                        "repair_pool",
                        SettingKind.IDENTIFIER,
                        False,
                        refers_to=("resource_pool",),
                        since="23",
                    ),
                    SettingSpec("repair_first", SettingKind.BOOLEAN, False, since="23"),
                ),
                metrics=(),
                metrics_with=MappingProxyType(
                    {"repair_pool": (*_spread("wait"), "queue_length.mean", "queue_length.max")}
                ),
                description=(
                    "Takes a server out of service at random and returns it after repair; with "
                    "repair_pool, each repair waits for a unit of that pool and holds it."
                ),
            ),
            BlockType(
                "sink",
                inputs=("in",),
                outputs=(),
                outputs_from=None,
                settings=(
                    _time("time_target", required=False, above_zero=True, since="23"),
                    _item_types(()),
                ),
                metrics_if=MappingProxyType({"time_target": "cycle_time.within_target"}),
                metrics=("throughput", *_spread("cycle_time"), "count", "items"),
                metrics_by_type=(
                    "throughput",
                    *_spread("cycle_time"),
                    "count",
                    "cycle_time.within_target",
                ),
                description=(
                    "Removes the item and records its statistics, with types also for each type "
                    "of item."
                ),
            ),
        )
    }
)


def _expression(name: str) -> SettingSpec:
    return SettingSpec(name, SettingKind.EXPRESSION, True)


#: Spec 5 "Statistic definitions": the statistics of a stepped domain's measure, in order.
STEPPED_STATISTICS: tuple[str, ...] = ("final", "max", "min", "time_of_max", "mean")
_VALUE_METRICS = tuple(f"value.{statistic}" for statistic in STEPPED_STATISTICS)


def _stock_end(name: str) -> SettingSpec:
    """A flow's ``from`` or ``to``: a stock, or null for outside the model."""
    return SettingSpec(name, SettingKind.IDENTIFIER, True, refers_to=("stock",), nullable=True)


# Spec 5 "System dynamics" (#438): the stock-and-flow types. A measure is `value`, in
# `1`, per `time_unit` for a flow.
SYSTEM_DYNAMICS_TYPES: Mapping[str, BlockType] = MappingProxyType(
    {
        block.name: block
        for block in (
            BlockType(
                name="stock",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    _expression("initial"),
                    # Without it, a fall below zero is a finding (#818).
                    SettingSpec("can_be_negative", SettingKind.BOOLEAN, False, since="22"),
                ),
                metrics=_VALUE_METRICS,
                description="A level, integrated from its flows; 'initial' is evaluated "
                "once, before the first step. 'can_be_negative' says that a value below zero "
                "is meant, such as a debt; it changes no number.",
            ),
            BlockType(
                name="flow",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    _stock_end("from"),
                    _stock_end("to"),
                    _expression("rate"),
                ),
                metrics=_VALUE_METRICS,
                description="Drains 'from' and fills 'to' at 'rate' per time unit; null "
                "is outside the model.",
            ),
            BlockType(
                name="auxiliary",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(_expression("equation"),),
                metrics=_VALUE_METRICS,
                description="A named value computed each step from its 'equation'.",
            ),
        )
    }
)


def _whole(name: str, minimum: int) -> SettingSpec:
    """A whole number written out, never a parameter: a population's sizes must sum
    (E402), which a parameter varied by a scenario or a search would break."""
    return SettingSpec(
        name, SettingKind.NUMBER, True, integer=True, minimum=minimum, takes_parameter=False
    )


_PLACES = ("depot", "stop")


def _amount(name: str, *, integer: bool = False, minimum: int | None = 0) -> SettingSpec:
    return SettingSpec(name, SettingKind.NUMBER, False, integer=integer, minimum=minimum)


def _per_time(name: str, *, above_zero: bool = False) -> SettingSpec:
    """So much for each unit of time: a speed, or a price."""
    return SettingSpec(
        name,
        SettingKind.QUANTITY,
        False,
        dimension=Dimension.RATE,
        minimum=0,
        exclusive_minimum=above_zero,
    )


def _from_here(name: str, value: SettingSpec) -> SettingSpec:
    """A row of a table between places, by the place it leads to."""
    return SettingSpec(name, SettingKind.OBJECT, False, values=value, keys_refer_to=_PLACES)


# Where a depot or a stop is, and how far the other places are from it.
_PLACE = (
    _amount("x", minimum=None),
    _amount("y", minimum=None),
    _from_here("distance_to", _number("distance", integer=False)),
    _from_here("time_to", _time("time")),
)

#: The routing types (``docs/specs/domains/routing.md`` "The model file"; #627).
ROUTING_TYPES: Mapping[str, BlockType] = MappingProxyType(
    {
        name: BlockType(
            name=name,
            inputs=(),
            outputs=(),
            outputs_from=None,
            settings=settings,
            metrics=(),
            description=description,
        )
        for name, settings, description in (
            (
                "depot",
                _PLACE,
                "Where vehicles start and end: at 'x' and 'y', or as far from the other places "
                "as its 'distance_to' says.",
            ),
            (
                "stop",
                (
                    *_PLACE,
                    _amount("demand"),
                    _time("service", required=False),
                    _time("earliest", required=False),
                    _time("latest", required=False),
                ),
                "A place that one vehicle visits once: it takes 'demand' of the vehicle's "
                "capacity and keeps it for 'service', which starts from 'earliest' to 'latest'.",
            ),
            (
                "vehicle",
                (
                    _reference("start", ("depot",)),
                    # Without it, the vehicle ends where it starts.
                    _reference("end", ("depot",), required=False),
                    _amount("count", integer=True, minimum=1),
                    _amount("capacity"),
                    _time("earliest", required=False),
                    _time("latest", required=False),
                    _amount("max_distance"),
                    _time("max_time", required=False),
                    _per_time("speed", above_zero=True),
                    _amount("fixed_cost"),
                    _amount("distance_cost"),
                    _per_time("time_cost"),
                ),
                "A kind of vehicle, 'count' of them, each making one route or none from 'start' "
                "to 'end' within its limits; a limit left out is none. Its cost is 'fixed_cost' "
                "when it is used, 'distance_cost' (1 when left out) for each unit of distance and "
                "'time_cost' for the time it is out.",
            ),
        )
    }
)


# Spec 5 "Agent-based models" (#439): well-mixed populations and the transitions between
# their states. A population's measures are `<population>.<state>`, one per state, in the
# order of `states` (`metrics_from`); a transition has none.
AGENT_TYPES: Mapping[str, BlockType] = MappingProxyType(
    {
        block.name: block
        for block in (
            BlockType(
                name="population",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    _whole("count", 1),
                    SettingSpec("states", SettingKind.IDENTIFIER, True, many=True, min_items=1),
                    SettingSpec("initial", SettingKind.OBJECT, True, values=_whole("count", 0)),
                ),
                metrics=(),
                description="Agents, each in one of its 'states', mixing uniformly; "
                "'initial' gives the count in each state.",
                metrics_from="states",
            ),
            BlockType(
                name="transition",
                inputs=(),
                outputs=(),
                outputs_from=None,
                settings=(
                    SettingSpec(
                        "population", SettingKind.IDENTIFIER, True, refers_to=("population",)
                    ),
                    SettingSpec("from", SettingKind.IDENTIFIER, True),
                    SettingSpec("to", SettingKind.IDENTIFIER, True),
                    SettingSpec(
                        "rate", SettingKind.QUANTITY, True, dimension=Dimension.RATE, minimum=0
                    ),
                    SettingSpec("contact", SettingKind.IDENTIFIER, False),
                ),
                metrics=(),
                description="Moves agents of 'population' from one state to another at "
                "hazard 'rate', or 'rate' times the share in 'contact' when it is given.",
            ),
        )
    }
)

# Spec 2 "Statistic definitions": metrics of the whole model, named `model.<metric>`.
MODEL_METRICS: tuple[str, ...] = ("wip.mean", "wip.start", "wip.end")


class MeasureKind(Enum):
    """What a metric is measured in (spec 2 "Statistic definitions"; spec 1 "Metric
    names": a constraint's `value` is a time quantity for a metric measured in time)."""

    TIME = "time"  # a time, in seconds
    RATE = "rate"  # items per unit of time, in SI units: per second
    NUMBER = "number"  # a fraction, a count or a number of items


# Spec 2 "Statistic definitions": every measure (a metric name after `<component id>.`)
# and what it is measured in. Throughput, orders and discards are "divided by the
# period", so they are rates; a constraint on one is a rate quantity such as "30 1/h"
# (format 0.3, #77) or a plain number of items per second (AKS-90).
MEASURE_KINDS: Mapping[str, MeasureKind] = MappingProxyType(
    {
        **dict.fromkeys(
            (*_spread("wait"), *_spread("cycle_time"), *_spread("time")), MeasureKind.TIME
        ),
        "throughput": MeasureKind.RATE,
        "rate": MeasureKind.RATE,
        "orders": MeasureKind.RATE,
        "discarded": MeasureKind.RATE,
        "reneged": MeasureKind.RATE,
        "interrupted": MeasureKind.RATE,
        "wait.within_target": MeasureKind.NUMBER,
        "cycle_time.within_target": MeasureKind.NUMBER,
        "time.within_target": MeasureKind.NUMBER,
        **dict.fromkeys(_VALUES, MeasureKind.NUMBER),
        "passed": MeasureKind.NUMBER,
        "utilization": MeasureKind.NUMBER,
        "availability": MeasureKind.NUMBER,
        "scheduled_fraction": MeasureKind.NUMBER,
        "utilization.working": MeasureKind.NUMBER,
        "state.working": MeasureKind.NUMBER,
        "state.setup": MeasureKind.NUMBER,
        "state.blocked": MeasureKind.NUMBER,
        "state.waiting": MeasureKind.NUMBER,
        "state.down": MeasureKind.NUMBER,
        "state.off_shift": MeasureKind.NUMBER,
        "state.idle": MeasureKind.NUMBER,
        "queue_length.mean": MeasureKind.NUMBER,
        "queue_length.max": MeasureKind.NUMBER,
        "stock.mean": MeasureKind.NUMBER,
        "stockouts": MeasureKind.NUMBER,
        "created": MeasureKind.NUMBER,
        "count": MeasureKind.NUMBER,
        "items": MeasureKind.NUMBER,
        **dict.fromkeys(MODEL_METRICS, MeasureKind.NUMBER),
    }
)


def measure_kind(measure: str) -> MeasureKind | None:
    """What a ``process`` measure is measured in, one of an item type's as the measure itself
    (``bread.wait.mean``; #1164); ``None`` for one that is not known."""
    return MEASURE_KINDS.get(measure) or MEASURE_KINDS.get(measure.partition(".")[2])


class FieldKind(Enum):
    """What a field of a distribution takes (spec 1 "Distributions")."""

    QUANTITY = "quantity"  # a quantity of the setting's dimension (a plain number if none)
    NUMBER = "number"  # a plain number, whatever the setting's dimension
    DATA = "data"  # a {"file": ..., "column": ...} reference into the project's data/


@dataclass(frozen=True)
class FieldSpec:
    """One field of a distribution; ``many`` for an array of values (at least one).

    ``positive``: the field must be above zero (spec 1 E160: "``sd``, ``shape``,
    ``scale`` or the ``mean`` of a positive distribution not greater than zero").
    ``nonnegative``: the field must not be below zero (E160: "a ``constant`` ``value`` or a
    ``uniform`` or ``triangular`` ``min`` below zero", #69); with the order of ``min``,
    ``mode`` and ``max``, no bound of those distributions is then below zero.
    """

    name: str
    kind: FieldKind
    many: bool = False
    positive: bool = False
    nonnegative: bool = False


@dataclass(frozen=True)
class DistributionSpec:
    """One distribution. ``forms`` lists the field sets it may be written with: every
    distribution has one, except ``empirical``, which takes ``values`` or ``data``."""

    name: str
    forms: tuple[tuple[FieldSpec, ...], ...]
    # Fields whose values must not decrease in this order (E160: `min` above `max`, or
    # a triangular `mode` outside `min` to `max`).
    ordered: tuple[str, ...] = ()

    def field_names(self) -> tuple[str, ...]:
        """Every field name of every form, in spec order."""
        return tuple(field.name for form in self.forms for field in form)


def _quantities(
    *names: str, positive: tuple[str, ...] = (), nonnegative: tuple[str, ...] = ()
) -> tuple[FieldSpec, ...]:
    return tuple(
        FieldSpec(
            name, FieldKind.QUANTITY, positive=name in positive, nonnegative=name in nonnegative
        )
        for name in names
    )


DISTRIBUTIONS: Mapping[str, DistributionSpec] = MappingProxyType(
    {
        spec.name: spec
        for spec in (
            DistributionSpec("constant", (_quantities("value", nonnegative=("value",)),)),
            # The positive distributions: exponential, lognormal and weibull.
            DistributionSpec("exponential", (_quantities("mean", positive=("mean",)),)),
            DistributionSpec(
                "uniform",
                (_quantities("min", "max", nonnegative=("min",)),),
                ordered=("min", "max"),
            ),
            DistributionSpec(
                "triangular",
                (_quantities("min", "mode", "max", nonnegative=("min",)),),
                ordered=("min", "mode", "max"),
            ),
            DistributionSpec("normal", (_quantities("mean", "sd", positive=("sd",)),)),
            DistributionSpec("lognormal", (_quantities("mean", "sd", positive=("mean", "sd")),)),
            DistributionSpec(
                "weibull",
                (
                    (
                        FieldSpec("shape", FieldKind.NUMBER, positive=True),
                        FieldSpec("scale", FieldKind.QUANTITY, positive=True),
                    ),
                ),
            ),
            DistributionSpec(
                "empirical",
                (
                    (FieldSpec("values", FieldKind.QUANTITY, many=True),),
                    (FieldSpec("data", FieldKind.DATA),),
                ),
            ),
        )
    }
)

# Spec 1 "Distributions", `empirical` with `data`: the keys of the data reference.
DATA_FIELDS: tuple[str, ...] = ("file", "column")
