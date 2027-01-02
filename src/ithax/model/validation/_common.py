"""Shared by the meaning pass's rule groups: identifier patterns, reserved ids, the
cases a parameter's values give, the values of settings, and the wording helpers.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from ithax.model.catalogue import (
    DISTRIBUTIONS,
    FieldKind,
    SettingKind,
    SettingSpec,
)
from ithax.model.domain import component_types
from ithax.model.issues import Issue, quoted
from ithax.model.model import (
    Component,
    Distribution,
    Endpoint,
    Model,
    Parameter,
    ParameterValue,
    ParamRef,
    Scalar,
    Scenario,
    SettingValue,
)
from ithax.model.units import PHASE_1_UNITS, UNIT_SIZES, Dimension, Quantity, in_unit

Segment = str | int


# Spec 1 "Identifiers". Matched with ``fullmatch``: ``$`` would also match before a final
# newline.
IDENTIFIER_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")


# Spec 1 "Identifiers": reserved ids and why.
RESERVED_COMPONENT_IDS: dict[str, str] = {
    "model": "'model' is the prefix of metrics of the whole model, such as 'model.wip.mean'",
    "optimizer": "'optimizer' is the random-stream key of the simulation-based search",
}


RESERVED_SCENARIO_ID = "default"


_DEFAULT_REASON = "'default' is the id of the scenario an experiment has when it lists no scenarios"


# Spec 2 "Block reference", "Targets": a block takes at most one of each kind, of which a
# schedule and opening hours are one: (the kind, the setting that names it, the rule).
_ONE_PER_TARGET: dict[str, tuple[str, str, str]] = {
    "schedule": ("hours", "target", "a block may have only one schedule or opening hours"),
    "opening_hours": ("hours", "targets", "a block may have only one schedule or opening hours"),
    "failure": ("failure", "target", "a server may have only one failure"),
}


# What a setting or distribution field takes: a whole number, a plain number or a time.
Expects = Literal["integer", "number", "quantity"]


# The parameter types that fit each, and how a message names it (spec 1 "Parameters": an
# `integer` is a whole number, a `number` a plain number, a `quantity` a time).
_FITS: dict[Expects, tuple[str, ...]] = {
    "integer": ("integer",),
    "number": ("integer", "number"),
    "quantity": ("quantity",),
}


@dataclass(frozen=True)
class _Case:
    """Values of parameters that a check is made with: ``values`` replaces the ``value``
    of the parameters it names; ``text`` says so in a message ("" for none); ``length`` is
    how long the run was, in seconds, for a check of one that has ended."""

    values: Mapping[str, ParameterValue]
    text: str
    length: Fraction | None = None


def _magnitude(value: int | float | Quantity) -> int | float:
    return value.magnitude if isinstance(value, Quantity) else value


def _resolve(model: Model, scalar: Scalar, case: _Case) -> int | float:
    if isinstance(scalar, ParamRef):
        value = case.values.get(scalar.parameter, model.parameters[scalar.parameter].value)
        return _magnitude(value)
    return _magnitude(scalar)


@dataclass(frozen=True)
class _Slot:
    """One number or time a component's setting or distribution field holds."""

    at: tuple[Segment, ...]
    where: str  # as in "the 'capacity' setting of 'till'"
    component: str
    value: Scalar
    expects: Expects
    spec: SettingSpec | None  # the setting, for its minimum; None for a distribution field
    #: What a ``quantity`` place takes: a time, or a rate (an agent transition's ``rate``).
    dimension: Dimension = Dimension.TIME


@dataclass(frozen=True)
class _Use:
    """One distribution a component's setting holds."""

    at: tuple[Segment, ...]
    where: str
    component: str
    distribution: Distribution
    dimension: Dimension


def _setting_values(
    index: int, component: Component
) -> tuple[
    list[_Slot], list[_Use], list[tuple[SettingSpec, SettingValue, tuple[Segment, ...], str]]
]:
    """The slots and distributions of a component, and every setting value with its spec,
    path and description (for the checks on arrays and objects)."""
    slots: list[_Slot] = []
    uses: list[_Use] = []
    values: list[tuple[SettingSpec, SettingValue, tuple[Segment, ...], str]] = []

    def walk(
        spec: SettingSpec, value: SettingValue, at: tuple[Segment, ...], where: str, one: bool
    ) -> None:
        values.append((spec, value, at, where))
        if spec.many and not one:
            assert isinstance(value, tuple)
            for number, item in enumerate(value):
                walk(spec, item, (*at, number), f"item {number + 1} of {where}", True)
            return
        if spec.kind is SettingKind.NUMBER or spec.kind is SettingKind.QUANTITY:
            assert isinstance(value, int | float | Quantity | ParamRef)
            expects: Expects = (
                "quantity"
                if spec.kind is SettingKind.QUANTITY
                else "integer"
                if spec.integer
                else "number"
            )
            dimension = spec.dimension or Dimension.TIME
            slots.append(_Slot(at, where, component.id, value, expects, spec, dimension))
        elif spec.kind is SettingKind.DISTRIBUTION:
            assert isinstance(value, Distribution) and spec.dimension is not None
            uses.append(_Use(at, where, component.id, value, spec.dimension))
            slots.extend(_field_slots(at, where, component.id, value, spec.dimension))
        elif spec.kind is SettingKind.OBJECT:
            assert isinstance(value, Mapping)
            if spec.values is not None:
                for key, item in value.items():
                    walk(
                        spec.values,
                        item,
                        (*at, key),
                        f"the {spec.values.name} of {_quote(key)} in {where}",
                        False,
                    )
            else:
                for field in spec.fields:
                    if field.name in value:
                        walk(
                            field,
                            value[field.name],
                            (*at, field.name),
                            f"the '{field.name}' of {where}",
                            False,
                        )

    block = component_types()[component.type][1]
    for spec in block.settings:
        if spec.name in component.settings:
            walk(
                spec,
                component.settings[spec.name],
                ("components", index, "params", spec.name),
                f"the '{spec.name}' setting of {_quote(component.id)}",
                False,
            )
    return slots, uses, values


def _field_slots(
    at: tuple[Segment, ...],
    where: str,
    component: str,
    distribution: Distribution,
    dimension: Dimension,
) -> Iterator[_Slot]:
    spec = DISTRIBUTIONS[distribution.dist]
    kinds = {field.name: field.kind for form in spec.forms for field in form}
    for name, value in distribution.fields.items():
        plain = kinds[name] is FieldKind.NUMBER or dimension is Dimension.DIMENSIONLESS
        yield _Slot(
            (*at, name),
            f"the '{name}' field of {where}",
            component,
            value,
            "number" if plain else "quantity",
            None,
            dimension,
        )
    for number, value in enumerate(distribution.values or ()):
        yield _Slot(
            (*at, "values", number),
            f"value {number + 1} of the 'values' field of {where}",
            component,
            value,
            "number" if dimension is Dimension.DIMENSIONLESS else "quantity",
            None,
            dimension,
        )


def _fits(model: Model, value: Scalar, expects: Expects, dimension: Dimension | None) -> bool:
    """False for a reference to an unknown parameter or one of a type that does not fit,
    or a ``quantity`` parameter whose dimension is not ``dimension`` (#437). ``dimension``
    has no default: a rate setting checked as a time skipped its range checks (review of
    PR #500), so every caller names it, ``None`` where a quantity cannot be expected."""
    assert expects != "quantity" or dimension is not None
    if not isinstance(value, ParamRef):
        return True
    parameter = model.parameters.get(value.parameter)
    return (
        parameter is not None
        and parameter.type in _FITS[expects]
        and (expects != "quantity" or parameter_dimension(parameter) is dimension)
    )


def scenario_lists(
    model: Model,
) -> Iterator[tuple[tuple[Segment, ...], str, tuple[Scenario, ...]]]:
    """Each list of scenarios the file gives: where its ``scenarios`` stands, whose they are, and
    they: an experiment's, or a plan's (#835)."""
    for index, experiment in enumerate(model.experiments):
        if not experiment.default_scenario_added:
            owner = f"experiment {_quote(experiment.id)}"
            yield ("experiments", index), owner, experiment.scenarios
    if model.scenarios:
        yield (), "the plan", model.scenarios


def parameter_dimension(parameter: Parameter) -> Dimension:
    """What a ``quantity`` parameter's values are: a time, or its ``unit``'s dimension
    (format 0.17; #437)."""
    return Dimension.TIME if parameter.unit is None else PHASE_1_UNITS[parameter.unit]


def _exact(
    model: Model, value: Scalar, expects: Expects, case: _Case, dimension: Dimension | None
) -> Fraction | None:
    """``value`` in the case, as an exact fraction; ``None`` for a reference with E150 or
    E152. ``dimension`` is what a quantity is (``_fits``), ``None`` for a number."""
    if not _fits(model, value, expects, dimension):
        return None
    return Fraction(_resolve(model, value, case))


def _scalar(value: SettingValue) -> Scalar:
    assert isinstance(value, int | float | Quantity | ParamRef)
    return value


def _first_by_id(components: Sequence[Component]) -> dict[str, Component]:
    """Components by id; with a repeated id (E110), the first of them."""
    by_id: dict[str, Component] = {}
    for component in components:
        by_id.setdefault(component.id, component)
    return by_id


# A hint lists the model's component ids only when there are this many or fewer.
_LISTED_IDS = 12


def _known_ids_hint(ids: Sequence[str]) -> str:
    if not ids:
        return "Add the component, or remove the connection."
    if len(ids) > _LISTED_IDS:
        return "Correct the id to one of the model's components."
    return f"Correct the id; the model's components are {_words(ids, last='and')}."


def _listed(names: Sequence[str]) -> str:
    """``: 'a' or 'b'`` for a short list; ``, such as 'a', ... or 'l'`` for a long one."""
    if len(names) > _LISTED_IDS:
        return f", such as {_words(names[:_LISTED_IDS])}"
    return f": {_words(names)}"


def _text(end: Endpoint) -> str:
    return f"{end.component}.{end.port}"


_quote = quoted


def _sentence(text: str) -> str:
    """``text`` with its first letter in upper case, to open a sentence."""
    return text[:1].upper() + text[1:]


def _number_text(value: int | float) -> str:
    """A number as a message shows it: ``3``, ``0.95``; never a long one."""
    if isinstance(value, int):
        return "a very large whole number" if value.bit_length() > 64 else str(value)
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


# Phase 1 time units above the second, largest first (their sizes: ``UNIT_SIZES``).
_LARGER_TIME_UNITS = ("d", "h", "min")


def _time_text(seconds: int | float) -> str:
    """A time in seconds as a message shows it, in the largest unit that holds it
    exactly: ``8 h``, ``90 s``, ``-5 min``."""
    for unit in _LARGER_TIME_UNITS:
        count = in_unit(seconds, unit)
        if abs(seconds) >= UNIT_SIZES[unit] and count is not None and count.is_integer():
            return f"{_number_text(count)} {unit}"
    return f"{_number_text(seconds)} s"


def _rate_text(per_second: Fraction | float) -> str:
    """A rate in items per second as a message shows it: per hour to four figures, or
    per second when the hourly figure is beyond a float (review of PR #165)."""
    per_hour = in_unit(per_second, "1/h")
    if per_hour is None:
        return f"{_figures(Fraction(per_second))} per second"
    return f"{per_hour:.4g} per hour"


def _figures(value: Fraction, digits: int = 4) -> str:
    """An exact number as a message shows it, to ``digits`` significant figures."""
    try:
        return f"{float(value):.{digits}g}"
    except OverflowError:
        return "a very large number"


def _duration(seconds: Fraction | float, digits: int = 4) -> str:
    """A time in seconds, to ``digits`` significant figures, in the largest Phase 1 unit
    it reaches: ``2.5 min``, ``1.53 h``, ``45 s``; beyond the range of a float (the
    clipped mean of a normal whose fields are near it), ``a very long time``. A
    ``Fraction`` here is always a mean of finite floats, so its conversion cannot
    overflow."""
    value = float(seconds)
    if not math.isfinite(value):
        return "a very long time"
    for unit in _LARGER_TIME_UNITS:
        shown = in_unit(value, unit)
        if abs(value) >= UNIT_SIZES[unit] and shown is not None:
            return f"{shown:.{digits}g} {unit}"
    return f"{value:.{digits}g} s"


def _quantity_text(magnitude: int | float, dimension: Dimension) -> str:
    """A quantity in SI units as a message shows it, by its dimension: a rate per hour,
    a time in the largest unit that holds it (review of PR #461: a rate was shown as a
    time). Every message that shows a quantity's number goes through here."""
    return _rate_text(magnitude) if dimension is Dimension.RATE else _time_text(magnitude)


def _shown(value: int | float, expects: Expects, dimension: Dimension = Dimension.TIME) -> str:
    return _quantity_text(value, dimension) if expects == "quantity" else _number_text(value)


def _value_text(value: ParameterValue) -> str:
    if isinstance(value, Quantity):
        return _quantity_text(value.magnitude, value.dimension)
    return _number_text(value)


def _words(words: Sequence[str], *, quote: bool = True, last: str = "or") -> str:
    """``'a', 'b' or 'c'``. A caller gives an empty list a sentence of its own; one that does
    not reads "none" here, since no content may make a loader raise (#495, #500)."""
    shown = [_quote(word) if quote else word for word in words] or ["none"]
    if len(shown) == 1:
        return shown[0]
    return ", ".join(shown[:-1]) + f" {last} " + shown[-1]


def _issue(
    code: str,
    at: Sequence[Segment],
    message: str,
    hint: str,
    component: str | None = None,
) -> Issue:
    return Issue.at(code, at, message, hint, component)


@dataclass(frozen=True)
class DataReference:
    """A distribution with a ``data`` reference, wherever a component's settings hold it,
    nested ones included (a failure's ``preventive`` ``duration``; review of PR #388):
    its component's index and id, the setting path below ``params`` and the description
    a message uses."""

    index: int
    component: str
    setting: tuple[Segment, ...]
    where: str
    distribution: Distribution
    # The setting's dimension, from the catalogue: a time, or plain numbers (#358).
    dimension: Dimension


def data_references(model: Model) -> list[DataReference]:
    """Every ``data`` distribution of ``model``, in component order and each type's setting
    order, found by the same walk as validation's, so a run snapshots every reference the
    model's checks accepted."""
    found: list[DataReference] = []
    for index, component in enumerate(model.components):
        _, uses, _ = _setting_values(index, component)
        for use in uses:
            if use.distribution.data is not None:
                setting = use.at[3:]  # below ("components", index, "params")
                found.append(
                    DataReference(
                        index, component.id, setting, use.where, use.distribution, use.dimension
                    )
                )
    return found
