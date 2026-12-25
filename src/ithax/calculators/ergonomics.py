"""The revised NIOSH lifting equation (spec 5 "People in models" (d); #238, #779).

RWL = LC x HM x VM x DM x AM x FM x CM, from the *Applications Manual for the Revised NIOSH
Lifting Equation*, DHHS (NIOSH) 94-110, revised 2021 (public domain), section 1.3. Computed by
the formulas, as the manual says; its worksheets use tables rounded to two decimals, so its
printed answers differ by up to 2%. The two unit systems have the manual's own constants, which
are not exact conversions of each other.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ithax.calculators.calculator import Answer, Calculator, Citation, Column, Table
from ithax.calculators.fields import Choice, Field, Group, Number, Problems

__all__ = ["NIOSH_LIFTING"]


@dataclass(frozen=True)
class _Units:
    """One column of the manual's table of constants (section 1.3), and its limits."""

    mass: str
    load: float
    close: float  # H at or below which HM is 1
    far: float  # H above which HM is 0
    knuckle: float  # V at which VM is 1, and which parts the columns of Tables 5 and 7
    slope: float  # VM lost for each unit of |V - knuckle|
    reach: float  # V, and D, above which the multiplier is 0
    travel: float  # DM's numerator


_UNITS = {
    "metric": _Units("kg", 23.0, 25.0, 63.0, 75.0, 0.003, 175.0, 4.5),
    "us": _Units("lb", 51.0, 10.0, 25.0, 30.0, 0.0075, 70.0, 1.8),
}

#: Table 5: the frequency multiplier by lifts a minute, for each duration, below the knuckle
#: height and at or above it.
_LIFTS = (0.2, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0)
_SHORT = (1.0, 0.97, 0.94, 0.91, 0.88, 0.84, 0.80, 0.75, 0.70, 0.60, 0.52, 0.45, 0.41, 0.37)
_MODERATE = (0.95, 0.92, 0.88, 0.84, 0.79, 0.72, 0.60, 0.50, 0.42, 0.35, 0.30, 0.26)
_LONG = (0.85, 0.81, 0.75, 0.65, 0.55, 0.45, 0.35, 0.27, 0.22, 0.18)
_FREQUENCY: Mapping[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "short": (_SHORT, (*_SHORT, 0.34, 0.31, 0.28)),
    "moderate": (_MODERATE, (*_MODERATE, 0.23, 0.21)),
    "long": (_LONG, (*_LONG, 0.15, 0.13)),
}
#: Table 7: the coupling multiplier below the knuckle height and at or above it.
_COUPLING = {"good": (1.0, 1.0), "fair": (0.95, 1.0), "poor": (0.9, 0.9)}

_MULTIPLIERS = (
    Column("horizontal", "Horizontal multiplier"),
    Column("vertical", "Vertical multiplier"),
    Column("distance", "Distance multiplier"),
    Column("asymmetric", "Asymmetric multiplier"),
    Column("frequency", "Frequency multiplier"),
    Column("coupling", "Coupling multiplier"),
)


def _frequency(lifts: float, duration: str, high: bool) -> float:
    """Table 5 with the manual's linear interpolation; 0 above the last frequency the table
    allows, never a value on the way down to its 0 (section 1.3.5.3)."""
    column = _FREQUENCY[duration][high]
    at = bisect_left(_LIFTS, lifts)
    if at == 0:
        return column[0]
    if at >= len(column):
        return 0.0
    share = (lifts - _LIFTS[at - 1]) / (_LIFTS[at] - _LIFTS[at - 1])
    return column[at - 1] + share * (column[at] - column[at - 1])


def _place(values: Mapping[str, Any], name: str, place: Mapping[str, Any]) -> tuple[Any, ...]:
    units = _UNITS[values["units"]]
    height, far, turn = place["vertical"], place["horizontal"], place["asymmetry"]
    distance = abs(values["destination"]["vertical"] - values["origin"]["vertical"])
    starts_high = values["origin"]["vertical"] >= units.knuckle
    # Each end answers for its own height. A destination without a limit of its own has no other
    # place to say that it is out of reach, so the origin's says it.
    alone = values["destination"]["horizontal"] is None
    highest = max(height, values["destination"]["vertical"]) if alone else height
    multipliers = (
        0.0 if far > units.far else units.close / max(far, units.close),
        0.0 if highest > units.reach else 1 - units.slope * abs(height - units.knuckle),
        0.0 if distance > units.reach else 0.82 + units.travel / max(distance, units.close),
        0.0 if turn > 135 else 1 - 0.0032 * turn,
        _frequency(values["frequency"], values["duration"], starts_high),
        _COUPLING[values["coupling"]][height >= units.knuckle],
    )
    limit = units.load
    for multiplier in multipliers:
        limit *= multiplier
    index = values["load"] / limit if limit > 0 else None
    return (name, limit, index, *multipliers)


def _lifting(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    destination = values["destination"]
    if destination["horizontal"] is None and destination["asymmetry"] > 0:
        problems.add(
            ("inputs", "destination", "horizontal"),
            "An asymmetry angle at the destination needs its horizontal distance too.",
            "Give 'horizontal', or leave the angle out when the load is not put down with care.",
        )
        return None
    rows = [_place(values, "Origin", values["origin"])]
    if destination["horizontal"] is not None:
        rows.append(_place(values, "Destination", destination))
    mass = _UNITS[values["units"]].mass
    columns = (
        Column("place", "Place", None),
        Column("recommended_weight_limit", "Recommended weight limit", mass),
        Column("lifting_index", "Lifting index (none when the limit is 0)"),
        *_MULTIPLIERS,
    )
    return Answer((), (Table("limits", "Limits", columns, tuple(rows)),))


_LENGTH = Number(0, 1000)
_ANGLE = Field(
    "asymmetry",
    "Asymmetry angle",
    Number(0, 180),
    "Degrees between straight ahead and the load. Above 135 the limit is 0.",
    required=False,
    default=0.0,
)

NIOSH_LIFTING = Calculator(
    kind="niosh_lifting",
    title="Lifting limit (NIOSH)",
    summary=(
        "The weight nearly all healthy workers can lift in a task without a raised risk of low "
        "back pain, and the lifting index: the load over that limit. Not for lifting with one "
        "hand, seated or kneeling, for over 8 hours, or of unstable loads."
    ),
    domain="ergonomics",
    fields=(
        Field(
            "units",
            "Units",
            Choice({"metric": "Centimetres and kilograms", "us": "Inches and pounds"}),
        ),
        Field("load", "Load", Number(0, 10_000), "The weight lifted, in kg or lb."),
        Field(
            "origin",
            "Origin",
            Group(
                (
                    Field(
                        "horizontal",
                        "Horizontal distance",
                        _LENGTH,
                        "From the ankles to the hands, along the floor.",
                    ),
                    Field("vertical", "Height of the hands", _LENGTH, "Above the floor."),
                    _ANGLE,
                )
            ),
            "Where the lift starts.",
        ),
        Field(
            "destination",
            "Destination",
            Group(
                (
                    Field("vertical", "Height of the hands", _LENGTH, "Above the floor."),
                    Field(
                        "horizontal",
                        "Horizontal distance",
                        _LENGTH,
                        "Give it when the load is put down with care: the limit is then worked "
                        "out at the destination too.",
                        required=False,
                    ),
                    _ANGLE,
                )
            ),
            "Where the lift ends.",
        ),
        Field("frequency", "Lifts per minute", Number(0, 1000)),
        Field(
            "duration",
            "Duration",
            Choice(
                {
                    "short": "Up to 1 hour, then as long on light work",
                    "moderate": "Up to 2 hours, then 0.3 of that time on light work",
                    "long": "Up to 8 hours",
                }
            ),
        ),
        Field(
            "coupling",
            "Grip",
            Choice({"good": "Good", "fair": "Fair", "poor": "Poor"}),
            "Good: handles or cut-outs. Fair: the fingers bend 90 degrees under the box. Poor: "
            "bulky, or hard to hold.",
        ),
    ),
    citation=Citation(
        formula=(
            "NIOSH (1994, revised 2021), Applications Manual for the Revised NIOSH Lifting "
            "Equation, DHHS (NIOSH) 94-110, section 1.3"
        ),
        example="Section 3.2.1, Example 1, Loading Punch Press Stock",
        url="https://doi.org/10.26616/NIOSHPUB94110revised092021",
    ),
    example={
        "units": "us",
        "load": 44,
        "origin": {"horizontal": 23, "vertical": 15},
        "destination": {"vertical": 63, "horizontal": 23},
        "frequency": 0.2,
        "duration": "short",
        "coupling": "fair",
    },
    compute=_lifting,
)
