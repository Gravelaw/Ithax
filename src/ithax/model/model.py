"""The typed model: what ``ithax.model.loading`` builds from a model file.

Every value is converted at load (guide "Conventions", Units): a quantity is a
``ithax.model.units.Quantity`` holding an SI float, a plain number stays an ``int`` or
``float``, and a ``{"$param": "id"}`` reference is a ``ParamRef``, so that experiments and
optimizers can change the parameter and every use follows (spec 1 "What the prototype
changed", item 3). No unit string is held anywhere in these objects.

Every object is frozen and every mapping is read-only. Experiment defaults of spec 1
"Experiments" are filled in; settings a component leaves out stay absent, and the catalogue
(``ithax.model.catalogue``) states the spec's default for each optional setting.
"""

from __future__ import annotations

import itertools
import operator
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from functools import cached_property
from types import MappingProxyType
from typing import Literal, TypeAlias

from ithax.model.catalogue import PROCESS_TYPES, output_ports
from ithax.model.units import Quantity
from ithax.strict_json import as_float

__all__ = [
    "Chain",
    "ChainLink",
    "ChainMember",
    "Component",
    "Connection",
    "DataRef",
    "Distribution",
    "Endpoint",
    "Experiment",
    "IndexedConstraint",
    "IndexedObjective",
    "IndexedProgram",
    "IndexedVariable",
    "JsonValue",
    "LinearConstraint",
    "LinearObjective",
    "LinearProgram",
    "Meta",
    "MetricConstraint",
    "MetricObjective",
    "Model",
    "ParamRef",
    "Parameter",
    "ParameterType",
    "ParameterValue",
    "RunSettings",
    "Scalar",
    "Scenario",
    "Search",
    "SettingValue",
    "StepGrid",
    "Table",
    "TableRef",
    "Term",
    "Variable",
]

JsonValue: TypeAlias = bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"] | None


@dataclass(frozen=True)
class ParamRef:
    """A ``{"$param": "id"}`` reference to the parameter ``parameter``."""

    parameter: str


# A number or quantity a setting takes: written out, or a parameter reference.
Scalar: TypeAlias = int | float | Quantity | ParamRef


@dataclass(frozen=True)
class DataRef:
    """An ``empirical`` distribution's ``data`` reference: a column of a file in ``data/``."""

    file: str
    column: str


@dataclass(frozen=True)
class Distribution:
    """A distribution of spec 1 "Distributions", with its fields converted.

    ``fields`` holds the named fields (``mean``, ``min``, ``shape`` ...). An ``empirical``
    distribution has no named fields and holds either ``values`` or ``data``.
    """

    dist: str
    fields: Mapping[str, Scalar]
    values: tuple[Scalar, ...] | None = None
    data: DataRef | None = None


# A component setting: a scalar, a distribution, an identifier, an array of settings
# (`routes`, `shifts`) or an object of settings (`weights`, one shift).
SettingValue: TypeAlias = (
    Scalar | Distribution | str | tuple["SettingValue", ...] | Mapping[str, "SettingValue"]
)


@dataclass(frozen=True)
class Component:
    """A block: ``settings`` is its converted ``params`` object; ``ui`` is never read by an
    engine (spec 1 "Components and ports")."""

    id: str
    type: str
    settings: Mapping[str, SettingValue]
    label: str | None
    ui: Mapping[str, JsonValue] | None

    @cached_property
    def input_ports(self) -> tuple[str, ...]:
        """The input ports: fixed by the type, or one per key of an assemble's ``parts``
        (#354)."""
        block = PROCESS_TYPES[self.type]
        if block.inputs_from is None:
            return block.inputs
        parts = self.settings.get(block.inputs_from)
        return tuple(parts) if isinstance(parts, Mapping) else ()

    @cached_property
    def output_ports(self) -> tuple[str, ...]:
        """The output ports: fixed by the type, or one per route of a branch."""
        block = PROCESS_TYPES[self.type]
        routes = self.settings.get(block.outputs_from) if block.outputs_from else None
        names = (
            tuple(name for name in routes if isinstance(name, str))
            if isinstance(routes, tuple)
            else ()
        )
        return output_ports(block, names)

    def has_input(self, port: str) -> bool:
        return port in self._inputs

    def has_output(self, port: str) -> bool:
        return port in self._outputs

    @cached_property
    def _inputs(self) -> frozenset[str]:
        return frozenset(self.input_ports)

    @cached_property
    def _outputs(self) -> frozenset[str]:
        """A branch can have as many ports as the file has room for, and each connection
        asks for one (#717)."""
        return frozenset(self.output_ports)


@dataclass(frozen=True)
class Endpoint:
    """One end of a connection, written ``"<component id>.<port>"``."""

    component: str
    port: str


@dataclass(frozen=True)
class Connection:
    """A directed link from an output port (``from``) to an input port (``to``)."""

    origin: Endpoint
    destination: Endpoint


ParameterType: TypeAlias = Literal["integer", "number", "quantity"]
# A parameter's value: an int for `integer`, a number for `number`, a Quantity for
# `quantity`.
ParameterValue: TypeAlias = int | float | Quantity


@dataclass(frozen=True)
class Parameter:
    """A named value that experiments and optimizers may change (spec 1 "Parameters")."""

    id: str
    type: ParameterType
    value: ParameterValue
    min: ParameterValue | None
    max: ParameterValue | None
    description: str | None
    #: A ``quantity`` parameter's unit (format 0.17; spec 5, #437): its values are of that
    #: unit's dimension, a rate for ``1/d``. ``None``: a time, as in spec 1.
    unit: str | None = None


@dataclass(frozen=True)
class Scenario:
    """A named set of parameter values; ``set`` maps parameter id to value."""

    id: str
    set: Mapping[str, ParameterValue]


@dataclass(frozen=True)
class Search:
    """An experiment's simulation-based search (spec 1 "Experiments"), defaults filled."""

    objective: str
    budget: int
    variables: tuple[str, ...]
    replications: int
    #: The indifference zone δ of ranking and selection (format 0.6; #108), in the
    #: objective metric's kind: a plain number, or a time or rate quantity in SI units.
    indifference_zone: int | float | Quantity | None = None
    #: The number of a confirmation's first replication when it is not ``replications``:
    #: a ``sketch`` run keeps the standard numbering (#253); never in the file.
    confirmation_first: int | None = None
    #: A Pareto search's objectives (format 0.10; #350), two or more ids in file order, the
    #: first also in ``objective``; empty for a search of one objective.
    objectives: tuple[str, ...] = ()


@dataclass(frozen=True)
class StepGrid:
    """A stepped experiment's times in seconds, exactly as written (spec 5 "Model file for
    the new domains"; #437): ``record_interval`` is the file's, or its default; ``warmup``
    is 0 when absent. The step checks (E401, E407) compare these, never floats."""

    length: Fraction
    time_step: Fraction
    record_interval: Fraction
    warmup: Fraction


@dataclass(frozen=True)
class Experiment:
    """An experiment with every default of spec 1 "Experiments" filled in.

    ``seed_chosen`` is true when the file gave no ``seed`` and the loader chose one at
    random; the manifest records the seed either way. ``default_scenario_added`` is true
    when the file listed no scenarios and the loader added the one ``default`` scenario
    (spec 1 "Experiments"); a ``default`` scenario the file lists itself is E112.
    ``first_replication`` is the number of the first replication, so the run draws the
    streams of replications ``first_replication`` to ``first_replication + replications
    - 1`` (spec 1 "Random streams"). It is never in the file: the loader gives 0, and a
    search's confirmation starts at ``search.replications`` (#79).
    """

    id: str
    length: Quantity
    warmup: Quantity
    replications: int
    seed: int
    seed_chosen: bool
    scenarios: tuple[Scenario, ...]
    default_scenario_added: bool
    confidence: float
    record_interval: Quantity
    search: Search | None
    first_replication: int = 0
    #: The ``replications`` the file asked for, when a ``sketch`` run runs fewer (#253);
    #: never in the file.
    replications_requested: int | None = None
    #: A stepped domain's ``time_step`` (spec 5; #437), ``None`` in ``process``.
    time_step: Quantity | None = None
    #: A stepped domain's times, exactly as written (#437); ``None`` in ``process``, and
    #: when a time is too small or large to be read exactly.
    grid: StepGrid | None = None


Sense: TypeAlias = Literal["minimize", "maximize"]


@dataclass(frozen=True)
class MetricObjective:
    """A ``process`` objective: optimize the metric ``metric`` (spec 1 "Metric names")."""

    id: str
    metric: str
    sense: Sense


@dataclass(frozen=True)
class MetricConstraint:
    """A ``process`` constraint on a metric. ``value`` is a plain number, or a time
    quantity for a metric measured in time."""

    id: str
    metric: str
    op: Literal["<=", ">="]
    value: int | float | Quantity

    @property
    def limit(self) -> float:
        """``value`` in SI units, as every reader compares it with a mean: without end where a
        file's whole number is too large for a float (#1102)."""
        value = self.value
        return as_float(value.magnitude if isinstance(value, Quantity) else value)


@dataclass(frozen=True)
class Variable:
    """An ``optimization`` decision variable; a bound left out is ``None`` (no bound)."""

    id: str
    type: Literal["continuous", "integer", "binary"]
    lower: int | float | None
    upper: int | float | None
    #: It may also be 0, whatever its bounds (#1158).
    or_zero: bool = False


#: The forms of a nonlinear expression's node (spec 1 "Nonlinear expressions"; #348).
FUNCTIONS = ("exp", "log", "sqrt", "abs", "sin", "cos")


@dataclass(frozen=True)
class Expression:
    """A node of a nonlinear expression (format 0.5; #348): ``number`` (``number`` set),
    ``variable`` (``name`` set, a flat or expanded variable name), ``sum`` and ``product``
    (one or more ``args``), ``divide`` (two), ``power`` (a base and a ``number`` node), or
    one of ``FUNCTIONS`` (one).

    As declared (#853), a ``number`` with a ``name`` is that parameter's value, a ``variable``
    may have ``sets``, the set at each of its places, and there are two more kinds: ``table``
    (``name``), its value at the members its sets have there, and ``sum_over`` (``sets`` and one
    of ``args``), summed over each combination of their members, or over those of the filter
    ``where``. A ``variable`` with ``lags`` (#1158) reads at each place the member so many before,
    and its one of ``args`` is read where there is none. ``ithax.model.indexed.expand`` writes
    those out, so no engine sees them."""

    kind: str
    args: tuple[Expression, ...] = ()
    number: int | float | None = None
    name: str | None = None
    sets: tuple[str, ...] | None = None
    lags: tuple[int, ...] | None = None
    where: str | None = None


@dataclass(frozen=True)
class LinearObjective:
    """The ``optimization`` objective: ``linear`` maps variable id to coefficient, plus a
    nonlinear ``expression`` when the file gives one (#348)."""

    sense: Sense
    linear: Mapping[str, int | float]
    expression: Expression | None = None
    #: A number on top, what terms read outside their set (#1158).
    added: int | float = 0


@dataclass(frozen=True)
class LinearConstraint:
    """An ``optimization`` constraint: the sum of ``linear``, ``expression`` (#348; none when
    ``None``) and ``added`` ``op`` ``rhs``. ``penalty`` is what each unit missed costs the goal,
    ``None`` for one that must hold, and ``when`` the yes/no variable and the value of it at
    which the constraint holds (#1158; ``ithax.model.planning`` writes both out)."""

    id: str
    linear: Mapping[str, int | float]
    op: Literal["<=", ">=", "=="]
    rhs: int | float
    expression: Expression | None = None
    added: int | float = 0
    penalty: int | float | None = None
    when: tuple[str, int] | None = None


@dataclass(frozen=True)
class Goal:
    """One more objective of a trade-off (#349): ``linear`` coefficients by variable name,
    an expanded name for an indexed variable, plus a formula where the file gives one (#1160)."""

    id: str
    sense: Sense
    linear: Mapping[str, int | float]
    expression: Expression | None = None


@dataclass(frozen=True)
class TradeOff:
    """The ``trade_off`` of an ``optimization`` model (format 0.4; #349; B1): the method
    (``weighted_sum`` or ``epsilon_constraint``), the objectives beside ``objective``, and
    how many points to take along each."""

    method: Literal["weighted_sum", "epsilon_constraint"]
    goals: tuple[Goal, ...]
    points: int


@dataclass(frozen=True)
class SolverSettings:
    """The ``solver`` object of an ``optimization`` model (format 0.4; #347): a time
    limit in seconds and a relative gap at which a solve may stop; ``None`` for none."""

    time_limit: float | None = None
    mip_gap: float | None = None


@dataclass(frozen=True)
class LinearProgram:
    """The ``optimization`` domain's content (spec 2 "Mathematical optimization")."""

    variables: tuple[Variable, ...]
    objective: LinearObjective
    constraints: tuple[LinearConstraint, ...]
    trade_off: TradeOff | None = None
    settings: SolverSettings = SolverSettings()


@dataclass(frozen=True)
class TableRef:
    """A ``{"$table": "id"}`` reference to the table ``table`` (spec 1 "Indexed
    optimization", format 0.2)."""

    table: str


@dataclass(frozen=True)
class Product:
    """A ``{"product": [...]}`` where a plan takes a number (#835): its factors multiplied, each
    a number, a parameter or, outside a table, a table."""

    factors: tuple[int | float | TableRef | ParamRef, ...]


#: What a plan's file may write where it takes a number.
Amount: TypeAlias = int | float | TableRef | ParamRef | Product
#: The keys and positions from the top of a file to a place in it.
Segments: TypeAlias = tuple[str | int, ...]


@dataclass(frozen=True)
class Varied:
    """What a plan's file writes as a parameter or a product (#835), which the program itself
    holds worked out: ``places``, each place of a number and what stands there; and
    ``products``, each table that stands for a product of tables, with the product and the first
    place that has it (``ithax.model.plan_numbers``)."""

    places: Mapping[Segments, ParamRef | Product] = field(
        default_factory=lambda: MappingProxyType({})
    )
    products: Mapping[str, tuple[Product, Segments]] = field(
        default_factory=lambda: MappingProxyType({})
    )


@dataclass(frozen=True)
class Table:
    """A table of an indexed ``optimization`` model: one plain number per combination of
    members of the sets ``over``, keyed by the members in the order of ``over`` (the empty
    tuple for a table over no sets)."""

    over: tuple[str, ...]
    values: Mapping[tuple[str, ...], int | float]


@dataclass(frozen=True)
class Filter:
    """A set of pairs (#1158): of the combinations of members of the sets ``over``, those that
    something that names it in ``where`` takes, in the order of the sets' members."""

    over: tuple[str, ...]
    members: tuple[tuple[str, ...], ...]
    _groups: dict[tuple[str, ...], dict[tuple[str, ...], list[tuple[str, ...]]]] = field(
        default_factory=dict, compare=False, repr=False
    )

    def beside(self, fixed: tuple[str, ...], names: tuple[str, ...]) -> Sequence[tuple[str, ...]]:
        """What the filter has beside ``names``, members of its sets ``fixed``: the members of
        its other sets. They are grouped once for each ``fixed``, not once for each limit."""
        groups = self._groups.get(fixed)
        if groups is None:
            groups = {}
            inside = [name in fixed for name in self.over]
            for members in self.members:
                key = tuple(itertools.compress(members, inside))
                rest = tuple(itertools.compress(members, map(operator.not_, inside)))
                groups.setdefault(key, []).append(rest)
            self._groups[fixed] = groups
        return groups.get(names, ())


@dataclass(frozen=True)
class When:
    """A constraint's ``when`` (#1158): it holds where the yes/no ``variable``, read at the
    members of ``sets``, or a flat name, is ``value``."""

    variable: str
    value: int
    sets: tuple[str, ...] = ()


@dataclass(frozen=True)
class Term:
    """A term of an indexed objective or constraint: ``variable`` times ``coefficient``,
    summed over the variable's sets that the constraint's ``for`` does not name. ``index``
    (format 0.4; #258) names the set that fills each position of the variable's ``over``,
    each that position's set or one with the same members (an alias), so that a constraint
    for ``nodes`` can read ``flow[j,i]``; ``None`` reads the variable by its own ``over``.
    ``lags`` (#1158) has for each place how many members before it reads, in their order, and
    ``outside`` the number read where there is none; ``where`` is the filter whose combinations
    alone are summed."""

    variable: str
    coefficient: int | float | TableRef
    index: tuple[str, ...] | None = None
    lags: tuple[int, ...] | None = None
    outside: int | float | TableRef = 0
    where: str | None = None


@dataclass(frozen=True)
class IndexedVariable:
    """A variable as the file declares it: one variable per combination of members of the
    sets ``over`` (one variable, keeping its id, when ``over`` is empty). A bound may be a
    table over sets of ``over``, one bound per member (format 0.4; #258)."""

    id: str
    type: Literal["continuous", "integer", "binary"]
    lower: int | float | TableRef | None
    upper: int | float | TableRef | None
    over: tuple[str, ...]
    or_zero: bool = False


@dataclass(frozen=True)
class IndexedObjective:
    """The objective as the file declares it: ``linear`` coefficients and ``terms``."""

    sense: Sense
    linear: Mapping[str, int | float]
    terms: tuple[Term, ...]
    expression: Expression | None = None


@dataclass(frozen=True)
class IndexedConstraint:
    """A constraint as the file declares it: one per combination of members of the sets
    ``over`` (the file's ``for``), each the sum of ``linear`` and ``terms`` ``op`` ``rhs``."""

    id: str
    over: tuple[str, ...]
    linear: Mapping[str, int | float]
    terms: tuple[Term, ...]
    op: Literal["<=", ">=", "=="]
    rhs: int | float | TableRef
    #: The same in every constraint the ``for`` declares (#348).
    expression: Expression | None = None
    #: The filter whose combinations alone the constraint is for, what each unit missed costs,
    #: and the yes/no variable it depends on (#1158).
    where: str | None = None
    penalty: int | float | TableRef | None = None
    when: When | None = None


@dataclass(frozen=True)
class IndexedProgram:
    """The ``optimization`` domain's content as the file declares it, before expansion
    (spec 2 "Indexed problems"). A model without sets has empty ``sets`` and ``tables``
    and declarations equal to its flat program's."""

    sets: Mapping[str, tuple[str, ...]]
    tables: Mapping[str, Table]
    variables: tuple[IndexedVariable, ...]
    objective: IndexedObjective
    constraints: tuple[IndexedConstraint, ...]
    #: The trade-off, if any (#349); its goals' ``linear`` names are flat names.
    trade_off: TradeOff | None = None
    #: Each alias set (format 0.4; #258) and the set whose members it has; ``sets`` holds
    #: the alias with those members.
    aliases: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    #: The numbers above that a parameter or a product gives (#835).
    varied: Varied = Varied()
    #: The sets of pairs in ``sets`` (#1158), which ``sets`` above does not hold.
    filters: Mapping[str, Filter] = field(default_factory=lambda: MappingProxyType({}))


@dataclass(frozen=True)
class RunSettings:
    """The ``run`` object, defaults ``local`` and ``standard`` filled.

    ``target`` and ``fidelity`` are kept as written: a target or fidelity this build does
    not offer is refused when a run starts (E172, E173), not when the file loads.
    """

    target: JsonValue
    fidelity: JsonValue
    engine: str | None


@dataclass(frozen=True)
class Meta:
    """The ``meta`` object."""

    name: str
    description: str | None
    author: str | None
    template: str | None


@dataclass(frozen=True)
class ChainMember:
    """One model of a chain (spec 5 "Combining engines"; #443): its id, the model as
    loaded, and the experiment that runs it, ``None`` for a model that is solved once (#1159)."""

    id: str
    model: Model
    experiment: str | None


@dataclass(frozen=True)
class ChainLink:
    """A scalar passed from one member's metric (its mean across replications, or the
    ``objective`` of a model that is solved once), or a plan's decision, ``variable``, to
    another member's parameter: one of ``metric`` and ``variable`` is ``None``. ``unit`` reads
    a plain number as a quantity of that unit, ``None`` when it is passed as it is."""

    source: str
    metric: str | None
    target: str
    parameter: str
    unit: str | None
    variable: str | None = None


@dataclass(frozen=True)
class Chain:
    """A chain's members and links, with the members in the order they run: each after
    every member it takes a value from (a topological order, ties in file order)."""

    members: tuple[ChainMember, ...]
    links: tuple[ChainLink, ...]
    order: tuple[str, ...]

    def member(self, member_id: str) -> ChainMember:
        """The member with id ``member_id``."""
        return next(item for item in self.members if item.id == member_id)


@dataclass(frozen=True)
class Model:
    """A loaded model file.

    A ``process`` model has ``components``, ``connections``, ``experiments`` and optional
    ``objectives`` and ``constraints``, and ``program`` and ``declared`` are ``None``. An
    ``optimization`` model has ``declared``, its program as the file writes it (sets,
    tables, indexed variables and constraints), ``program``, the same written out in the
    flat layout that the adapter solves (spec 2 "Indexed problems"), and empty process
    fields.
    """

    format_version: str
    meta: Meta
    domain: str
    parameters: Mapping[str, Parameter]
    components: tuple[Component, ...]
    connections: tuple[Connection, ...]
    experiments: tuple[Experiment, ...]
    objectives: tuple[MetricObjective, ...]
    constraints: tuple[MetricConstraint, ...]
    program: LinearProgram | None
    run: RunSettings
    declared: IndexedProgram | None = None
    #: ``system_dynamics``: the unit of its expressions' time and rates (spec 5; #437).
    time_unit: str | None = None
    #: A ``chain`` model's members and links (spec 5; #443); ``None`` otherwise.
    chain: Chain | None = None
    #: A plan's scenarios, which are solved after the model as written (#835).
    scenarios: tuple[Scenario, ...] = ()

    def component(self, component_id: str) -> Component | None:
        """The component with id ``component_id``, or ``None``."""
        return next((item for item in self.components if item.id == component_id), None)
