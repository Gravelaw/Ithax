"""The ``routing`` checks of the meaning pass (``docs/specs/domains/routing.md`` "What is
refused"; #627).

- E550: no depot, no stop or no vehicle.
- E551: more than ``MAX_STOPS`` stops.
- E552: a stop's window that ends before it starts, or a vehicle's shift with no time in it.
- E553: no vehicle costs anything, so no plan is better than another.
- E122: a place without coordinates, or a vehicle without a speed, where the model needs one; a
  way with a distance and no time, or the reverse, where both tables are given.
- E123: a number that is not 0 and too small or too large to compute with, and a way from a
  place to itself that is not 0.
- W550 (``demand_issues``): demands that no vehicle, or all of them together, can carry.

A way that is missing between two places is found where the ways are put together, by the
adapter (E554). A reference to a parameter that does not hold is another check's."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from fractions import Fraction

from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import Component, Model, ParamRef, SettingValue
from ithax.model.units import Quantity
from ithax.model.validation._common import Segment, _issue, _quote, _setting_values, _words

__all__ = [
    "LARGEST",
    "MAX_STOPS",
    "PLACES",
    "SMALLEST",
    "TABLES",
    "demand_issues",
    "number",
    "routing_issues",
    "row",
    "tables_given",
]

#: The most stops of the published problems the engine is judged by (CVRPLIB, set X).
MAX_STOPS = 1_000
#: The sizes a number other than 0 may have, so that no sum or product of them leaves the floats.
SMALLEST, LARGEST = 1e-9, 1e12
#: The component types that are places, and the settings that are rows of a table between them.
PLACES = ("depot", "stop")
TABLES = ("distance_to", "time_to")
#: How far past a capacity counts as the floats' own rounding.
TOLERANCE = 1e-9

Found = tuple[int, Component]


def number(model: Model, value: SettingValue | None) -> int | float | None:
    """``value`` in base units, a parameter's value for a reference to it; ``None`` when it is
    left out, refers to no parameter that fits, or is beyond the floats (E123)."""
    if isinstance(value, ParamRef):
        parameter = model.parameters.get(value.parameter)
        value = None if parameter is None else parameter.value
    if isinstance(value, Quantity):
        return value.magnitude
    return value if isinstance(value, int | float) and to_float(value) is not None else None


def row(component: Component, table: str) -> Mapping[str, SettingValue]:
    """The ways from ``component`` that its setting ``table`` gives, by place."""
    found = component.settings.get(table)
    return found if isinstance(found, Mapping) else {}


def tables_given(model: Model) -> dict[str, bool]:
    """Whether any place gives a way in each of ``TABLES``."""
    places = [item for item in model.components if item.type in PLACES]
    return {table: any(row(place, table) for place in places) for table in TABLES}


def _of(model: Model, *types: str) -> list[Found]:
    return [(at, item) for at, item in enumerate(model.components) if item.type in types]


def _at(index: int, *path: Segment) -> tuple[Segment, ...]:
    return ("components", index, "params", *path)


def routing_issues(model: Model) -> list[Issue]:
    """The errors of a ``routing`` model beyond the common ones."""
    issues = _parts_issues(model)
    for index, component in enumerate(model.components):
        issues += _size_issues(model, index, component)
    for index, place in _of(model, *PLACES):
        issues += _own_way_issues(model, index, place)
    issues += [issue for found in _of(model, "stop", "vehicle") for issue in _times(model, *found)]
    return [*issues, *_missing_issues(model), *_price_issues(model)]


def _parts_issues(model: Model) -> list[Issue]:
    missing = [name for name in ("depot", "stop", "vehicle") if not _of(model, name)]
    if missing:
        parts = _words([f"a {name}" for name in missing], quote=False, last="and")
        message = f"There is nothing to plan yet: 'components' needs {parts}."
        return [_issue("E550", ("components",), message, f"Add {parts}.")]
    stops = _of(model, "stop")
    if len(stops) <= MAX_STOPS:
        return []
    index, first = stops[MAX_STOPS]
    return [
        _issue(
            "E551",
            ("components", index),
            f"{_quote(first.id)} is one stop too many: the model has {len(stops):,}, and one plan "
            f"takes {MAX_STOPS:,}.",
            "Split the stops, by area or by day, into models of their own.",
            first.id,
        )
    ]


def _size_issues(model: Model, index: int, component: Component) -> list[Issue]:
    slots, _, _ = _setting_values(index, component)
    issues = []
    for slot in slots:
        value = number(model, slot.value)
        if not value or SMALLEST <= abs(value) <= LARGEST:
            continue
        size = "small" if abs(value) < SMALLEST else "large"
        unit = " in seconds" if slot.expects == "quantity" else ""
        issues.append(
            _issue(
                "E123",
                slot.at,
                f"{slot.where[0].upper()}{slot.where[1:]} is too {size} to plan with.",
                f"Use 0, or a number from {SMALLEST:g} to {LARGEST:g}{unit}.",
                component.id,
            )
        )
    return issues


def _own_way_issues(model: Model, index: int, place: Component) -> list[Issue]:
    return [
        _issue(
            "E123",
            _at(index, table, place.id),
            f"The '{table}' of {_quote(place.id)} gives a way to itself that is not 0.",
            f"Remove {_quote(place.id)} from its '{table}'.",
            place.id,
        )
        for table in TABLES
        if number(model, row(place, table).get(place.id))
    ]


def _times(model: Model, index: int, component: Component) -> list[Issue]:
    """E552 for the window of a stop or the shift of a vehicle."""
    settings = component.settings
    latest = number(model, settings.get("latest"))
    earliest = number(model, settings.get("earliest")) or 0
    if latest is None or latest < 0:  # below 0 is E123
        return []
    if component.type == "stop":
        what, wrong = "ends before it starts", latest < earliest
        rule = "at or after 'earliest'"
    else:
        what, wrong = "holds no time", latest <= earliest
        rule = "after 'earliest'"
    if not wrong:
        return []
    when = "window" if component.type == "stop" else "shift"
    return [
        _issue(
            "E552",
            _at(index, "latest"),
            f"The {when} of {_quote(component.id)} {what}, by its 'latest'.",
            f"Set 'latest' {rule}, which is 0 s when it is left out.",
            component.id,
        )
    ]


def _timed(model: Model) -> bool:
    """Whether any limit, wait or price needs the time a way takes."""

    def positive(component: Component, *names: str) -> bool:
        return any(number(model, component.settings.get(name)) for name in names)

    return any(
        "latest" in item.settings or positive(item, "earliest") for _, item in _of(model, "stop")
    ) or any(
        "latest" in item.settings or "max_time" in item.settings or positive(item, "time_cost")
        for _, item in _of(model, "vehicle")
    )


def _missing_issues(model: Model) -> list[Issue]:
    """E122 for what the ways between places need and a component leaves out."""
    given = tables_given(model)
    issues = []

    def missing(index: int, component: Component, path: Sequence[Segment], why: str) -> None:
        text = f"{_quote(component.id)} is missing '{path[0]}'{why}"
        hint = f"Add '{path[0]}' to {_quote(component.id)}."
        issues.append(_issue("E122", _at(index, *path), text, hint, component.id))

    if not given["distance_to"]:
        for index, place in _of(model, *PLACES):
            for axis in ("x", "y"):
                if axis not in place.settings:
                    why = ": without a 'distance_to', distances are straight lines."
                    missing(index, place, (axis,), why)
    if _timed(model) and not given["time_to"]:
        for index, vehicle in _of(model, "vehicle"):
            if "speed" not in vehicle.settings:
                why = ": the model has times or a price on time, and no 'time_to' says them."
                missing(index, vehicle, ("speed",), why)
    if all(given.values()):
        for index, place, table, to in _half_ways(model):
            other = TABLES[1 - TABLES.index(table)]
            why = f" for the way to {_quote(to)}, which its '{other}' gives."
            missing(index, place, (table, to), why)
    return issues


def _half_ways(model: Model) -> Iterator[tuple[int, Component, str, str]]:
    """Each way that one table gives and the other does not: the place, the table that lacks it
    and where it leads."""
    for index, place in _of(model, *PLACES):
        distances, times = (row(place, table) for table in TABLES)
        for table, has, lacks in (("time_to", distances, times), ("distance_to", times, distances)):
            for to in has:
                if to not in lacks and to != place.id:
                    yield index, place, table, to


def _price_issues(model: Model) -> list[Issue]:
    """E553 when every plan costs nothing."""
    vehicles = _of(model, "vehicle")
    prices = [
        number(model, vehicle.settings.get(name, 1 if name == "distance_cost" else 0))
        for _, vehicle in vehicles
        for name in ("fixed_cost", "distance_cost", "time_cost")
    ]
    if not vehicles or any(price != 0 for price in prices):
        return []
    index, vehicle = vehicles[0]
    return [
        _issue(
            "E553",
            _at(index, "distance_cost"),
            f"The 'distance_cost' of {_quote(vehicle.id)} is 0 and no vehicle costs anything, so "
            "every plan is as good as another.",
            "Give a vehicle a cost: 'distance_cost', 'time_cost' or 'fixed_cost'.",
            vehicle.id,
        )
    ]


def demand_issues(model: Model) -> list[Issue]:
    """W550 for a stop that no vehicle can carry the demand of, and for stops that ask for more
    than all the vehicles carry in one route each."""
    fleet: list[tuple[float, float]] = []
    for _, vehicle in _of(model, "vehicle"):
        capacity = number(model, vehicle.settings.get("capacity"))
        count = number(model, vehicle.settings.get("count", 1))
        if capacity is None or count is None or count < 1:
            return []
        fleet.append((capacity, count))
    if not fleet:
        return []
    largest = max(capacity for capacity, _ in fleet)
    stops = [
        (index, stop, number(model, stop.settings.get("demand")) or 0)
        for index, stop in _of(model, "stop")
    ]
    issues = [
        _issue(
            "W550",
            _at(index, "demand"),
            f"No vehicle can carry the 'demand' of {_quote(stop.id)}, so no plan exists.",
            "Split the stop in two, or add a larger vehicle.",
            stop.id,
        )
        for index, stop, demand in stops
        if demand > largest * (1 + TOLERANCE)
    ]
    room = sum(Fraction(capacity) * Fraction(count) for capacity, count in fleet)
    asked = sum(Fraction(demand) for *_, demand in stops)
    if not issues and asked > room * (1 + Fraction(TOLERANCE)):
        message = (
            "The stops of 'components' ask for more than all its vehicles carry: no plan exists."
        )
        hint = "Each vehicle makes one route: raise a 'count' or a 'capacity'."
        issues.append(_issue("W550", ("components",), message, hint))
    return issues
