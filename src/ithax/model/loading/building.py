"""Building a ``Model`` from a document that passed the schema pass (spec 1): every value
converted (``ithax.model.units``), and each one that cannot be is an issue at its place.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from fractions import Fraction
from types import MappingProxyType
from typing import Any, Literal

from ithax.model.catalogue import (
    DATA_FIELDS,
    DISTRIBUTIONS,
    TIME_UNITS,
    BlockType,
    FieldKind,
    FieldSpec,
    SettingKind,
    SettingSpec,
)
from ithax.model.domain import domains
from ithax.model.indexed import CoefficientTooLarge, expand, repeats_a_long_name
from ithax.model.issues import Issue, quoted
from ithax.model.item_expressions import parse_condition, parse_item
from ithax.model.loading._common import (
    _CONFIDENCE,
    _DEFAULT_FIDELITY,
    _DEFAULT_SCENARIO,
    _DEFAULT_TARGET,
    _LINEAR_OPS,
    _METRIC_OPS,
    _PARAMETER_TYPES,
    _RECORD_INTERVALS,
    _REPLICATIONS,
    _SEARCH_BUDGET,
    _SEARCH_REPLICATIONS,
    _SENSES,
    _VARIABLE_TYPES,
    OBJECTIVE,
    SeedSource,
    Segment,
    Segments,
    _built,
    _Index,
    _Partial,
    _present,
)
from ithax.model.model import (
    FUNCTIONS,
    Amount,
    Component,
    Connection,
    DataRef,
    Distribution,
    Endpoint,
    Experiment,
    Expression,
    Goal,
    IndexedConstraint,
    IndexedObjective,
    IndexedProgram,
    IndexedVariable,
    LinearProgram,
    Meta,
    MetricConstraint,
    MetricObjective,
    Model,
    Parameter,
    ParameterValue,
    ParamRef,
    Product,
    RunSettings,
    Scalar,
    Scenario,
    Search,
    SettingValue,
    SolverSettings,
    StepGrid,
    Table,
    TableRef,
    Term,
    TradeOff,
    Varied,
)
from ithax.model.plan_numbers import (
    AmountTooLarge,
    number_of,
    parameter_values,
    product_table,
    tables_of,
)
from ithax.model.sd_expressions import SyntaxProblem
from ithax.model.sd_expressions import parse as parse_expression
from ithax.model.units import (
    PHASE_1_UNITS,
    Dimension,
    Quantity,
    QuantityError,
    exact_magnitude,
    quantity_dimension,
    read_number,
    read_quantity,
)
from ithax.model.validation import InstalledEngine, engine_issues
from ithax.model.validation._common import _words
from ithax.strict_json import floats_exactly, is_finite_real, is_number

#: Each node with a list of arguments, and whether a count of them fits (#348).
_ARITY: dict[str, Callable[[int], bool]] = {
    "sum": lambda count: count >= 1,
    "product": lambda count: count >= 1,
    "divide": lambda count: count == 2,
    "power": lambda count: count == 2,
}
#: Ids a goal may not take: the first objective's, and the plan's key in each point of the
#: front (review of PR #377).
RESERVED_GOAL_IDS = ("objective", "variables")
#: The methods of a ``trade_off`` (#349), and the most solves one may take.
_METHODS = ("weighted_sum", "epsilon_constraint")
MAX_SOLVES = 1000


def solve_count(method: str, objectives: int, points: int) -> int:
    """How many solves a trade-off takes: two per objective for the payoff table (review of
    PR #377), then for ε-constraint one per combination of the other objectives' points,
    and for weighted sum one per weight vector of a grid of ``points - 1`` steps over the
    simplex."""
    payoff = 2 * objectives
    if method == "epsilon_constraint":
        return payoff + int(points ** (objectives - 1))
    return payoff + math.comb(points - 1 + objectives - 1, objectives - 1)


def _show(value: object) -> str:
    """A JSON value as a message quotes it; never a long or unprintable one."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return quoted(value)
    if isinstance(value, int) and value.bit_length() > 64:
        return "a very large whole number"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, list):
        return "an array"
    return "an object"


def _kind(value: object) -> str:
    """The kind of a JSON value, as a message names it."""
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "an array"
    return _show(value)


def _missing_hint(noun: str, name: str, known: Collection[str], key: str) -> str:
    """The hint for a name that is not among ``known``, the ids of ``key``."""
    if not known:
        return f"The model has no {key}; add a {noun} {quoted(name)} to '{key}'."
    listed = sorted(known)
    if len(listed) > _LISTED_NAMES:
        return f"Correct the name to one of the {key}, or add a {noun} {quoted(name)} to '{key}'."
    return (
        f"Correct the name to one of the {key}, {_words(listed)}, or add {quoted(name)} to '{key}'."
    )


# A hint lists at most this many names.
#: The kinds of setting that hold an expression written as text.
_TEXTS = (SettingKind.EXPRESSION, SettingKind.ITEM_EXPRESSION, SettingKind.CONDITION)
_LISTED_NAMES = 12


def _param_ref(value: object) -> ParamRef | None:
    """A ``{"$param": "id"}`` reference: exactly that one key, with text as the id."""
    if isinstance(value, dict) and len(value) == 1 and isinstance(value.get("$param"), str):
        return ParamRef(value["$param"])
    return None


class _Builder:
    """Builds a ``Model`` from a document that passed the schema; collects issues."""

    def __init__(
        self,
        document: Mapping[str, Any],
        seed_source: SeedSource,
        engines: Sequence[InstalledEngine] | None,
    ) -> None:
        self.document = document
        self.seed_source = seed_source
        self.engines = engines
        self.issues: list[Issue] = []
        self.parameters: dict[str, Parameter] = {}
        #: A ``process`` model's built part when some of it could not be built (#92).
        self.partial: _Partial | None = None
        #: The numbers of a plan that a parameter or a product gives (#835).
        self.places: dict[Segments, ParamRef | Product] = {}
        self.products: dict[str, tuple[Product, Segments]] = {}
        self.named: dict[Product, str] = {}
        #: A plan names a parameter that could not be read, which has its own issue.
        self.lacks_parameter = False

    # --- issues ---

    def issue(
        self,
        code: str,
        at: Sequence[Segment],
        message: str,
        hint: str,
        component: str | None = None,
    ) -> None:
        self.issues.append(Issue.at(code, at, message, hint, component))

    def problem(
        self, error: QuantityError, where: str, at: Sequence[Segment], component: str | None
    ) -> None:
        self.issue(error.code, at, f"In {where}, {error.message}", error.hint, component)

    # --- values ---

    def number(
        self,
        value: object,
        where: str,
        at: Sequence[Segment],
        component: str | None = None,
        *,
        integer: bool = False,
    ) -> int | float | None:
        """A plain number; with ``integer``, a whole number (``2.0`` reads as ``2``)."""
        try:
            number = read_number(value)
        except QuantityError as error:
            self.problem(error, where, at, component)
            return None
        if integer and isinstance(number, float):
            if not number.is_integer():
                self.issue(
                    "E123",
                    at,
                    f"In {where}, {_show(number)} is not a whole number; a whole number is "
                    "expected.",
                    "Write a whole number, as in 3.",
                    component,
                )
                return None
            return int(number)
        return number

    def quantity(
        self,
        value: object,
        dimension: Dimension,
        where: str,
        at: Sequence[Segment],
        component: str | None = None,
    ) -> Quantity | None:
        try:
            return read_quantity(value, dimension)
        except QuantityError as error:
            self.problem(error, where, at, component)
            return None

    def word(
        self,
        value: object,
        words: Sequence[str],
        where: str,
        at: Sequence[Segment],
        component: str | None = None,
    ) -> str | None:
        """One of ``words``; anything else is E123."""
        if isinstance(value, str) and value in words:
            return value
        self.issue(
            "E123",
            at,
            f"In {where}, {_show(value)} is not allowed; it must be {_words(words)}.",
            f"Write {_words(words)}.",
            component,
        )
        return None

    # --- the model ---

    def _engine_problems(self, domain: str, engine: str | None) -> list[Issue]:
        """E102; without the engines, only for a domain that is not installed."""
        known = domains()
        if self.engines is not None:
            found = [
                InstalledEngine(item.name, tuple(name for name in item.domains if name in known))
                for item in self.engines
            ]
        elif domain in known:
            return []
        else:
            found = [InstalledEngine("", tuple(known))]  # its domains are the ones to name
        return engine_issues(domain, engine, found)

    def build(self) -> Model | None:
        document = self.document
        domain: str = document["domain"]
        engine: str | None = document.get("run", {}).get("engine")
        engine_problems = self._engine_problems(domain, engine)
        if engine_problems:
            # A model of a domain no engine runs cannot be built: its keys are not known.
            self.issues += engine_problems
            return None
        kind = domains()[domain]
        meta = document["meta"]
        self.load_parameters()
        components: tuple[Component, ...] = ()
        connections: tuple[Connection, ...] = ()
        experiments: tuple[Experiment, ...] = ()
        objectives: tuple[MetricObjective, ...] = ()
        constraints: tuple[MetricConstraint, ...] = ()
        program: LinearProgram | None = None
        declared: IndexedProgram | None = None
        scenarios: tuple[Scenario, ...] = ()
        kept: dict[str, tuple[int, ...]] = {}
        if not kind.program:
            components, kept["components"] = _built(
                [
                    self.component(index, raw)
                    for index, raw in enumerate(document.get("components", []))
                ]
            )
            connections = _present(
                self.connection(index, raw)
                for index, raw in enumerate(document.get("connections", []))
            )
            experiments, kept["experiments"] = _built(
                [
                    self.experiment(index, raw)
                    for index, raw in enumerate(document.get("experiments", []))
                ]
            )
            objectives = _present(
                self.metric_objective(index, raw)
                for index, raw in enumerate(document.get("objectives", []))
            )
            constraints = _present(
                self.metric_constraint(index, raw)
                for index, raw in enumerate(document.get("constraints", []))
            )
        else:
            built = self.program()
            if built is not None:
                declared, program = built
            if document.get("scenarios"):
                scenarios = self.scenarios("the plan", document["scenarios"], ())
        model = Model(
            format_version=document["format_version"],
            meta=Meta(
                name=meta["name"],
                description=meta.get("description"),
                author=meta.get("author"),
                template=meta.get("template"),
            ),
            domain=domain,
            parameters=MappingProxyType(dict(self.parameters)),
            components=components,
            connections=connections,
            experiments=experiments,
            objectives=objectives,
            constraints=constraints,
            program=program,
            run=self.run(),
            declared=declared,
            time_unit=self.time_unit(),
            scenarios=scenarios,
        )
        if self.issues:
            if kind.every_check:
                self.partial = _Partial(model, kept)
            return None
        return model

    # --- parameters ---

    def load_parameters(self) -> None:
        for parameter_id, raw in self.document.get("parameters", {}).items():
            at = ("parameters", parameter_id)
            kind = self.word(
                raw["type"],
                _PARAMETER_TYPES,
                f"the 'type' of parameter {quoted(parameter_id)}",
                (*at, "type"),
            )
            if kind is None:
                continue
            unit = self.parameter_unit(parameter_id, kind, raw)
            if unit is False:
                continue
            values: dict[str, ParameterValue | None] = {}
            for key in ("value", "min", "max"):
                if key in raw:
                    values[key] = self.parameter_value(
                        kind,
                        raw[key],
                        f"the '{key}' of parameter {quoted(parameter_id)}",
                        (*at, key),
                        unit,
                    )
            value = values["value"]
            if value is None or any(item is None for item in values.values()):
                continue
            self.parameters[parameter_id] = Parameter(
                id=parameter_id,
                type=kind,  # type: ignore[arg-type]  # one of _PARAMETER_TYPES
                value=value,
                min=values.get("min"),
                max=values.get("max"),
                description=raw.get("description"),
                unit=unit,
            )

    def parameter_unit(
        self, parameter_id: str, kind: str, raw: Mapping[str, Any]
    ) -> str | Literal[False] | None:
        """A parameter's ``unit`` (format 0.17; spec 5, #437): ``None`` when it has none,
        ``False`` after an E123 (a unit on a parameter that is not a ``quantity``, or a
        word that is not a unit of spec 1 "Quantities")."""
        if "unit" not in raw:
            return None
        at = ("parameters", parameter_id, "unit")
        if kind != "quantity":
            self.issue(
                "E123",
                at,
                f"Parameter {quoted(parameter_id)} has a 'unit', but its 'type' is '{kind}'; only "
                f"a "
                "'quantity' parameter takes a unit.",
                "Remove 'unit', or make the parameter a 'quantity'.",
            )
            return False
        unit = self.word(
            raw["unit"], tuple(PHASE_1_UNITS), f"the 'unit' of parameter {quoted(parameter_id)}", at
        )
        return False if unit is None else unit

    def parameter_value(
        self,
        kind: str,
        value: object,
        where: str,
        at: Sequence[Segment],
        unit: str | None = None,
    ) -> ParameterValue | None:
        """A value of a parameter of type ``kind``. A ``quantity`` parameter is a time, or
        of its ``unit``'s dimension when it names one (#437)."""
        if kind == "quantity":
            dimension = Dimension.TIME if unit is None else PHASE_1_UNITS[unit]
            return self.quantity(value, dimension, where, at)
        return self.number(value, where, at, integer=kind == "integer")

    # --- components ---

    def component(self, index: int, raw: Mapping[str, Any]) -> Component | None:
        component_id: str = raw["id"]
        type_name: str = raw["type"]
        params: Mapping[str, Any] = raw["params"]
        at = ("components", index)
        types = domains()[self.document["domain"]].component_types
        block = types.get(type_name)
        if block is None:
            self.issue(
                "E120",
                (*at, "type"),
                f"The 'type' of component {quoted(component_id)} is {quoted(type_name)}, which is "
                f"not a "
                f"known component type of the '{self.document['domain']}' domain.",
                f"Use one of: {', '.join(types)}."
                if types
                else "This domain has no component types in this version.",
                component_id,
            )
            return None
        complete = True
        for key in params:
            if block.setting(key) is None:
                complete = False
                self.issue(
                    "E121",
                    (*at, "params", key),
                    f"Component {quoted(component_id)} has an unknown setting {quoted(key)}.",
                    f"Remove {quoted(key)} or correct its spelling. {_settings_text(block)}",
                    component_id,
                )
        settings: dict[str, SettingValue] = {}
        for spec in block.settings:
            setting_at = (*at, "params", spec.name)
            if spec.name not in params:
                if (
                    spec.required
                    or (
                        spec.required_when is not None
                        and params.get(spec.required_when[0]) == spec.required_when[1]
                    )
                    or (spec.required_unless is not None and spec.required_unless not in params)
                ):
                    complete = False
                    self.issue(
                        "E122",
                        setting_at,
                        f"Component {quoted(component_id)} is missing the required setting "
                        f"'{spec.name}'{_condition_text(spec)}.",
                        f"Add '{spec.name}' to the 'params' of {quoted(component_id)}.",
                        component_id,
                    )
                continue
            for excluded in spec.excludes:
                if excluded in params:
                    complete = False
                    self.issue(
                        "E123",
                        (*at, "params", excluded),
                        f"Component {quoted(component_id)} has both '{spec.name}' and "
                        f"'{excluded}'; "
                        f"'{excluded}' cannot be used with '{spec.name}'.",
                        f"Remove '{excluded}' or '{spec.name}'.",
                        component_id,
                    )
            if spec.nullable and params[spec.name] is None:
                continue  # null: nothing named (a flow's end outside the model)
            value = self.setting(
                spec,
                params[spec.name],
                f"the '{spec.name}' setting of {quoted(component_id)}",
                setting_at,
                component_id,
            )
            if value is None:
                complete = False
            else:
                settings[spec.name] = value
        if not complete:
            return None
        ui = raw.get("ui")
        return Component(
            id=component_id,
            type=type_name,
            settings=MappingProxyType(settings),
            label=raw.get("label"),
            ui=MappingProxyType(ui) if ui is not None else None,
        )

    def setting(
        self,
        spec: SettingSpec,
        value: object,
        where: str,
        at: Sequence[Segment],
        component: str,
        *,
        one: bool = False,
    ) -> SettingValue | None:
        """A setting (or a field of an object setting) converted per its spec.

        ``one`` reads a single entry of a ``many`` setting.
        """
        if spec.many and not one:
            if not isinstance(value, list):
                self.wrong_kind(value, "an array", where, at, component)
                return None
            items = [
                self.setting(
                    spec, item, f"item {index + 1} of {where}", (*at, index), component, one=True
                )
                for index, item in enumerate(value)
            ]
            if any(item is None for item in items):
                return None
            return tuple(item for item in items if item is not None)
        kind = spec.kind
        if kind is SettingKind.NUMBER or kind is SettingKind.QUANTITY:
            reference = _param_ref(value)
            if reference is not None and not spec.takes_parameter:
                self.wrong_kind(value, "a value written out, not a parameter", where, at, component)
                return None
            if reference is not None:
                return reference
            if kind is SettingKind.NUMBER:
                return self.number(value, where, at, component, integer=spec.integer)
            assert spec.dimension is not None
            return self.quantity(value, spec.dimension, where, at, component)
        if kind is SettingKind.DISTRIBUTION:
            assert spec.dimension is not None
            return self.distribution(value, spec.dimension, where, at, component)
        if kind is SettingKind.BOOLEAN:
            if not isinstance(value, bool):
                self.wrong_kind(value, "true or false", where, at, component)
                return None
            return value
        if kind in _TEXTS:
            return self.written_text(kind, value, where, at, component)
        if kind is SettingKind.IDENTIFIER:
            if spec.choices:
                return self.word(value, spec.choices, where, at, component)
            if not isinstance(value, str):
                self.wrong_kind(value, "a name written as text", where, at, component)
                return None
            return value
        return self.object_setting(spec, value, where, at, component)

    def object_setting(
        self, spec: SettingSpec, value: object, where: str, at: Sequence[Segment], component: str
    ) -> SettingValue | None:
        if not isinstance(value, dict):
            self.wrong_kind(value, "an object", where, at, component)
            return None
        result: dict[str, SettingValue] = {}
        complete = True
        if spec.values is not None:
            # Keyed by the entries of another setting (`weights` by `routes`): whether the
            # keys match those entries is a meaning-pass check.
            for key, item in value.items():
                converted = self.setting(
                    spec.values,
                    item,
                    f"the {spec.values.name} of {quoted(key)} in {where}",
                    (*at, key),
                    component,
                )
                if converted is None:
                    complete = False
                else:
                    result[key] = converted
            return MappingProxyType(result) if complete else None
        known = dict.fromkeys(field.name for field in spec.fields)  # the catalogue's order
        for key in value:
            if key not in known:
                complete = False
                self.issue(
                    "E121",
                    (*at, key),
                    f"In {where}, the key {quoted(key)} is unknown.",
                    f"Remove {quoted(key)}. The keys allowed here are: {', '.join(known)}.",
                    component,
                )
        for field in spec.fields:
            if field.name not in value:
                if field.required:
                    complete = False
                    self.issue(
                        "E122",
                        (*at, field.name),
                        f"In {where}, the required key '{field.name}' is missing.",
                        f"Add '{field.name}'.",
                        component,
                    )
                continue
            converted = self.setting(
                field,
                value[field.name],
                f"the '{field.name}' of {where}",
                (*at, field.name),
                component,
            )
            if converted is None:
                complete = False
            else:
                result[field.name] = converted
        return MappingProxyType(result) if complete else None

    def wrong_kind(
        self, value: object, expected: str, where: str, at: Sequence[Segment], component: str
    ) -> None:
        self.issue(
            "E123",
            at,
            f"In {where}, {_show(value)} is given, but {expected} is expected.",
            f"Change it to {expected}; spec 2 'Block reference' lists what each setting takes.",
            component,
        )

    # --- distributions ---

    def distribution(
        self,
        value: object,
        dimension: Dimension,
        where: str,
        at: Sequence[Segment],
        component: str,
    ) -> Distribution | None:
        names = _words(list(DISTRIBUTIONS))
        if not isinstance(value, dict):
            self.issue(
                "E160",
                at,
                f"In {where}, {_show(value)} is not a distribution; an object such as "
                '{"dist": "exponential", "mean": "2 min"} is expected.',
                f"Write an object with 'dist' and its fields; 'dist' is {names}.",
                component,
            )
            return None
        if "dist" not in value:
            self.issue(
                "E160",
                (*at, "dist"),
                f"In {where}, the distribution has no 'dist' to say which distribution it is.",
                f"Add 'dist': {names}.",
                component,
            )
            return None
        name = value["dist"]
        spec = DISTRIBUTIONS.get(name) if isinstance(name, str) else None
        if spec is None:
            self.issue(
                "E160",
                (*at, "dist"),
                f"In {where}, 'dist' is {_show(name)}, which is not a known distribution.",
                f"Use {names}.",
                component,
            )
            return None
        allowed = spec.field_names()
        complete = True
        for key in value:
            if key != "dist" and key not in allowed:
                complete = False
                self.issue(
                    "E160",
                    (*at, key),
                    f"In {where}, the '{spec.name}' distribution has an unknown field "
                    f"{quoted(key)}.",
                    f"Remove {quoted(key)}. The fields of '{spec.name}' are {_words(allowed)}.",
                    component,
                )
        present = [form for form in spec.forms if any(field.name in value for field in form)]
        if len(present) > 1:
            first, second = present[0][0].name, present[1][0].name
            self.issue(
                "E160",
                (*at, second),
                f"In {where}, the '{spec.name}' distribution has both '{first}' and "
                f"'{second}'; only one may be given.",
                f"Remove '{first}' or '{second}'.",
                component,
            )
            return None
        form = present[0] if present else spec.forms[0]
        for field in form:
            if field.name not in value:
                complete = False
                needed = (
                    _words([alternative[0].name for alternative in spec.forms])
                    if len(spec.forms) > 1
                    else f"'{field.name}'"
                )
                self.issue(
                    "E160",
                    (*at, field.name),
                    f"In {where}, the '{spec.name}' distribution is missing {needed}.",
                    f"Add {needed}.",
                    component,
                )
        if not complete:
            return None
        return self.distribution_fields(spec.name, form, value, dimension, where, at, component)

    def distribution_fields(
        self,
        name: str,
        form: tuple[FieldSpec, ...],
        value: Mapping[str, Any],
        dimension: Dimension,
        where: str,
        at: Sequence[Segment],
        component: str,
    ) -> Distribution | None:
        fields: dict[str, Scalar] = {}
        values: tuple[Scalar, ...] | None = None
        data: DataRef | None = None
        complete = True
        for field in form:
            raw = value[field.name]
            field_where = f"the '{field.name}' field of {where}"
            field_at = (*at, field.name)
            if field.kind is FieldKind.DATA:
                data = self.data_reference(raw, field_where, field_at, component)
                complete = complete and data is not None
            elif field.many:
                if not isinstance(raw, list):
                    complete = False
                    self.issue(
                        "E160",
                        field_at,
                        f"In {where}, '{field.name}' is {_show(raw)}, but an array is expected.",
                        f'Write \'{field.name}\' as an array, as in ["1 min", "2 min"].',
                        component,
                    )
                    continue
                items = [
                    self.scalar(
                        field.kind,
                        dimension,
                        item,
                        f"value {index + 1} of {field_where}",
                        (*field_at, index),
                        component,
                    )
                    for index, item in enumerate(raw)
                ]
                if any(item is None for item in items):
                    complete = False
                else:
                    values = tuple(item for item in items if item is not None)
            else:
                converted = self.scalar(
                    field.kind, dimension, raw, field_where, field_at, component
                )
                if converted is None:
                    complete = False
                else:
                    fields[field.name] = converted
        if not complete:
            return None
        return Distribution(name, MappingProxyType(fields), values=values, data=data)

    def scalar(
        self,
        kind: FieldKind,
        dimension: Dimension,
        value: object,
        where: str,
        at: Sequence[Segment],
        component: str,
    ) -> Scalar | None:
        """A distribution field: a quantity of the setting's dimension, or a plain number."""
        reference = _param_ref(value)
        if reference is not None:
            return reference
        if kind is FieldKind.NUMBER or dimension is Dimension.DIMENSIONLESS:
            return self.number(value, where, at, component)
        return self.quantity(value, dimension, where, at, component)

    def data_reference(
        self, value: object, where: str, at: Sequence[Segment], component: str
    ) -> DataRef | None:
        if (
            isinstance(value, dict)
            and set(value) == set(DATA_FIELDS)
            and all(isinstance(value[key], str) for key in DATA_FIELDS)
        ):
            return DataRef(file=value["file"], column=value["column"])
        self.issue(
            "E160",
            at,
            f"In {where}, {_show(value)} is not a data reference; an object with 'file' and "
            "'column', both text, is expected.",
            'Write it as {"file": "<file in data/>", "column": "<column>"}.',
            component,
        )
        return None

    # --- connections ---

    def connection(self, index: int, raw: Mapping[str, Any]) -> Connection | None:
        ends: list[Endpoint] = []
        for key in ("from", "to"):
            text: str = raw[key]
            component, dot, port = text.partition(".")
            if not (dot and component and port):
                self.issue(
                    "E130",
                    ("connections", index, key),
                    f"The '{key}' end of connection {index + 1} is {_show(text)}, which does "
                    "not name a component and a port.",
                    "Write the component id, a dot and the port, as in 'till.out'.",
                )
            else:
                ends.append(Endpoint(component, port))
        if len(ends) != 2:
            return None
        return Connection(origin=ends[0], destination=ends[1])

    # --- experiments ---

    def experiment(self, index: int, raw: Mapping[str, Any]) -> Experiment | None:
        experiment_id: str = raw["id"]
        at = ("experiments", index)
        before = len(self.issues)

        def where(key: str) -> str:
            return f"the '{key}' of experiment {quoted(experiment_id)}"

        length = self.quantity(raw["length"], Dimension.TIME, where("length"), (*at, "length"))
        warmup: Quantity | None = Quantity(0.0, Dimension.TIME)
        if "warmup" in raw:
            warmup = self.quantity(raw["warmup"], Dimension.TIME, where("warmup"), (*at, "warmup"))
        deterministic = domains()[self.document["domain"]].deterministic
        replications: int | float | None = 1 if deterministic else _REPLICATIONS
        if "replications" in raw:
            replications = self.number(
                raw["replications"], where("replications"), (*at, "replications"), integer=True
            )
        seed_chosen = "seed" not in raw
        seed: int | float | None
        if seed_chosen:
            seed = self.seed_source()
        else:
            seed = self.number(raw["seed"], where("seed"), (*at, "seed"), integer=True)
        confidence: int | float | None = _CONFIDENCE
        if "confidence" in raw:
            confidence = self.number(raw["confidence"], where("confidence"), (*at, "confidence"))
        record_interval, time_step, grid = self.recording(raw, at, where, length)
        scenarios = self.scenarios(
            f"experiment {quoted(experiment_id)}", raw.get("scenarios") or [], at
        )
        search = self.search(experiment_id, raw["search"], at) if "search" in raw else None
        if len(self.issues) != before:
            return None
        assert length is not None and warmup is not None and record_interval is not None
        assert isinstance(replications, int) and isinstance(seed, int)
        assert confidence is not None
        return Experiment(
            id=experiment_id,
            length=length,
            warmup=warmup,
            replications=replications,
            seed=seed,
            seed_chosen=seed_chosen,
            scenarios=scenarios,
            default_scenario_added=not raw.get("scenarios"),
            confidence=confidence,
            record_interval=record_interval,
            search=search,
            time_step=time_step,
            grid=grid,
        )

    def scenarios(
        self, owner: str, raw: list[Mapping[str, Any]], at: tuple[Segment, ...]
    ) -> tuple[Scenario, ...]:
        """The scenarios of ``owner``, an experiment or a plan; none given (or an
        empty list) is the one ``default`` scenario with an empty ``set``."""
        if not raw:
            return (Scenario(id=_DEFAULT_SCENARIO, set=MappingProxyType({})),)
        scenarios: list[Scenario] = []
        for index, entry in enumerate(raw):
            scenario_id: str = entry["id"]
            values: dict[str, ParameterValue] = {}
            for parameter_id, value in entry["set"].items():
                value_at = (*at, "scenarios", index, "set", parameter_id)
                parameter = self.parameters.get(parameter_id)
                if parameter is None:
                    if parameter_id not in self.document.get("parameters", {}):
                        self.issue(
                            "E150",
                            value_at,
                            f"Scenario {quoted(scenario_id)} of {owner} sets "
                            f"{quoted(parameter_id)}, which is not a parameter.",
                            f"Add a parameter {quoted(parameter_id)} to 'parameters', or correct "
                            "the name.",
                        )
                    # A parameter that failed to load has its own issue already.
                    continue
                converted = self.parameter_value(
                    parameter.type,
                    value,
                    f"the value of {quoted(parameter_id)} in scenario {quoted(scenario_id)} of "
                    f"{owner}",
                    value_at,
                    parameter.unit,
                )
                if converted is not None:
                    values[parameter_id] = converted
            scenarios.append(Scenario(id=scenario_id, set=MappingProxyType(values)))
        return tuple(scenarios)

    def search(
        self, experiment_id: str, raw: Mapping[str, Any], at: tuple[Segment, ...]
    ) -> Search | None:
        """The search with spec 1 defaults: ``budget`` 50, ``replications`` 10, and
        ``variables`` every parameter with both ``min`` and ``max``, in file order."""
        search_at = (*at, "search")

        def where(key: str) -> str:
            return f"the '{key}' of the search of experiment {quoted(experiment_id)}"

        budget: int | float | None = _SEARCH_BUDGET
        if "budget" in raw:
            budget = self.number(
                raw["budget"], where("budget"), (*search_at, "budget"), integer=True
            )
        replications: int | float | None = _SEARCH_REPLICATIONS
        if "replications" in raw:
            replications = self.number(
                raw["replications"],
                where("replications"),
                (*search_at, "replications"),
                integer=True,
            )
        if "variables" in raw:
            variables = tuple(raw["variables"])
        else:
            variables = tuple(
                parameter.id
                for parameter in self.parameters.values()
                if parameter.min is not None and parameter.max is not None
            )
        zone = None
        if "indifference_zone" in raw:
            zone = self.metric_value(
                raw["indifference_zone"],
                where("indifference_zone"),
                (*search_at, "indifference_zone"),
            )
            if zone is None:
                return None
        objectives = self.search_objectives(experiment_id, raw, search_at)
        if not isinstance(budget, int) or not isinstance(replications, int) or objectives is None:
            return None
        return Search(
            objective=objectives[0] if objectives else raw["objective"],
            budget=budget,
            variables=variables,
            replications=replications,
            indifference_zone=zone,
            objectives=objectives,
        )

    def search_objectives(
        self, experiment_id: str, raw: Mapping[str, Any], at: tuple[Segment, ...]
    ) -> tuple[str, ...] | None:
        """A Pareto search's ``objectives`` (format 0.10, #350), ``()`` without the key, or
        ``None`` with E522: given with ``objective`` or an ``indifference_zone``, fewer than
        two, or one named twice (at the repeat)."""
        if "objectives" not in raw:
            return ()
        listed: list[str] = raw["objectives"]
        name = f"The search of experiment {quoted(experiment_id)}"
        problems: list[tuple[tuple[Segment, ...], str, str]] = []
        if "objective" in raw:
            problems.append(
                (
                    (*at, "objectives"),
                    f"{name} gives both 'objective' and 'objectives'.",
                    "Keep 'objective' for one objective, or 'objectives' for two or more.",
                )
            )
        elif len(listed) < 2:
            problems.append(
                (
                    (*at, "objectives"),
                    f"{name} lists fewer than two 'objectives'.",
                    "List two or more objectives, or name one in 'objective'.",
                )
            )
        if "indifference_zone" in raw:
            problems.append(
                (
                    (*at, "indifference_zone"),
                    f"{name} has 'objectives' and an 'indifference_zone'; ranking and selection "
                    "compares settings on one objective.",
                    "Remove 'indifference_zone', or search one 'objective'.",
                )
            )
        problems += [
            (
                (*at, "objectives", number),
                f"{name} lists the objective {quoted(item)} a second time.",
                "List each objective once.",
            )
            for number, item in enumerate(listed)
            if listed.index(item) < number
        ]
        for where, message, hint in problems:
            self.issue("E522", where, message, hint)
        return None if problems else tuple(listed)

    # --- objectives and constraints of a process model ---

    def metric_objective(self, index: int, raw: Mapping[str, Any]) -> MetricObjective | None:
        sense = self.word(
            raw["sense"],
            _SENSES,
            f"the 'sense' of objective {quoted(raw['id'])}",
            ("objectives", index, "sense"),
        )
        if sense is None:
            return None
        return MetricObjective(id=raw["id"], metric=raw["metric"], sense=sense)  # type: ignore[arg-type]

    def metric_value(
        self, raw_value: object, where: str, at: Sequence[Segment]
    ) -> int | float | Quantity | None:
        """A value compared with a metric: a plain number, a time quantity, or (format 0.3,
        #77) a rate quantity, by the unit it is written in. Whether the kind fits the metric
        is a meaning-pass check."""
        if is_number(raw_value):
            return self.number(raw_value, where, at)
        written = quantity_dimension(raw_value) if isinstance(raw_value, str) else None
        dimension = Dimension.RATE if written is Dimension.RATE else Dimension.TIME
        return self.quantity(raw_value, dimension, where, at)

    def metric_constraint(self, index: int, raw: Mapping[str, Any]) -> MetricConstraint | None:
        constraint_id: str = raw["id"]
        at = ("constraints", index)
        op = self.word(
            raw["op"], _METRIC_OPS, f"the 'op' of constraint {quoted(constraint_id)}", (*at, "op")
        )
        # A plain number, a time quantity, or (format 0.3, #77) a rate quantity, by the unit
        # it is written in. Whether the kind fits the metric is a meaning-pass check.
        where = f"the 'value' of constraint {quoted(constraint_id)}"
        value = self.metric_value(raw["value"], where, (*at, "value"))
        if op is None or value is None:
            return None
        return MetricConstraint(
            id=constraint_id,
            metric=raw["metric"],
            op=op,  # type: ignore[arg-type]  # one of _METRIC_OPS
            value=value,
        )

    # --- the optimization domain ---

    def program(self) -> tuple[IndexedProgram, LinearProgram | None] | None:
        """The program as declared, and expanded into the flat layout (spec 2 "Indexed
        problems"). A declaration with an issue that stops the expansion (E175 for a term,
        E176 to E178, E123 for a table value, coefficient or ``rhs``) gives ``None``; one with
        a name too long to repeat (E111 in the meaning pass) is not expanded (#727)."""
        document = self.document
        before = len(self.issues)
        sets, aliases = self.set_members(document.get("sets", {}))
        for name, members in sets.items():
            if not members and name not in aliases:
                self.issue(
                    "E177",
                    ("sets", name),
                    f"The set {quoted(name)} has no members.",
                    f"Add at least one member to {quoted(name)}, or remove the set and what uses "
                    f"it.",
                )
        raw_tables: dict[str, Any] = document.get("tables", {})
        tables: dict[str, Table] = {}
        for name, raw in raw_tables.items():
            table = self.table(name, raw, sets)
            if table is not None:
                tables[name] = table
        index = _Index(sets, tables, frozenset(raw_tables), {}, aliases)
        variables: list[IndexedVariable] = []
        for position, raw in enumerate(document["variables"]):
            variable = self.variable(position, raw, index)
            if variable is not None:
                variables.append(variable)
        objective_raw = document["objective"]
        sense = self.word(
            objective_raw["sense"], _SENSES, "the 'sense' of the objective", ("objective", "sense")
        )
        objective_linear = self.linear(
            objective_raw.get("linear", {}), "the objective", ("objective",)
        )
        objective_terms = self.terms(
            objective_raw.get("terms", []), OBJECTIVE, ("objective",), (), index
        )
        constraints: list[IndexedConstraint] = []
        for position, raw in enumerate(document.get("constraints", [])):
            at = ("constraints", position)
            constraint_id: str = raw["id"]
            owner = f"constraint {quoted(constraint_id)}"
            over = self.index_sets(raw.get("for", []), sets, f"The 'for' of {owner}", (*at, "for"))
            linear = self.linear(raw.get("linear", {}), owner, at)
            terms = self.terms(raw.get("terms", []), owner, at, over, index)
            op = self.word(
                raw["op"],
                _LINEAR_OPS,
                f"the 'op' of constraint {quoted(constraint_id)}",
                (*at, "op"),
            )
            rhs = self.rhs(raw["rhs"], owner, at, over, index)
            expression = self.optional_expression(raw, owner, at)
            if (
                over is not None
                and linear is not None
                and terms is not None
                and op is not None
                and rhs is not None
            ):
                constraints.append(
                    IndexedConstraint(
                        id=constraint_id,
                        over=over,
                        linear=linear,
                        terms=terms,
                        op=op,  # type: ignore[arg-type]  # one of _LINEAR_OPS
                        rhs=rhs,
                        expression=expression,
                    )
                )
        trade_off = self.trade_off(document["trade_off"]) if "trade_off" in document else None
        settings = self.solver_settings(document.get("solver", {}))
        if (
            len(self.issues) != before
            or self.lacks_parameter
            or sense is None
            or objective_linear is None
            or objective_terms is None
        ):
            return None
        tables |= index.made
        declared = IndexedProgram(
            trade_off=trade_off,
            aliases=MappingProxyType(aliases),
            sets=MappingProxyType(sets),
            tables=MappingProxyType(tables),
            varied=Varied(MappingProxyType(self.places), MappingProxyType(self.products)),
            variables=tuple(variables),
            objective=IndexedObjective(
                sense=sense,  # type: ignore[arg-type]  # one of _SENSES
                linear=objective_linear,
                terms=objective_terms,
                expression=self.optional_expression(objective_raw, OBJECTIVE, ("objective",)),
            ),
            constraints=tuple(constraints),
        )
        if repeats_a_long_name(declared):
            return declared, None
        try:
            return declared, replace(expand(declared), settings=settings)
        except CoefficientTooLarge as problem:
            place: Segments = (
                ("objective",)
                if problem.constraint is None
                else ("constraints", problem.constraint)
            )
            where = (
                "the objective"
                if problem.constraint is None
                else f"constraint {quoted(declared.constraints[problem.constraint].id)}"
            )
            if problem.inexact:
                self.issue(
                    "E197",
                    (*place, "terms", problem.term, "coefficient"),
                    f"The 'coefficient' of term {problem.term + 1} in {where}, added to the "
                    f"other coefficients of {quoted(problem.variable)}, gives a whole number a "
                    f"float "
                    "cannot hold exactly, and the solver works in floats.",
                    "Write coefficients whose sum is at most 2**53 (9,007,199,254,740,992) in "
                    "size, or one a float holds exactly.",
                )
                return None
            self.issue(
                "E123",
                (*place, "terms", problem.term, "coefficient"),
                f"The 'coefficient' of term {problem.term + 1} in {where}, added to the other "
                f"coefficients of {quoted(problem.variable)}, gives a number too large to compute.",
                "Write coefficients whose sum is a number of at most about 1.8e308.",
            )
            return None

    def solver_settings(self, raw: Mapping[str, Any]) -> SolverSettings:
        """The ``solver`` object (format 0.7; #347): ``time_limit``, a time above zero, in
        seconds, and ``mip_gap``, a plain number from 0 to 1. Each problem is an issue
        (E140 or E141 for the time, E123 for a value out of its range or of the wrong kind)."""
        time_limit: float | None = None
        if "time_limit" in raw:
            where, at = "the 'time_limit' of 'solver'", ("solver", "time_limit")
            limit = self.quantity(raw["time_limit"], Dimension.TIME, where, at)
            if limit is not None and limit.magnitude <= 0:
                self.issue(
                    "E123",
                    at,
                    f"In {where}, {_show(raw['time_limit'])} is not above zero.",
                    "Write a time above zero, such as \"5 min\", or remove 'time_limit'.",
                )
            elif limit is not None:
                time_limit = limit.magnitude
        mip_gap: float | None = None
        if "mip_gap" in raw:
            where, at = "the 'mip_gap' of 'solver'", ("solver", "mip_gap")
            gap = self.number(raw["mip_gap"], where, at)
            if gap is not None and not 0 <= gap <= 1:
                self.issue(
                    "E123",
                    at,
                    f"In {where}, {_show(gap)} is outside 0 to 1.",
                    "Write the gap as a fraction from 0 to 1, such as 0.01 for 1%.",
                )
            elif gap is not None:
                mip_gap = float(gap)
        return SolverSettings(time_limit=time_limit, mip_gap=mip_gap)

    def optional_expression(
        self, holder: Mapping[str, Any], owner: str, at: Segments
    ) -> Expression | None:
        """The ``expression`` of the objective or a constraint (format 0.5; #348), or
        ``None`` when it has none or it has issues (which the caller counts)."""
        if "expression" not in holder:
            return None
        return self.expression(holder["expression"], owner, (*at, "expression"))

    def expression(self, raw: object, owner: str, at: Segments) -> Expression | None:
        """One node of a nonlinear expression and those under it (spec 1 "Nonlinear
        expressions"): E520 for a node of no known form, E123 or E197 for a number. The
        JSON nesting limit (64 levels) bounds the recursion."""
        where = f"the 'expression' of {owner}"
        if is_number(raw):
            number = self.exact_number(raw, where, at)
            return None if number is None else Expression("number", number=number)
        if isinstance(raw, dict) and len(raw) == 1:
            ((kind, value),) = raw.items()
            if kind == "variable" and isinstance(value, str):
                return Expression("variable", name=value)
            if kind in FUNCTIONS:
                child = self.expression(value, owner, (*at, kind))
                return None if child is None else Expression(kind, (child,))
            fits = _ARITY.get(kind)
            if fits is not None and isinstance(value, list) and fits(len(value)):
                return self.expression_node(kind, value, owner, (*at, kind))
        place = (*at, "variable") if isinstance(raw, dict) and set(raw) == {"variable"} else at
        self.issue(
            "E520",
            place,
            f"In {where}, {_show(raw)} is not an expression node.",
            'Write a number, {"variable": "<id>"}, {"sum": [...]}, {"product": [...]}, '
            '{"divide": [a, b]}, {"power": [a, <number>]}, or one of '
            f"{', '.join(FUNCTIONS)} with one expression.",
        )
        return None

    def expression_node(
        self, kind: str, value: Sequence[object], owner: str, at: Segments
    ) -> Expression | None:
        """A ``sum``, ``product``, ``divide`` or ``power`` node whose argument count fits."""
        if kind == "power" and not is_number(value[1]):
            self.issue(
                "E520",
                (*at, 1),
                f"In the 'expression' of {owner}, the exponent {_show(value[1])} is not a number.",
                'Write the exponent as a plain number, as in {"power": [x, 2]}.',
            )
            return None
        args = [self.expression(item, owner, (*at, place)) for place, item in enumerate(value)]
        found = [item for item in args if item is not None]
        return Expression(kind, tuple(found)) if len(found) == len(args) else None

    def trade_off(self, raw: Mapping[str, Any]) -> TradeOff | None:
        """The ``trade_off`` (format 0.4; #349): its method, its goals beside ``objective``
        and its points per goal (5 when left out). E123 for a word or count out of its list
        or range; E521 for no goal, a goal id used twice or named ``objective``, or more
        than ``MAX_SOLVES`` solves."""
        at: Segments = ("trade_off",)
        method = self.word(raw["method"], _METHODS, "the 'method' of 'trade_off'", (*at, "method"))
        points: int | float | None = 5
        if "points" in raw:
            where = "the 'points' of 'trade_off'"
            points = self.number(raw["points"], where, (*at, "points"), integer=True)
            if points is not None and not 2 <= points <= 101:
                self.issue(
                    "E123",
                    (*at, "points"),
                    f"In {where}, {points} is outside 2 to 101.",
                    "Take from 2 to 101 points along each goal.",
                )
                points = None
        goals = self.goals(raw["objectives"])
        if method is None or points is None or goals is None:
            return None
        if solve_count(method, len(goals) + 1, int(points)) > MAX_SOLVES:
            self.issue(
                "E521",
                (*at, "points"),
                f"The 'trade_off' needs more than {MAX_SOLVES:,} solves with {len(goals) + 1} "
                f"objectives and {points} points along each.",
                "Take fewer points, or fewer objectives.",
            )
            return None
        return TradeOff(method, goals, int(points))  # type: ignore[arg-type]  # one of _METHODS

    def goals(self, raw: Sequence[Mapping[str, Any]]) -> tuple[Goal, ...] | None:
        """The objectives of a ``trade_off`` beside ``objective``: at least one, each with
        its own id other than ``objective``."""
        at: Segments = ("trade_off", "objectives")
        if not raw:
            self.issue(
                "E521",
                at,
                "The 'objectives' of 'trade_off' is empty.",
                "Add the objective to weigh against 'objective'.",
            )
            return None
        goals: list[Goal] = []
        seen = set(RESERVED_GOAL_IDS)
        before = len(self.issues)
        for position, item in enumerate(raw):
            here = (*at, position)
            if item["id"] in seen:
                self.issue(
                    "E521",
                    (*here, "id"),
                    f"The goal id {quoted(item['id'])} is already used in 'trade_off'.",
                    "Give each goal its own id other than 'objective' and 'variables'.",
                )
            seen.add(item["id"])
            owner = f"goal {quoted(item['id'])}"
            sense = self.word(item["sense"], _SENSES, f"the 'sense' of {owner}", (*here, "sense"))
            linear = self.linear(item["linear"], owner, here)
            if sense is not None and linear is not None:
                goals.append(Goal(item["id"], sense, linear))  # type: ignore[arg-type]
        return tuple(goals) if len(self.issues) == before else None

    def set_members(
        self, raw: Mapping[str, Any]
    ) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
        """Each set's members, in the order the file declares the sets, and each alias with
        the set it names (format 0.4; #258). An alias names a set with members: one naming
        no set, or another alias, is E176 and has no members."""
        aliases = {name: value["alias"] for name, value in raw.items() if isinstance(value, dict)}
        listed = {name: tuple(value) for name, value in raw.items() if name not in aliases}
        for name, target in aliases.items():
            if target in listed:
                continue
            what = "an alias itself" if target in aliases else "not a set in 'sets'"
            self.issue(
                "E176",
                ("sets", name, "alias"),
                f"The set {quoted(name)} is an alias of {quoted(target)}, which is {what}.",
                "An alias names a set that lists its members; name that set instead.",
            )
        members = {name: listed.get(aliases.get(name, name), ()) for name in raw}
        return members, aliases

    def variable(
        self, position: int, raw: Mapping[str, Any], index: _Index
    ) -> IndexedVariable | None:
        """A declared variable: its type, its ``over`` and its bounds, each a number or, in
        format 0.4, a table over sets of its ``over`` (#258)."""
        at = ("variables", position)
        variable_id: str = raw["id"]
        kind = self.word(
            raw["type"],
            _VARIABLE_TYPES,
            f"the 'type' of variable {quoted(variable_id)}",
            (*at, "type"),
        )
        over = self.index_sets(
            raw.get("over", []),
            index.sets,
            f"The 'over' of variable {quoted(variable_id)}",
            (*at, "over"),
        )
        # The first variable of an id is the one a term names (a repeat is E110).
        index.variables.setdefault(variable_id, over)
        bounds: dict[str, int | float | TableRef | None] = {}
        complete = True
        for key in ("lower", "upper"):
            where = f"the '{key}' of variable {quoted(variable_id)}"
            bounds[key] = (
                self.bound(raw[key], where, (*at, key), over, index) if key in raw else None
            )
            complete = complete and (key not in raw or bounds[key] is not None)
        if kind is None or over is None or not complete:
            return None
        return IndexedVariable(
            id=variable_id,
            type=kind,  # type: ignore[arg-type]  # one of _VARIABLE_TYPES
            lower=bounds["lower"],
            upper=bounds["upper"],
            over=over,
        )

    def index_sets(
        self, names: Sequence[str], sets: Mapping[str, tuple[str, ...]], where: str, at: Segments
    ) -> tuple[str, ...] | None:
        """The set ids of an ``over`` or ``for``: E176 for one that is not in ``sets``, E178
        for one named twice; ``None`` when either."""
        complete = True
        seen: set[str] = set()
        for position, name in enumerate(names):
            if name not in sets:
                self.issue(
                    "E176",
                    (*at, position),
                    f"{where} names the set {quoted(name)}, which is not in 'sets'.",
                    _missing_hint("set", name, sets, "sets"),
                )
                complete = False
            elif name in seen:
                self.issue(
                    "E178",
                    (*at, position),
                    f"{where} names the set {quoted(name)} twice, so its members cannot be told "
                    f"apart.",
                    f"Name {quoted(name)} once; a flow between members of one set is not "
                    f"supported yet.",
                )
                complete = False
            seen.add(name)
        return tuple(names) if complete else None

    def table(
        self, name: str, raw: Mapping[str, Any], sets: Mapping[str, tuple[str, ...]]
    ) -> Table | None:
        """A table: its ``over`` checked, then its ``values`` read against its sets."""
        at = ("tables", name)
        over = self.index_sets(
            raw["over"], sets, f"The 'over' of table {quoted(name)}", (*at, "over")
        )
        if over is None:
            return None
        values: dict[tuple[str, ...], int | float] = {}
        before = len(self.issues)
        self.table_values(name, raw["values"], over, sets, (), (*at, "values"), values)
        cells = math.prod(len(set(sets[each])) for each in over)  # a repeat is E110
        if len(self.issues) != before or len(values) < cells:  # a parameter that failed to load
            return None
        return Table(over=over, values=MappingProxyType(values))

    def table_values(
        self,
        name: str,
        value: object,
        over: tuple[str, ...],
        sets: Mapping[str, tuple[str, ...]],
        members: tuple[str, ...],
        at: Segments,
        values: dict[tuple[str, ...], int | float],
    ) -> None:
        """One level of a table's nested ``values``: an object keyed by exactly the members
        of the next set, down to a plain number (E177 for the shape, E123 for a value)."""
        label = quoted(str(at[-1]))
        if len(members) == len(over):
            number = self.table_value(name, value, len(over), at)
            if number is not None:
                values[members] = number
            return
        set_name = over[len(members)]
        if not isinstance(value, dict):
            self.not_by_member(name, value, set_name, sets[set_name], at)
            return
        for member in sets[set_name]:
            if member not in value:
                self.issue(
                    "E177",
                    at,
                    f"In table {quoted(name)}, {label} has no value for {quoted(member)} of the "
                    f"set "
                    f"{quoted(set_name)}.",
                    f"Add {quoted(member)} to {label}.",
                )
        known = frozenset(sets[set_name])
        last = len(members) == len(over) - 1
        for key, item in value.items():
            if last and key in known and is_finite_real(item) and floats_exactly(item):
                values[*members, key] = item  # As ``exact_number`` reads it, in bulk (#696).
            elif key not in known:
                self.issue(
                    "E177",
                    (*at, key),
                    f"In table {quoted(name)}, {quoted(key)} is not a member of the set "
                    f"{quoted(set_name)}.",
                    f"Remove {quoted(key)}, or add it to the set {quoted(set_name)}.",
                )
            else:
                self.table_values(name, item, over, sets, (*members, key), (*at, key), values)

    def table_value(self, name: str, value: object, sets: int, at: Segments) -> int | float | None:
        """One number of the table ``name``, over ``sets`` sets: a plain one, a parameter or a
        product of these."""
        where = f"table {quoted(name)} at {quoted(str(at[-1]))}"
        if isinstance(value, dict) and len(value) == 1 and {"$param", "product"} & set(value):
            return self.cell(value, where, at)
        if isinstance(value, dict | list):
            self.issue(
                "E177",
                at,
                f"In table {quoted(name)}, {quoted(str(at[-1]))} must be a number, since the table "
                f"is over {sets} set(s), not {_kind(value)}.",
                "Write one number here, or correct the table's 'over'.",
            )
            return None
        return self.exact_number(value, where, at)

    def not_by_member(
        self, name: str, value: object, set_name: str, members: Sequence[str], at: Segments
    ) -> None:
        """E177 for a ``value`` in table ``name`` that is no object keyed by the ``members`` of
        the set ``set_name``, which may have none (#742)."""
        self.issue(
            "E177",
            at,
            f"In table {quoted(name)}, {quoted(str(at[-1]))} must be an object keyed by the "
            f"members of the set {quoted(set_name)}, not {_kind(value)}.",
            f"Write an object with one key for each of {_words(members)}."
            if members
            else f"Add at least one member to the set {quoted(set_name)}, then write an object "
            "with one key for each.",
        )

    def amount(
        self, value: object, where: str, at: Segments, *, tables: bool = True, inside: bool = False
    ) -> Amount | None:
        """What a plan may write for a number (#835): a plain number, a ``{"$param": "id"}``, a
        ``{"$table": "id"}`` with ``tables``, or, but ``inside`` one, a ``product`` of these. E123
        for anything else, E150 or E152 for a parameter that cannot stand there."""
        if isinstance(value, dict) and len(value) == 1:
            ((key, held),) = value.items()
            if key == "$table" and tables and isinstance(held, str):
                return TableRef(held)
            if key == "$param" and isinstance(held, str):
                return self.plan_parameter(held, where, at)
            if key == "product" and isinstance(held, list) and held and not inside:
                factors = [
                    self.amount(item, where, (*at, key, place), tables=tables, inside=True)
                    for place, item in enumerate(held)
                ]
                found = [item for item in factors if item is not None]
                if len(found) < len(factors):
                    return None
                return Product(tuple(item for item in found if not isinstance(item, Product)))
        if isinstance(value, dict | str):
            table = ', {"$table": "<table id>"} naming a table' if tables else ""
            self.issue(
                "E123",
                at,
                f"In {where}, {_show(value)} is not a number{', a table' if tables else ''} or a "
                "parameter.",
                f'Write a number{table}, {{"$param": "<parameter id>"}} naming a parameter'
                + ("." if inside else ', or {"product": [...]} of these.'),
            )
            return None
        return self.exact_number(value, where, at)

    def plan_parameter(self, name: str, where: str, at: Segments) -> ParamRef | None:
        """The parameter ``name`` where a plan takes a number: E150 when there is none, E152
        for a ``quantity``, since a plan has no units to convert it to (#835)."""
        parameter = self.parameters.get(name)
        if parameter is None:
            if name not in self.document.get("parameters", {}):
                self.issue(
                    "E150",
                    at,
                    f"In {where}, {quoted(name)} is not a parameter.",
                    f"Add a parameter {quoted(name)} to 'parameters', or correct the name.",
                )
            else:
                self.lacks_parameter = True
            return None
        if parameter.type == "quantity":
            self.issue(
                "E152",
                at,
                f"In {where}, the parameter {quoted(name)} is a quantity with a unit, and a plan "
                "takes plain numbers.",
                f"Make {quoted(name)} a 'number', in the unit that the plan is written in.",
            )
            return None
        return ParamRef(name)

    def settled(
        self, amount: Amount, where: str, at: Segments, index: _Index
    ) -> int | float | TableRef | None:
        """``amount`` at the parameters' own values: a number, or the table it names or a
        product of tables becomes (#835). What was written is kept for a scenario."""
        if isinstance(amount, Product) and tables_of(amount):
            return self.settled_product(amount, where, at, index)
        if isinstance(amount, ParamRef | Product):
            return self.worked_out(amount, where, at)
        return amount

    def worked_out(
        self, amount: ParamRef | Product, where: str, at: Segments
    ) -> int | float | None:
        """The number of an ``amount`` without a table, which ``places`` keeps."""
        try:
            number = number_of(amount, parameter_values(self.parameters))
        except AmountTooLarge as problem:
            self.too_large(problem, where, at)
            return None
        self.places[at] = amount
        return number

    def settled_product(
        self, product: Product, where: str, at: Segments, index: _Index
    ) -> TableRef | None:
        """The table that stands for a ``product`` of tables, made once for each product."""
        if product in self.named:
            return TableRef(self.named[product])
        if any(item.table not in index.tables for item in tables_of(product)):
            return None  # a table with issues of its own
        values = parameter_values(self.parameters)
        try:
            table = product_table(product, index.tables, index.sets, values)
        except AmountTooLarge as problem:
            self.too_large(problem, where, at)
            return None
        name = f"#{len(self.products)}"
        self.products[name] = (product, at)
        self.named[product] = name
        index.made[name] = table
        return TableRef(name)

    def too_large(self, problem: AmountTooLarge, where: str, at: Segments) -> None:
        """E197 for a number that only a whole number too long for a float can write, E123 for
        one beyond every float."""
        self.issue(
            "E197" if problem.inexact else "E123",
            at,
            f"In {where}, the parameters and factors give "
            + (
                "a whole number a float cannot hold exactly, and the solver works in floats."
                if problem.inexact
                else "a number too large to compute."
            ),
            "Write factors whose product is at most 2**53 (9,007,199,254,740,992) in size."
            if problem.inexact
            else "Write factors whose product is at most about 1.8e308.",
        )

    def cell(self, value: object, where: str, at: Segments) -> int | float | None:
        """A number that a table's cell or a ``linear`` takes: no table can stand there."""
        amount = self.amount(value, where, at, tables=False)
        if isinstance(amount, ParamRef | Product):
            return self.worked_out(amount, where, at)
        assert not isinstance(amount, TableRef)
        return amount

    def exact_number(self, value: object, where: str, at: Segments) -> int | float | None:
        """A plain number a float holds exactly (E123, then E197; #259)."""
        return self.exact(self.number(value, where, at), where, at)

    def known_table(self, ref: TableRef, where: str, at: Segments, index: _Index) -> Table | None:
        """The table ``ref`` names; E176 when no table has that id. ``None`` also for a table
        with issues of its own, which are reported where it is declared."""
        if ref.table not in index.table_names:
            self.issue(
                "E176",
                at,
                f"{where} names the table {quoted(ref.table)}, which is not in 'tables'.",
                _missing_hint("table", ref.table, index.table_names, "tables"),
            )
            return None
        return index.tables.get(ref.table)

    def terms(
        self,
        raw: Sequence[Mapping[str, Any]],
        owner: str,
        at: Segments,
        bound: tuple[str, ...] | None,
        index: _Index,
    ) -> tuple[Term, ...] | None:
        """The ``terms`` of the objective or a constraint whose ``for`` is ``bound``
        (``None`` when the ``for`` has issues, so nothing is checked against it)."""
        terms: list[Term] = []
        complete = True
        for position, item in enumerate(raw):
            term_at = (*at, "terms", position)
            place = f"the 'coefficient' of term {position + 1} in {owner}"
            variable: str = item["variable"]
            written = self.amount(item.get("coefficient", 1), place, (*term_at, "coefficient"))
            if variable not in index.variables:
                self.issue(
                    "E175",
                    (*term_at, "variable"),
                    f"The 'variable' of term {position + 1} in {owner} names {quoted(variable)}, "
                    f"which "
                    "is not a variable in 'variables'.",
                    _missing_hint("variable", variable, index.variables, "variables"),
                )
                complete = False
            read, term_index = self.term_index(item.get("index"), variable, owner, term_at, index)
            if written is None or not read:
                complete = False
                continue
            own = term_index if term_index is not None else index.variables.get(variable)
            readable = [
                self.coefficient_table(table, variable, own, owner, bound, index, term_at)
                for table in tables_of(written)
            ]
            coefficient = (
                self.settled(written, place, (*term_at, "coefficient"), index)
                if all(readable)
                else None
            )
            if coefficient is None:
                complete = False
                continue
            terms.append(Term(variable, coefficient, term_index))
        return tuple(terms) if complete else None

    def coefficient_table(
        self,
        coefficient: TableRef,
        variable: str,
        over: tuple[str, ...] | None,
        owner: str,
        bound: tuple[str, ...] | None,
        index: _Index,
        term_at: Segments,
    ) -> bool:
        """Whether a term's ``$table`` coefficient can be read: E176 for no such table, E178
        for a table over a set that neither the ``for`` (``bound``) nor the term's sets
        (``over``: its ``index``, or its variable's ``over``) name."""
        position = int(term_at[-1]) + 1
        place = f"the 'coefficient' of term {position} in {owner}"
        where = place[0].upper() + place[1:]
        table = self.known_table(coefficient, where, (*term_at, "coefficient"), index)
        if table is None:
            return False
        if bound is None or over is None:
            return True
        unbound = [name for name in table.over if name not in (*bound, *over)]
        if not unbound:
            return True
        naming = (
            f"neither the 'for' of {owner} nor the 'over' of {quoted(variable)} names"
            if bound
            else f"the 'over' of {quoted(variable)} does not name"
        )
        # Only a constraint has a 'for'; the objective's hint offers none (Reviewer A, #83).
        sets_of = f"the 'over' of {quoted(variable)}" + (
            "" if owner == OBJECTIVE else f" or the 'for' of {owner}"
        )
        self.issue(
            "E178",
            (*term_at, "coefficient"),
            f"{where} is the table {quoted(coefficient.table)}, over the set "
            f"{quoted(unbound[0])}, which {naming}, so no member of it is chosen.",
            f"Use a table over sets that {sets_of} names.",
        )
        return False

    def term_index(
        self,
        raw: Sequence[str] | None,
        variable: str,
        owner: str,
        at: Segments,
        index: _Index,
    ) -> tuple[bool, tuple[str, ...] | None]:
        """A term's ``index`` (format 0.4; #258): whether it was read, and the set filling
        each place of the variable's ``over`` (``None`` when the term has none). E176 for a
        set not in ``sets``; E178 for a set named twice, a count other than the variable's
        sets, or a set whose members differ from its place's (neither it, nor an alias of
        it, nor the set it aliases)."""
        if raw is None:
            return True, None
        position = int(at[-1]) + 1
        where = f"The 'index' of term {position} in {owner}"
        names = self.index_sets(raw, index.sets, where, (*at, "index"))
        over = index.variables.get(variable)
        if names is None:
            return False, None
        if over is None:
            return True, names
        if len(names) != len(over):
            self.issue(
                "E178",
                (*at, "index"),
                f"{where} names {len(names)} sets, but {quoted(variable)} is over {len(over)}: "
                f"{', '.join(repr(name) for name in over)}.",
                f"Name one set for each set of the 'over' of {quoted(variable)}, in its order.",
            )
            return False, None
        for name, place in zip(names, over, strict=True):
            if index.base(name) != index.base(place):
                self.issue(
                    "E178",
                    (*at, "index"),
                    f"{where} puts the set {quoted(name)} in the place of {quoted(place)}, and "
                    f"their "
                    "members differ.",
                    f"Name {quoted(place)} there, or an alias of it.",
                )
                return False, None
        return True, names

    def bound(
        self, value: object, where: str, at: Segments, over: tuple[str, ...] | None, index: _Index
    ) -> int | float | TableRef | None:
        """A variable's ``lower`` or ``upper``: a plain number, or (format 0.4; #258) a table
        over sets the variable's ``over`` names, one bound per member: E176 for no such
        table, E178 for a table over another set."""
        bound = self.amount(value, where, at)
        if bound is None:
            return None
        for ref in tables_of(bound):
            table = self.known_table(ref, where[0].upper() + where[1:], at, index)
            if table is None or over is None:
                return None
            unbound = [name for name in table.over if name not in over]
            if not unbound:
                continue
            self.issue(
                "E178",
                at,
                f"{where[0].upper() + where[1:]} is the table {quoted(ref.table)}, over the set "
                f"{quoted(unbound[0])}, which the variable's 'over' does not name, so no member of "
                "it is chosen.",
                "Use a table over sets the variable's 'over' names.",
            )
            return None
        return self.settled(bound, where, at, index)

    def rhs(
        self,
        value: object,
        owner: str,
        at: Segments,
        bound: tuple[str, ...] | None,
        index: _Index,
    ) -> int | float | TableRef | None:
        """A constraint's ``rhs``: a plain number, or a table over sets its ``for`` names."""
        place = f"the 'rhs' of {owner}"
        rhs = self.amount(value, place, (*at, "rhs"))
        if rhs is None:
            return None
        where = f"The 'rhs' of {owner}"
        for ref in tables_of(rhs):
            table = self.known_table(ref, where, (*at, "rhs"), index)
            if table is None:
                return None
            unbound = [name for name in table.over if bound is not None and name not in bound]
            if not unbound:
                continue
            self.issue(
                "E178",
                (*at, "rhs"),
                f"{where} is the table {quoted(ref.table)}, over the set {quoted(unbound[0])}, "
                f"which its "
                "'for' does not name, so no member of it is chosen.",
                f"Add {quoted(unbound[0])} to the 'for' of {owner}, or use a table over its 'for'.",
            )
            return None
        return self.settled(rhs, place, (*at, "rhs"), index)

    def linear(
        self, raw: Mapping[str, Any], owner: str, at: tuple[Segment, ...]
    ) -> Mapping[str, int | float] | None:
        """Coefficients by variable id. Whether each id is a variable is the meaning pass's
        E175 (``ithax.model.validation.program_issues``)."""
        coefficients: dict[str, int | float] = {}
        complete = True
        for variable_id, value in raw.items():
            number = self.cell(
                value,
                f"the coefficient of {quoted(variable_id)} in {owner}",
                (*at, "linear", variable_id),
            )
            if number is None:
                complete = False
            else:
                coefficients[variable_id] = number
        return MappingProxyType(coefficients) if complete else None

    def exact(self, number: int | float | None, where: str, at: Segments) -> int | float | None:
        """``number``, or ``None`` with E197 when it is a whole number a float cannot hold
        exactly (#259): HiGHS solves in floats, so the model would not be the one written."""
        if number is None or floats_exactly(number):
            return number
        try:
            becomes = f"a float would hold it as {int(float(number))}"
        except OverflowError:
            becomes = "it is beyond the largest float, about 1.8e308"
        self.issue(
            "E197",
            at,
            f"In {where}, {_show(number)} is a whole number a float cannot hold exactly: "
            f"{becomes}, and the solver works in floats.",
            "Write a number of at most 2**53 (9,007,199,254,740,992) in size, or one a float "
            "holds exactly; rescale the model's units if it needs larger numbers.",
        )
        return None

    def recording(
        self,
        raw: Mapping[str, Any],
        at: Sequence[Segment],
        where: Callable[[str], str],
        length: Quantity | None,
    ) -> tuple[Quantity | None, Quantity | None, StepGrid | None]:
        """An experiment's ``record_interval`` (default: ``length`` / 200, or in a stepped
        domain a whole number of steps), and a stepped domain's ``time_step`` and grid."""
        record_interval: Quantity | None = None
        if "record_interval" in raw:
            record_interval = self.quantity(
                raw["record_interval"],
                Dimension.TIME,
                where("record_interval"),
                (*at, "record_interval"),
            )
        elif length is not None:
            record_interval = _default_interval(length)
        if not domains()[self.document["domain"]].stepped:
            return record_interval, None, None
        time_step, grid = self.stepped(raw, at, where, length)
        if grid is not None and "record_interval" not in raw:
            record_interval = Quantity(float(grid.record_interval), Dimension.TIME)
        return record_interval, time_step, grid

    # --- the stepped domains (spec 5; #437) ---

    def written_text(
        self, kind: SettingKind, value: object, where: str, at: Sequence[Segment], component: str
    ) -> str | None:
        if kind is SettingKind.EXPRESSION:
            return self.expression_text(value, where, at, component)
        return self.item_text(kind, value, where, at, component)

    def expression_text(
        self, value: object, where: str, at: Sequence[Segment], component: str
    ) -> str | None:
        """A system dynamics expression (spec 5; #438): text that parses (E404 otherwise,
        naming the place); kept as written, since it is parsed again where it is used."""
        if not isinstance(value, str):
            self.wrong_kind(value, "an expression written as text", where, at, component)
            return None
        parsed = parse_expression(value)
        if isinstance(parsed, SyntaxProblem):
            self.issue(
                "E404",
                at,
                f"In {where}, the expression {_show(value)} does not parse at character "
                f"{parsed.position + 1}: {parsed.message}.",
                "Write numbers, ids, $parameters and time with + - * / ^ and parentheses, "
                "and the functions min, max, exp, ln, abs and if_then_else.",
                component,
            )
            return None
        return value

    def item_text(
        self, kind: SettingKind, value: object, where: str, at: Sequence[Segment], component: str
    ) -> str | None:
        """An expression or a condition on an item (spec 2 "Item expressions"; #1168), kept as
        written once it parses (E404)."""
        is_condition = kind is SettingKind.CONDITION
        what = "a condition" if is_condition else "an expression"
        if not isinstance(value, str):
            self.wrong_kind(value, f"{what} written as text", where, at, component)
            return None
        parsed = parse_condition(value) if is_condition else parse_item(value)
        if not isinstance(parsed, SyntaxProblem):
            return value
        joined = ", as comparisons joined by 'and' and 'or'" if is_condition else ""
        self.issue(
            "E404",
            at,
            f"In {where}, the {what.split()[1]} {_show(value)} does not parse at character "
            f"{parsed.position + 1}: {parsed.message}.",
            "Write numbers, the item's attributes and $parameters with + - * / ^ and parentheses, "
            f"and the functions min, max, exp, ln, abs and if_then_else{joined}.",
            component,
        )
        return None

    def time_unit(self) -> str | None:
        """``system_dynamics``'s ``time_unit``: ``s``, ``min``, ``h`` or ``d`` (E123)."""
        if "time_unit" not in self.document:
            return None
        return self.word(self.document["time_unit"], TIME_UNITS, "'time_unit'", ("time_unit",))

    def stepped(
        self,
        raw: Mapping[str, Any],
        at: Sequence[Segment],
        where: Callable[[str], str],
        length_read: Quantity | None,
    ) -> tuple[Quantity | None, StepGrid | None]:
        """A stepped experiment's ``time_step``, and its times exactly as written when each
        can be read so (``exact_magnitude``); the default ``record_interval`` is the
        smallest whole number k of steps dividing ``length`` with k steps at least
        ``length`` / 200 (spec 5 "Experiments")."""
        step = self.quantity(
            raw["time_step"], Dimension.TIME, where("time_step"), (*at, "time_step")
        )
        exact = {
            key: exact_magnitude(raw[key]) if isinstance(raw.get(key), str) else None
            for key in ("length", "time_step", "record_interval", "warmup")
        }
        if self.inexact_times(raw, exact, at, where):
            return step, None
        length, time_step = exact["length"], exact["time_step"]
        # Only times that read as quantities: one that did not has its issue already, and
        # an exact value read from it could reach a float conversion (review of PR #456).
        if (
            step is None
            or length_read is None
            or length is None
            or time_step is None
            or time_step <= 0
        ):
            return step, None
        interval = exact["record_interval"]
        if "record_interval" not in raw:
            interval = _default_steps(length, time_step) * time_step
        warmup = exact["warmup"] if "warmup" in raw else Fraction(0)
        if interval is None or warmup is None:
            return step, None
        return step, StepGrid(length, time_step, interval, warmup)

    def inexact_times(
        self,
        raw: Mapping[str, Any],
        exact: Mapping[str, Fraction | None],
        at: Sequence[Segment],
        where: Callable[[str], str],
    ) -> bool:
        """E170 for each time that reads as a quantity but not exactly: a decimal exponent
        so far below a float's range (``"1e-400 s"``) that the float is 0 s while the
        written time is not. The step checks compare written times, so such a time is
        refused rather than skipped (review of PR #456). Whether there was any."""
        found = False
        for key, value in exact.items():
            text = raw.get(key)
            if value is not None or not isinstance(text, str) or not _reads_as_time(text):
                continue
            found = True
            self.issue(
                "E170",
                (*at, key),
                f"In {where(key)}, {quoted(text)} is written with an exponent too far beyond a "
                "float's range to be compared exactly with the time step.",
                "Write the time with an exponent between -300 and 300, in a larger or "
                "smaller unit if needed.",
            )
        return found

    # --- run ---

    def run(self) -> RunSettings:
        raw = self.document.get("run")
        if raw is None:
            return RunSettings(target=_DEFAULT_TARGET, fidelity=_DEFAULT_FIDELITY, engine=None)
        return RunSettings(target=raw["target"], fidelity=raw["fidelity"], engine=raw.get("engine"))


def _settings_text(block: BlockType) -> str:
    if not block.settings:
        return f"A {block.name} has no settings."
    return f"The settings of a {block.name} are: {', '.join(s.name for s in block.settings)}."


def _condition_text(spec: SettingSpec) -> str:
    if spec.required_unless is not None:
        return f", or '{spec.required_unless}' in its place"
    if spec.required or spec.required_when is None:
        return ""
    setting, word = spec.required_when
    return f", which is needed when '{setting}' is '{word}'"


def _reads_as_time(text: str) -> bool:
    """Whether ``text`` reads as a time quantity, with no issue reported."""
    try:
        read_quantity(text, Dimension.TIME)
    except QuantityError:
        return False
    return True


def _default_steps(length: Fraction, time_step: Fraction) -> int:
    """The default ``record_interval`` of a stepped experiment, in steps: the smallest
    divisor k of n = ``length`` / ``time_step`` with k * ``time_step`` at least ``length``
    / 200 (spec 5 "Experiments"). That is n / d for the largest divisor d of n up to 200,
    so at most 200 candidates are tried. 1 when n is not a whole number, which is E407."""
    steps = length / time_step
    if steps.denominator != 1 or steps <= 0:
        return 1
    n = steps.numerator
    largest = next(d for d in range(min(n, _RECORD_INTERVALS), 0, -1) if n % d == 0)
    return n // largest


def _default_interval(length: Quantity) -> Quantity:
    """``length`` / 200, at least the smallest positive float: the quotient underflows to
    0 s for a length below 200 times it, and the file set no interval to refuse (#394)."""
    interval = length.magnitude / _RECORD_INTERVALS
    if interval == 0 and length.magnitude > 0:
        interval = math.nextafter(0.0, 1.0)
    return Quantity(interval, Dimension.TIME)
