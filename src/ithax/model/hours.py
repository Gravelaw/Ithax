"""An ``opening_hours`` block as what it does to each block it names (spec 2 "Opening hours";
#823): a schedule of all the units of a server or pool, and hours in which a source creates.
Validation and the findings read it through these, so that both know one rule for a schedule.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from fractions import Fraction

from ithax.model.model import Component, Model, ParameterValue, ParamRef
from ithax.model.units import Quantity
from ithax.strict_json import is_number

OPENING_HOURS = "opening_hours"
#: The period of a schedule, of opening hours and of an arrival rate that write none.
_DAY = 86_400.0


def opened(component: Component) -> tuple[str, ...]:
    """The ids that an ``opening_hours`` block names, each once; none for any other block."""
    targets = component.settings.get("targets") if component.type == OPENING_HOURS else None
    names = targets if isinstance(targets, tuple) else ()
    return tuple(dict.fromkeys(name for name in names if isinstance(name, str)))


def as_schedule(hours: Component, target: str) -> Component:
    """What ``hours`` does to ``target``, in a schedule's settings. Its shifts have no
    ``capacity``: each is of all the units there are."""
    kept = {name: hours.settings[name] for name in ("period",) if name in hours.settings}
    return replace(hours, settings={"target": target, "shifts": hours.settings["hours"], **kept})


def schedules(components: Sequence[Component]) -> Iterator[Component]:
    """Every ``schedule``, and each ``opening_hours`` block once for each block it names, as the
    schedule it is there; in file order."""
    known = {component.id for component in components}
    for component in components:
        if component.type == "schedule":
            yield component
        for name in opened(component):
            if name in known:
                yield as_schedule(component, name)


def ran_value(
    setting: object, model: Model, values: Mapping[str, ParameterValue], otherwise: float
) -> float:
    """The number a setting had in a scenario that set ``values``, a time in seconds."""
    if isinstance(setting, ParamRef):
        name = setting.parameter
        setting = values.get(name, model.parameters[name].value)
    if isinstance(setting, Quantity):
        setting = setting.magnitude
    return float(setting) if is_number(setting) else otherwise


def load_periods(model: Model, values: Mapping[str, ParameterValue]) -> list[float]:
    """The seconds after which each ``schedule``, each ``opening_hours`` and each source's
    ``arrival_rate`` begins again; none for a load that is always the same."""
    periods = []
    for item in model.components:
        rates = item.settings.get("arrival_rate")
        if item.type in ("schedule", OPENING_HOURS) or isinstance(rates, Mapping):
            settings = rates if isinstance(rates, Mapping) else item.settings
            periods.append(ran_value(settings.get("period"), model, values, _DAY))
    return periods


#: Longer than any run: periods with no common multiple below it never begin again together, and
#: a multiple of long decimals may be more than a float holds.
_LONGEST = Fraction(10**300)


def load_period(model: Model, values: Mapping[str, ParameterValue]) -> float:
    """The seconds after which the whole load begins again, whole periods of each of
    ``load_periods``; 0 for a load that is always the same."""
    periods = [Fraction(repr(each)) for each in load_periods(model, values)]
    if not periods:
        return 0.0
    parts = math.lcm(*(each.denominator for each in periods))
    whole = Fraction(math.lcm(*(int(each * parts) for each in periods)), parts)
    return float(min(whole, _LONGEST))
