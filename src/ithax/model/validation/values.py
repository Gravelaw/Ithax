"""Part B of the meaning pass, values: parameters (E151), references (E150, E152), the
smallest values settings take (E123), distribution fields (E160) and data (E162).
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ithax.model.catalogue import (
    DISTRIBUTIONS,
    PROCESS_TYPES,
    FieldKind,
    FieldSpec,
    SettingSpec,
)
from ithax.model.data import EMPTY_DATA_INDEX, DataColumn, DataIndex, fits_in_seconds
from ithax.model.exact import arrival_mass, reported, to_float
from ithax.model.hours import OPENING_HOURS
from ithax.model.issues import Issue
from ithax.model.model import (
    Component,
    Model,
    Parameter,
    ParameterValue,
    ParamRef,
    Scalar,
    SettingValue,
)
from ithax.model.references import model_references
from ithax.model.units import Dimension, Quantity
from ithax.model.validation._common import (
    _FITS,
    Expects,
    Segment,
    _Case,
    _fits,
    _issue,
    _listed,
    _magnitude,
    _quote,
    _resolve,
    _sentence,
    _setting_values,
    _shown,
    _Slot,
    _time_text,
    _Use,
    _value_text,
    _words,
    parameter_dimension,
)

_TAKES: dict[Expects, str] = {
    "integer": "a whole number",
    "number": "a plain number",
    "quantity": "a time",
}


# Joint cases are made for at most this many parameters at once (2**12 = 4,096 cases);
# above it, only all at their lowest and all at their highest bound.
_JOINT_LIMIT = 12


def _cases(model: Model, names: Sequence[str]) -> list[_Case]:
    """Every case in which the parameters ``names`` take a value the model gives them:
    each at its ``value``; then each scenario that sets any of them; then each at its
    ``min`` and at its ``max``; then, for two or more parameters, every combination of
    their bounds, since a search varies them together (spec 2 "Simulation-based
    optimization"). Without parameters, the one case of the written values.

    The checks that use these cases are linear inequalities in the values (a minimum,
    an order, an end within a period) or "not all zero" over values that are each at
    least zero; each fails somewhere in a box of values only if it fails at a corner, so
    the corners stand for the whole search range. A parameter named twice is one value.
    """
    if not names:
        return [_Case({}, "")]
    shown = _words(names, last="and")
    cases = [
        _Case(
            {},
            f" with the parameter {shown} at its 'value'"
            if len(names) == 1
            else f" with the parameters {shown} at their 'value'",
        )
    ]
    for experiment in model.experiments:
        if experiment.default_scenario_added:
            continue
        for scenario in experiment.scenarios:
            changed = {name: scenario.set[name] for name in names if name in scenario.set}
            if changed:
                cases.append(
                    _Case(
                        changed,
                        f" in scenario {_quote(scenario.id)} of experiment {_quote(experiment.id)}",
                    )
                )
    for name in names:
        parameter = model.parameters[name]
        for bound, value in (("min", parameter.min), ("max", parameter.max)):
            if value is not None:
                cases.append(
                    _Case({name: value}, f" with the parameter {_quote(name)} at its '{bound}'")
                )
    if len(names) > 1:
        cases += _corners(model, names)
    cases += _scenario_search_cases(model, names)
    return cases


def _scenario_search_cases(model: Model, names: Sequence[str]) -> list[_Case]:
    """For a search within each listed scenario (#254): the scenario's fixed values of
    ``names`` together with every corner of the bounds of the search variables among
    ``names``, since the search varies those from the scenario's setting (review of #380)."""
    cases: list[_Case] = []
    for experiment in model.experiments:
        search = experiment.search
        if search is None or experiment.default_scenario_added:
            continue
        varied = [name for name in names if name in search.variables]
        if not varied:
            continue
        for scenario in experiment.scenarios:
            fixed = {
                name: scenario.set[name]
                for name in names
                if name in scenario.set and name not in search.variables
            }
            if not fixed:
                continue
            where = f" in scenario {_quote(scenario.id)} of experiment {_quote(experiment.id)}"
            for corner in _corners(model, varied):
                cases.append(_Case({**fixed, **corner.values}, where + corner.text))
    return cases


def _corners(model: Model, names: Sequence[str]) -> list[_Case]:
    """The cases with every parameter of ``names`` at one of its bounds together; a
    parameter without a bound stays at its ``value``."""
    options: list[list[tuple[str, ParameterValue]]] = []
    for name in names:
        parameter = model.parameters[name]
        bounds = [
            (bound, value)
            for bound, value in (("min", parameter.min), ("max", parameter.max))
            if value is not None
        ]
        options.append(bounds or [("value", parameter.value)])
    if len(names) <= _JOINT_LIMIT:
        combinations = list(itertools.product(*options))
    else:
        combinations = [
            tuple(choice[0] for choice in options),
            tuple(choice[-1] for choice in options),
        ]
    return [
        _Case(
            {name: value for name, (_, value) in zip(names, chosen, strict=True)},
            " with "
            + _words(
                [
                    f"{_quote(name)} at its '{bound}'"
                    for name, (bound, _) in zip(names, chosen, strict=True)
                ],
                quote=False,
                last="and",
            ),
        )
        for chosen in combinations
    ]


def _first_failure(
    model: Model,
    scalars: Sequence[Scalar],
    holds: Callable[[list[int | float]], bool],
) -> tuple[list[int | float], str] | None:
    """The values of ``scalars`` and the case's text for the first case in which
    ``holds`` is false, or ``None`` when it holds in every case."""
    names = list(
        dict.fromkeys(scalar.parameter for scalar in scalars if isinstance(scalar, ParamRef))
    )
    for case in _cases(model, names):
        numbers = [_resolve(model, scalar, case) for scalar in scalars]
        if not holds(numbers):
            return numbers, case.text
    return None


def parameter_issues(model: Model) -> list[Issue]:
    """E151: a parameter's ``value``, or a scenario's value for it, below its ``min`` or
    above its ``max`` (spec 1 "Parameters"); a ``min`` above the ``max`` is E151 at the
    ``min``, and that parameter's values are then not compared with them."""
    issues: list[Issue] = []
    usable: set[str] = set()
    for name, parameter in model.parameters.items():
        low, high = parameter.min, parameter.max
        if low is not None and high is not None and _magnitude(low) > _magnitude(high):
            issues.append(
                _issue(
                    "E151",
                    ("parameters", name, "min"),
                    f"The 'min' of parameter {_quote(name)} is {_value_text(low)}, which is "
                    f"above its 'max', {_value_text(high)}.",
                    "Make 'min' no larger than 'max'.",
                )
            )
            continue
        usable.add(name)
        problem = _outside(parameter.value, low, high)
        if problem:
            issues.append(
                _issue(
                    "E151",
                    ("parameters", name, "value"),
                    f"The 'value' of parameter {_quote(name)} is "
                    f"{_value_text(parameter.value)}, {problem}.",
                    f"Set the 'value' of {_quote(name)} within its range, or change the range.",
                )
            )
    for index, experiment in enumerate(model.experiments):
        if experiment.default_scenario_added:
            continue
        for number, scenario in enumerate(experiment.scenarios):
            for name, value in scenario.set.items():
                parameter = model.parameters[name]
                problem = _outside(value, parameter.min, parameter.max) if name in usable else ""
                if problem:
                    issues.append(
                        _issue(
                            "E151",
                            ("experiments", index, "scenarios", number, "set", name),
                            f"Scenario {_quote(scenario.id)} of experiment "
                            f"{_quote(experiment.id)} sets {_quote(name)} to "
                            f"{_value_text(value)}, {problem}.",
                            f"Set {_quote(name)} within its range in this scenario, or change "
                            "the parameter's range.",
                        )
                    )
    return issues


def _outside(value: ParameterValue, low: ParameterValue | None, high: ParameterValue | None) -> str:
    """How ``value`` lies outside ``low`` to ``high``, or "" when it does not."""
    if low is not None and _magnitude(value) < _magnitude(low):
        return f"below its 'min', {_value_text(low)}"
    if high is not None and _magnitude(value) > _magnitude(high):
        return f"above its 'max', {_value_text(high)}"
    return ""


def reference_issues(model: Model) -> list[Issue]:
    """E150 for a ``{"$param": id}`` in a component that names no parameter; E152 for one
    whose parameter's ``type`` does not fit what the setting or field takes (spec 1
    "Parameters": an ``integer`` is a whole number, a ``number`` a plain number, a
    ``quantity`` a time). A whole number fits where a plain number is taken."""
    issues: list[Issue] = []
    # The parameters each place names, read by the one reference walker (#485).
    named = {
        ref.path: ref.target
        for ref in model_references(model)
        if ref.kind == "parameter" and ref.how == "param"
    }
    for index, component in enumerate(model.components):
        slots, _, _ = _setting_values(index, component)
        for slot in slots:
            name = named.get(slot.at)
            if name is None:
                continue
            parameter = model.parameters.get(name)
            if parameter is None:
                issues.append(
                    _issue(
                        "E150",
                        slot.at,
                        f"{_sentence(slot.where)} refers to the parameter {_quote(name)}, "
                        "which is not in 'parameters'.",
                        f"Add a parameter {_quote(name)} to 'parameters', or correct the name.",
                        slot.component,
                    )
                )
            elif (
                parameter.type == "quantity"
                and slot.expects == "quantity"
                and parameter_dimension(parameter) is not slot.dimension
            ):
                issues.append(_dimension_issue(slot, name, parameter))
            elif parameter.type not in _FITS[slot.expects]:
                types = _words(_FITS[slot.expects])
                issues.append(
                    _issue(
                        "E152",
                        slot.at,
                        f"{_sentence(slot.where)} refers to the parameter {_quote(name)}, "
                        f"whose 'type' is {_quote(parameter.type)}; this place takes "
                        f"{_TAKES[slot.expects]}, so the parameter's 'type' must be {types}.",
                        f"Change the 'type' of {_quote(name)} to {types}, or refer to another "
                        "parameter.",
                        slot.component,
                    )
                )
    return issues


def _dimension_issue(slot: _Slot, name: str, parameter: Parameter) -> Issue:
    """E152 for a ``quantity`` parameter whose unit's dimension does not fit the place
    (format 0.17; spec 5, #437): a rate where a time is taken, or the reverse."""
    has = _DIMENSION_WORDS[parameter_dimension(parameter)]
    takes = _DIMENSION_WORDS[slot.dimension]
    unit = f"its 'unit' is {_quote(parameter.unit)}" if parameter.unit else "it has no 'unit'"
    return _issue(
        "E152",
        slot.at,
        f"{_sentence(slot.where)} refers to the parameter {_quote(name)}, which is {has} "
        f"({unit}); this place takes {takes}.",
        f"Give {_quote(name)} a 'unit' of {takes}, or refer to another parameter.",
        slot.component,
    )


_DIMENSION_WORDS = {Dimension.TIME: "a time", Dimension.RATE: "a rate"}


def range_issues(model: Model) -> list[Issue]:
    """E123 for a setting value outside the range its place takes (spec 1 E123: a value
    that is not of the kind its place takes; the readings are in the catalogue):

    - a number or time below the setting's ``minimum`` (or not above it, for an exclusive
      minimum), such as a ``capacity`` of 0;
    - an array with fewer entries than ``min_items`` (a branch with no ``routes``);
    - an object keyed by another setting whose values are all zero (``weights``: a route
      is chosen with probability weight/sum, spec 2 "Branch rules");
    - a shift that does not end after it starts, or ends after the schedule's ``period``
      (spec 2 "Schedule": start and end lie within ``period``);

    and E198 for shifts of one schedule that overlap (``_overlap_issues``).

    A value from a parameter is checked for every value the model gives the parameter;
    a reference with E150 or E152 is skipped.
    """
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        slots, _, values = _setting_values(index, component)
        # This component's alone: the checks below look through them (#717).
        found = _slot_issues(model, slots)
        for spec, value, at, where in values:
            if spec.many and isinstance(value, tuple) and len(value) < spec.min_items:
                found.append(
                    _issue(
                        "E123",
                        at,
                        f"{_sentence(where)} is empty; it needs at least {spec.min_items} "
                        f"entr{'y' if spec.min_items == 1 else 'ies'}.",
                        f"Add an entry to '{spec.name}'.",
                        component.id,
                    )
                )
            # Only weights choose in proportion: an attribute's `matches` may all be 0 (#358).
            if spec.name == "weights" and isinstance(value, Mapping) and value:
                found += _all_zero(model, component.id, spec, value, at, where)
        if component.type == "schedule":
            found += _shift_issues(model, index, component, _flagged(found, index, "shifts"))
        if component.type == OPENING_HOURS:
            found += _hours_issues(model, index, component, _flagged(found, index, "hours"))
        if component.type == "source":
            flagged = _flagged(found, index, "arrival_rate", "pieces")
            found += _piece_issues(model, index, component, flagged)
        if component.type == "store":
            found += _store_issues(model, index, component, found)
        issues += found
    return issues


def _slot_issues(model: Model, slots: Sequence[_Slot]) -> list[Issue]:
    """E123 for each number or time beyond the largest float (``_beyond_floats``) or outside
    its setting's range."""
    issues: list[Issue] = []
    for slot in slots:
        spec = slot.spec
        if not _fits(model, slot.value, slot.expects, slot.dimension):
            continue
        beyond = _beyond_floats(model, slot)
        if beyond is not None:
            issues.append(beyond)
            continue
        bounded = spec is not None and (spec.minimum is not None or spec.maximum is not None)
        if spec is None or not bounded:
            continue
        rule = _range_rule(spec, slot.expects, slot.dimension)
        failure = _first_failure(model, [slot.value], _within(spec))
        if failure is not None:
            shown = _shown(failure[0][0], slot.expects, slot.dimension)
            issues.append(
                _issue(
                    "E123",
                    slot.at,
                    f"{_sentence(slot.where)} is {shown}{failure[1]}; it must be {rule}.",
                    f"Use a value {rule}.",
                    slot.component,
                )
            )
    return issues


def _beyond_floats(model: Model, slot: _Slot) -> Issue | None:
    """E123 for a plain number beyond the largest float, for any value of its parameters:
    the engine computes with floats, and converting such a whole number raises (reviews of
    PR #402: a branch's ``matches``, an attribute's distribution, a ``weights`` entry, a
    ``capacity``). A quantity is bounded when it is read (E141)."""
    failure = _first_failure(
        model,
        [slot.value],
        lambda numbers: to_float(numbers[0]) is not None,
    )
    if failure is None:
        return None
    return _issue(
        "E123",
        slot.at,
        f"{_sentence(slot.where)} is {_shown(failure[0][0], slot.expects, slot.dimension)}"
        f"{failure[1]}, beyond "
        "the largest number a float holds (about 1.8e308).",
        "Use a number below 1.8e308.",
        slot.component,
    )


def _store_issues(
    model: Model, index: int, component: Component, found: Sequence[Issue]
) -> list[Issue]:
    """A store's policy levels (#355): E500 and E501, then E502."""
    issues = []
    if "order_up_to" in component.settings:
        issues += _order_up_to_issues(model, index, component, found)
    return issues + _stock_range_issues(model, index, component, [*found, *issues])


def store_stock_bound(initial: int | float, top: int | float) -> int | float:
    """The largest stock on hand a store can reach (#355; review of PR #398): ``top`` is
    s + Q for an order of ``order_quantity`` (in multiples too, which lift the position to at
    most s + Q) or S for ``order_up_to``. The position rises only at an order, to at most
    ``top``, and the stock on hand is at most the position whenever it is above 0 (items wait
    only at zero stock), so no stock exceeds the larger of ``initial`` and ``top``."""
    return max(initial, top)


def _stock_range_issues(
    model: Model, index: int, component: Component, found: Sequence[Issue]
) -> list[Issue]:
    """E502 for a store whose largest reachable stock (``store_stock_bound``) is beyond the
    largest float, for any value of its parameters, at the setting that sets it. Settings
    with an issue of their own, missing ones and references that do not fit are skipped."""
    up_to = "order_up_to" in component.settings
    names = ("initial", "order_up_to") if up_to else ("initial", "reorder_point", "order_quantity")
    places = {("components", index, "params", name) for name in names}
    scalars = [component.settings.get(name) for name in names]
    if any(issue.place in places for issue in found) or not all(
        isinstance(scalar, Scalar) and _fits(model, scalar, "integer", None) for scalar in scalars
    ):
        return []
    checked = [scalar for scalar in scalars if isinstance(scalar, Scalar)]

    def fits(numbers: list[int | float]) -> bool:
        top = numbers[1] if up_to else numbers[1] + numbers[2]
        return reported(Fraction(store_stock_bound(numbers[0], top))) is not None

    failure = _first_failure(model, checked, fits)
    if failure is None:
        return []
    numbers, case = failure
    top = numbers[1] if up_to else numbers[1] + numbers[2]
    name = "initial" if numbers[0] >= top else names[1] if up_to else "order_quantity"
    return [_stock_issue(index, component.id, name, store_stock_bound(numbers[0], top), case)]


def _stock_issue(index: int, store: str, name: str, stock: int | float, case: str) -> Issue:
    return _issue(
        "E502",
        ("components", index, "params", name),
        f"Store {_quote(store)} can reach a stock of {_value_text(stock)}{case} through its "
        f"'{name}', beyond the largest number a float holds (about 1.8e308), so its stock "
        "cannot be recorded.",
        "Lower 'initial', the reorder point and the order quantity, or 'order_up_to', so that "
        "the stock stays below 1.8e308.",
        store,
    )


def _order_up_to_issues(
    model: Model, index: int, component: Component, found: Sequence[Issue]
) -> list[Issue]:
    """A store's ``order_up_to`` (#355; spec 2 "Store"): E500 for ``order_quantity`` or
    ``multiples`` beside it, which order fixed amounts where it orders the difference; E501
    for a ``reorder_point`` it does not exceed, for any value of their parameters, so an
    order always lifts the position above the point. Settings with an E123, and references with
    E150 or E152, are skipped."""
    at = ("components", index, "params")
    issues = [
        _issue(
            "E500",
            (*at, name),
            f"Store {_quote(component.id)} has both 'order_up_to' and '{name}'; an order lifts "
            "the position to 'order_up_to', so it has no fixed quantity.",
            f"Remove '{name}', or remove 'order_up_to' to order fixed quantities.",
            component.id,
        )
        for name in ("order_quantity", "multiples")
        if component.settings.get(name, False) not in (False, None)
    ]
    point, level = component.settings.get("reorder_point"), component.settings["order_up_to"]
    places = {(*at, name) for name in ("reorder_point", "order_up_to")}
    if point is None or any(issue.place in places for issue in found):
        return issues
    assert isinstance(point, Scalar) and isinstance(level, Scalar)
    if not (_fits(model, point, "integer", None) and _fits(model, level, "integer", None)):
        return issues  # a reference with E150 or E152 is left to that issue
    failure = _first_failure(model, [point, level], lambda pair: pair[0] < pair[1])
    if failure is not None:
        (low, high), case = failure
        issues.append(
            _issue(
                "E501",
                (*at, "order_up_to"),
                f"Store {_quote(component.id)} has 'order_up_to' {_value_text(high)} at or "
                f"below its 'reorder_point' {_value_text(low)}{case}; an order must lift the "
                "position above the reorder point.",
                "Raise 'order_up_to' above 'reorder_point', or lower 'reorder_point'.",
                component.id,
            )
        )
    return issues


def _within(spec: SettingSpec) -> Callable[[list[int | float]], bool]:
    """A test that one number lies within the setting's ``minimum`` and ``maximum``."""
    low = (
        (lambda _: True)
        if spec.minimum is None
        else _at_least(spec.minimum, spec.exclusive_minimum)
    )
    high = spec.maximum

    def below(number: int | float) -> bool:
        if high is None:
            return True
        return number < high if spec.exclusive_maximum else number <= high

    return lambda numbers: low(numbers) and below(numbers[0])


def _range_rule(spec: SettingSpec, expects: Expects, dimension: Dimension) -> str:
    """The range a setting takes, as a message says it: ``at least 0 and below 1``."""
    parts: list[str] = []
    if spec.minimum is not None:
        bound = _shown(spec.minimum, expects, dimension)
        parts.append(f"above {bound}" if spec.exclusive_minimum else f"at least {bound}")
    if spec.maximum is not None:
        bound = _shown(spec.maximum, expects, dimension)
        parts.append(f"below {bound}" if spec.exclusive_maximum else f"at most {bound}")
    return " and ".join(parts)


def _at_least(minimum: int | float, exclusive: bool) -> Callable[[list[int | float]], bool]:
    """A test that one number is at least ``minimum``, or above it when ``exclusive``."""
    if exclusive:
        return lambda numbers: numbers[0] > minimum
    return lambda numbers: numbers[0] >= minimum


def _all_zero(
    model: Model,
    component: str,
    spec: SettingSpec,
    value: Mapping[str, SettingValue],
    at: tuple[Segment, ...],
    where: str,
) -> list[Issue]:
    weights = list(value.values())
    if not all(
        isinstance(item, int | float | ParamRef) and _fits(model, item, "number", None)
        for item in weights
    ):
        return []
    scalars = [item for item in weights if isinstance(item, int | float | ParamRef)]
    # A negative weight has its own issue; this one is about weights that add up to zero.
    failure = _first_failure(
        # `any`, not `sum`: a weight may be an integer too large to convert to a float.
        model,
        scalars,
        lambda numbers: any(n < 0 for n in numbers) or any(n > 0 for n in numbers),
    )
    if failure is None:
        return []
    return [
        _issue(
            "E123",
            at,
            f"Every value in {where} is 0{failure[1]}; at least one must be above 0, since "
            f"each of the '{spec.keyed_by}' is chosen in proportion to its "
            f"{spec.values.name if spec.values else 'value'}.",
            "Give at least one route a weight above 0.",
            component,
        )
    ]


@dataclass(frozen=True)
class _Intervals:
    """The words for the intervals of one setting: a schedule's shifts or an
    ``arrival_rate``'s pieces (spec 2 "Schedule" and "Block reference")."""

    at: tuple[Segment, ...]  # the path of the list
    container: str  # "the 'shifts' setting of 'rota'"
    noun: str  # "shift"
    period: str  # "the schedule's 'period'"
    overlap: str  # "shifts of one schedule must not overlap."
    overlap_hint: str


def _flagged(issues: Sequence[Issue], index: int, *setting: str) -> set[int]:
    """The entries of a list setting of component ``index`` that already have an issue
    (an E123 on one of their fields): they are not compared again (review of PR #361)."""
    above = ("components", index, "params", *setting)
    return {
        int(issue.place[len(above)])
        for issue in issues
        if len(issue.place) > len(above) and issue.place[: len(above)] == above
    }


def _shift_issues(model: Model, index: int, component: Component, flagged: set[int]) -> list[Issue]:
    period_spec = PROCESS_TYPES["schedule"].setting("period")
    assert period_spec is not None
    words = _Intervals(
        ("components", index, "params", "shifts"),
        f"the 'shifts' setting of {_quote(component.id)}",
        "shift",
        "the schedule's 'period'",
        "shifts of one schedule must not overlap.",
        "Move or shorten one of them; to have more units at once, raise one shift's 'capacity'.",
    )
    shifts = component.settings["shifts"]
    assert isinstance(shifts, tuple)
    period = component.settings.get("period", period_spec.default)
    return _interval_issues(model, component.id, words, shifts, period, period_spec, flagged)


def _hours_issues(model: Model, index: int, component: Component, flagged: set[int]) -> list[Issue]:
    """The checks of shifts, for the ``hours`` of an ``opening_hours`` (#823)."""
    period_spec = PROCESS_TYPES[OPENING_HOURS].setting("period")
    assert period_spec is not None
    words = _Intervals(
        ("components", index, "params", "hours"),
        f"the 'hours' setting of {_quote(component.id)}",
        "opening",
        "the 'period' of the opening hours",
        "openings must not overlap.",
        "Move or shorten one of them, or make them one.",
    )
    hours = component.settings["hours"]
    assert isinstance(hours, tuple)
    period = component.settings.get("period", period_spec.default)
    return _interval_issues(model, component.id, words, hours, period, period_spec, flagged)


def _piece_issues(model: Model, index: int, component: Component, flagged: set[int]) -> list[Issue]:
    """The checks of shifts, for the pieces of a source's ``arrival_rate`` (#352)."""
    table = component.settings.get("arrival_rate")
    if not isinstance(table, Mapping):
        return []
    rate_spec = PROCESS_TYPES["source"].setting("arrival_rate")
    assert rate_spec is not None
    period_spec = next(field for field in rate_spec.fields if field.name == "period")
    words = _Intervals(
        ("components", index, "params", "arrival_rate", "pieces"),
        f"the 'pieces' of the 'arrival_rate' setting of {_quote(component.id)}",
        "piece",
        "the 'period' of its 'arrival_rate'",
        "pieces must not overlap.",
        "Move or shorten one of them; to have more arrivals at once, raise one piece's 'rate'.",
    )
    pieces = table["pieces"]
    assert isinstance(pieces, tuple)
    period = table.get("period", period_spec.default)
    issues = _interval_issues(model, component.id, words, pieces, period, period_spec, flagged)
    if not issues and not flagged:
        issues = _too_many_arrivals(model, words.at[:-1], component.id, pieces)
    return issues


def _too_many_arrivals(
    model: Model, at: tuple[Segment, ...], component: str, pieces: tuple[SettingValue, ...]
) -> list[Issue]:
    """E123 when the expected arrivals per period, the sum of rate times length, is not a
    finite float in some case (review of PR #373): the source could not invert it."""
    scalars: list[Scalar] = []
    for piece in pieces:
        assert isinstance(piece, Mapping)
        for key in ("start", "end", "rate"):
            value = piece[key]
            assert isinstance(value, Quantity | ParamRef)
            dimension = Dimension.RATE if key == "rate" else Dimension.TIME
            if not _fits(model, value, "quantity", dimension):
                return []
            scalars.append(value)

    def finite(numbers: list[int | float]) -> bool:
        # Exactly, as the source computes it (``model.exact``; review of PR #373).
        triples = zip(numbers[0::3], numbers[1::3], numbers[2::3], strict=True)
        return reported(arrival_mass(triples)) is not None

    failure = _first_failure(model, scalars, finite)
    if failure is None:
        return []
    return [
        _issue(
            "E123",
            at,
            f"The 'arrival_rate' setting of {_quote(component)} expects more arrivals per "
            f"period than a number can hold{failure[1]}.",
            "Lower the rates, or shorten the period.",
            component,
        )
    ]


def _interval_issues(
    model: Model,
    component: str,
    words: _Intervals,
    intervals: tuple[SettingValue, ...],
    period: SettingValue | str | None,
    period_spec: SettingSpec,
    flagged: set[int],
) -> list[Issue]:
    """E123 for an interval that does not end after it starts or ends after the period,
    then E198 for intervals that overlap (``_overlap_issues``)."""
    assert isinstance(period, Quantity | ParamRef) and period_spec.minimum is not None
    issues: list[Issue] = []
    period_bad = _fits(model, period, "quantity", Dimension.TIME) and (
        _first_failure(
            model, [period], _at_least(period_spec.minimum, period_spec.exclusive_minimum)
        )
        is not None
    )
    sound: list[tuple[int, Scalar, Scalar]] = []
    for number, interval in enumerate(intervals):
        assert isinstance(interval, Mapping)
        start, end = interval["start"], interval["end"]
        assert isinstance(start, Quantity | ParamRef) and isinstance(end, Quantity | ParamRef)
        if number in flagged or not all(
            _fits(model, item, "quantity", Dimension.TIME) for item in (start, end, period)
        ):
            continue
        found = _bounds_issue(model, component, words, number, (start, end), period, period_bad)
        if found is None:
            sound.append((number, start, end))
        else:
            issues.append(found)
    return issues + _overlap_issues(model, component, words, sound)


def _bounds_issue(
    model: Model,
    component: str,
    words: _Intervals,
    number: int,
    interval: tuple[Quantity | ParamRef, Quantity | ParamRef],
    period: Quantity | ParamRef,
    period_bad: bool,
) -> Issue | None:
    """E123 for an interval that does not end after it starts, or (unless the period has
    its own issue) ends after the period; ``None`` when it is sound."""
    start, end = interval
    at = (*words.at, number, "end")
    where = f"item {number + 1} of {words.container}"
    failure = _first_failure(model, [start, end], lambda times: times[0] < times[1])
    if failure is not None:
        (begin, finish), case = failure
        return _issue(
            "E123",
            at,
            f"In {where}, the 'end' ({_time_text(finish)}) is not after the 'start' "
            f"({_time_text(begin)}){case}.",
            f"Make each {words.noun} end after it starts; split a {words.noun} that runs past "
            "the end of the period into two.",
            component,
        )
    if period_bad:
        return None  # a `period` not above 0 s has its own issue
    failure = _first_failure(model, [end, period], lambda times: times[0] <= times[1])
    if failure is None:
        return None
    (finish, length), case = failure
    return _issue(
        "E123",
        at,
        f"In {where}, the 'end' ({_time_text(finish)}) is after the end of {words.period} "
        f"({_time_text(length)}){case}; a {words.noun} lies within the period.",
        f"End the {words.noun} within the period, or lengthen 'period'.",
        component,
    )


def _written_apart(intervals: Sequence[tuple[int, Scalar, Scalar]]) -> set[int]:
    """The numbers of the intervals written without a parameter, if none of these overlaps
    another; else none. Sorted, so that a long list needs no look at each pair."""
    written = sorted(
        (_magnitude(start), _magnitude(end), number)
        for number, start, end in intervals
        if not isinstance(start, ParamRef) and not isinstance(end, ParamRef)
    )
    if any(end > start for (_, end, _), (start, _, _) in itertools.pairwise(written)):
        return set()
    return {number for _, _, number in written}


def _overlap_issues(
    model: Model, component: str, words: _Intervals, intervals: list[tuple[int, Scalar, Scalar]]
) -> list[Issue]:
    """E198 for an interval that overlaps an earlier one of the same setting: shifts of one
    schedule (spec 2 "Schedule"; M4-29, #256) or pieces of one ``arrival_rate`` (#352),
    checked for every value the model gives a parameter. Each interval is reported once,
    against the first earlier one it overlaps; intervals that touch (one ends where the
    other starts) do not overlap. Only intervals without an E123 of their own are
    compared."""
    issues: list[Issue] = []
    earlier: list[tuple[int, Scalar, Scalar]] = []
    loose: list[tuple[int, Scalar, Scalar]] = []  # those not known to be apart
    apart = _written_apart(intervals)
    for number, start, end in intervals:
        others = loose if number in apart else [*earlier]
        earlier.append((number, start, end))
        if number not in apart:
            loose.append((number, start, end))
        for other, first, last in others:
            failure = _first_failure(
                model, [first, last, start, end], lambda t: not (t[0] < t[3] and t[2] < t[1])
            )
            if failure is None:
                continue
            (a, b, c, d), case = failure
            issues.append(
                _issue(
                    "E198",
                    (*words.at, number, "start"),
                    f"In {words.container}, item {number + 1} ('start' {_time_text(c)}, "
                    f"'end' {_time_text(d)}) overlaps item {other + 1} ('start' "
                    f"{_time_text(a)}, 'end' {_time_text(b)}){case}; {words.overlap}",
                    words.overlap_hint,
                    component,
                )
            )
            break
    return issues


def distribution_issues(model: Model) -> list[Issue]:
    """E160 for distribution fields that are inconsistent (spec 1 "Distributions" and
    its E160 row): a field that must be above zero and is not (``sd``, ``shape``,
    ``scale``, the ``mean`` of an exponential or lognormal), fields out of order (a
    ``min`` above the ``max``, a triangular ``mode`` outside ``min`` to ``max``), and an
    empty ``values``. A distribution with a reference that has E150 or E152 is skipped."""
    issues: list[Issue] = []
    for index, component in enumerate(model.components):
        slots, uses, _ = _setting_values(index, component)
        for use in uses:
            mine = [slot for slot in slots if slot.at[: len(use.at)] == use.at]
            if not all(_fits(model, slot.value, slot.expects, slot.dimension) for slot in mine):
                continue
            issues += _distribution_issues(model, use)
    return issues


def _bound_issue(
    model: Model, use: _Use, field: FieldSpec, value: Scalar, plain: set[str], named: str
) -> list[Issue]:
    """E160 for a field that must be above zero (``positive``) or not below it
    (``nonnegative``, #69) and is not, in the first case that fails."""
    if field.positive:
        failure = _first_failure(model, [value], lambda numbers: numbers[0] > 0)
        problem, hint = "it must be greater than zero.", f"Use a '{field.name}' above zero."
    else:
        failure = _first_failure(model, [value], lambda numbers: numbers[0] >= 0)
        problem = "a time cannot be below zero, and every sample below zero would be set to 0 s."
        hint = f"Use a '{field.name}' of 0 s or more."
    if failure is None:
        return []
    shown = _shown(failure[0][0], "number" if field.name in plain else "quantity")
    return [
        _issue(
            "E160",
            (*use.at, field.name),
            f"The '{field.name}' of {named} is {shown}{failure[1]}; {problem}",
            hint,
            use.component,
        )
    ]


def _distribution_issues(model: Model, use: _Use) -> list[Issue]:
    distribution = use.distribution
    spec = DISTRIBUTIONS[distribution.dist]
    fields = distribution.fields
    plain = {
        field.name
        for form in spec.forms
        for field in form
        if field.kind is FieldKind.NUMBER or use.dimension is Dimension.DIMENSIONLESS
    }
    named = f"the '{spec.name}' distribution in {use.where}"
    issues: list[Issue] = []
    for form in spec.forms:
        for field in form:
            if field.name in fields and (field.positive or field.nonnegative):
                issues.extend(_bound_issue(model, use, field, fields[field.name], plain, named))
    ordered = [name for name in spec.ordered if name in fields]
    failure = _first_failure(
        model,
        [fields[name] for name in ordered],
        lambda numbers: all(a <= b for a, b in itertools.pairwise(numbers)),
    )
    if failure is not None:
        numbers, case = failure
        text = {
            name: _shown(number, "number" if name in plain else "quantity")
            for name, number in zip(ordered, numbers, strict=True)
        }
        # The first pair out of order: (min, max), (min, mode) or (mode, max).
        low, high = next(
            pair
            for pair, (first, second) in zip(
                itertools.pairwise(ordered), itertools.pairwise(numbers), strict=True
            )
            if first > second
        )
        if high == "mode":
            key, problem = "mode", f"the 'mode' ({text['mode']}) is below the 'min' ({text['min']})"
        elif low == "mode":
            key, problem = "mode", f"the 'mode' ({text['mode']}) is above the 'max' ({text['max']})"
        else:
            key, problem = low, f"the '{low}' ({text[low]}) is above the '{high}' ({text[high]})"
        issues.append(
            _issue(
                "E160",
                (*use.at, key),
                f"In {named}, {problem}{case}.",
                "Order the fields so that " + " ≤ ".join(f"'{name}'" for name in ordered) + ".",
                use.component,
            )
        )
    if distribution.values is not None and not distribution.values:
        issues.append(
            _issue(
                "E160",
                (*use.at, "values"),
                f"The 'values' of {named} is empty; an empirical distribution samples from at "
                "least one value.",
                "List at least one value, or use 'data' to name a column of an imported file.",
                use.component,
            )
        )
    return issues


def data_issues(model: Model, data: DataIndex = EMPTY_DATA_INDEX) -> list[Issue]:
    """E162 for an ``empirical`` distribution's ``data`` reference (spec 1
    "Distributions") that names a file not in the project's ``data/`` folder (not in
    ``data``, the column index), a file that is now missing from the folder or whose
    SHA-256 differs from the one recorded at import, or a column the file does not have.
    ``data`` defaults to an empty index: nothing imported."""
    issues: list[Issue] = []
    current: dict[str, str | None] = {}
    for index, component in enumerate(model.components):
        _, uses, _ = _setting_values(index, component)
        for use in uses:
            reference = use.distribution.data
            if reference is None:
                continue
            at = (*use.at, "data")
            entry = data.file(reference.file)
            if entry is None:
                files = sorted(data.files)
                issues.append(
                    _issue(
                        "E162",
                        (*at, "file"),
                        f"In {use.where}, the 'file' of the data reference is "
                        f"{_quote(reference.file)}, which is not in the project's data/ "
                        "folder.",
                        f"Name one of the imported files{_listed(files)}."
                        if files
                        else "Import the file into the project first, or list the values "
                        "with 'values'.",
                        use.component,
                    )
                )
                continue
            if reference.file not in current:
                current[reference.file] = data.current_sha256(reference.file)
            digest = current[reference.file]
            if digest != entry.sha256:
                problem = (
                    "is listed in the project's data index but is missing from its data/ folder"
                    if digest is None
                    else "has changed since it was imported (its SHA-256 differs from the "
                    "one recorded then)"
                )
                issues.append(
                    _issue(
                        "E162",
                        (*at, "file"),
                        f"In {use.where}, the 'file' of the data reference is "
                        f"{_quote(reference.file)}, which {problem}.",
                        "Import the file again, so that its columns are read afresh.",
                        use.component,
                    )
                )
            column = entry.column(reference.column)
            if column is not None:
                issues.extend(_column_issues(use, at, reference.column, column))
            else:
                columns = [column.name for column in entry.columns]
                issues.append(
                    _issue(
                        "E162",
                        (*at, "column"),
                        f"In {use.where}, the 'column' of the data reference is "
                        f"{_quote(reference.column)}, which is not a column of "
                        f"{_quote(reference.file)}.",
                        f"Name one of its columns{_listed(columns)}."
                        if columns
                        else f"{_quote(reference.file)} has no columns; import a file with "
                        "the values.",
                        use.component,
                    )
                )
    return issues


def _column_issues(
    use: _Use, at: tuple[Segment, ...], name: str, column: DataColumn
) -> list[Issue]:
    """E162 for a column that does not hold numbers, that declares no unit for the time the
    setting takes or a unit where it takes plain numbers (#358), or whose largest value is
    not a finite number of seconds in its unit
    (spec 1 "Distributions"; AKS-113, Codex on PR #37)."""
    problem, hint = None, ""
    if column.type != "number":
        problem = "holds text" if column.type == "text" else "holds no values"
        problem += ", but an empirical distribution samples numbers"
        hint = "Name a column of numbers, or import the file again with its numbers."
    elif use.dimension is Dimension.DIMENSIONLESS:
        # An attribute's distribution takes plain numbers (#358; review of PR #402).
        if column.unit is not None:
            problem = f"declares the unit {column.unit!r}, but the setting takes plain numbers"
            hint = "Name a column of plain numbers, or import the file again without a unit."
    elif column.unit is None:
        # The setting takes a time (its dimension in the catalogue).
        problem = "holds plain numbers, but the setting takes a time"
        hint = (
            "Import the file again, declaring the column's time unit (s, min, h or d), or "
            "name a column that has one."
        )
    elif column.largest is not None and not fits_in_seconds(column.largest, column.unit):
        # The check an inline quantity goes through, on the column's largest value
        # (spec 1 "Quantities"; Codex on PR #37).
        problem = (
            f"holds a value too large to be a time in seconds (the largest is "
            f"{column.largest!r} {column.unit})"
        )
        hint = "Declare a smaller unit when importing the file, or remove the value."
    if problem is None:
        return []
    return [
        _issue(
            "E162",
            (*at, "column"),
            f"In {use.where}, the 'column' of the data reference is {_quote(name)}, which "
            f"{problem}.",
            hint,
            use.component,
        )
    ]
