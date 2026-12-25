"""Does a shaft outlast its load (spec 7 "Calculators of machine parts and rolling";
`docs/research/m37-machine-parts.md`; #988).

NASA RP-1123, equations 28 to 31: a straight line on log-log axes from the true fracture strength
at one cycle to the fatigue limit at a million, lowered by the steady torque, with Miner's rule.
Written with the exponent p, 1 over the line's slope, the factor of safety on the bending moments is

    pi d^3 fracture / (32 (sum of cycles * moment^p)^(1/p))

It falls with p, since every row has one cycle or more, and p falls with the limit; the limit rises
with the diameter, so the factor of safety does too, and one diameter has the safety asked for.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Column, Table, Value, figure
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Group, Number, Problems, Rows
from ithax.calculators.roots import root_between

__all__ = ["SHAFT_FATIGUE"]

#: The square root of 77.8, which equation 29 gives for the torque's share: 3 (16 / pi)^2.
_TORQUE = math.sqrt(77.8)
#: The cycles at which the fatigue limit is read, as a power of ten.
_LIMIT_AT = 6
#: RP-1123: the true fracture strength is about the tensile strength and 345 MPa.
_ABOVE_TENSILE = 345
#: Below about so many cycles notches yield, and the line is not for them (RP-1123, page 16).
_SHORT = 1000
#: A schedule that repeats more often than ten to this power is not counted.
_MOST_REPEATS = 15
#: The share by which a factor of safety may miss the one asked for, by rounding alone.
_ROUNDING = 1e-9
_STRENGTH = Number(1, 1e5)


@dataclass(frozen=True)
class _Shaft:
    """The load in N mm and the steel in MPa. ``limit`` is the fatigue limit without torque."""

    torque: float
    #: Each bending moment with its cycles.
    schedule: Sequence[tuple[float, float]]
    limit: float
    fracture: float
    yields: float

    @property
    def largest(self) -> float:
        return max(moment for moment, _ in self.schedule)

    @property
    def no_limit_at(self) -> float:
        """The diameter at which the torque alone leaves no fatigue limit."""
        return math.cbrt(_TORQUE * self.torque / self.yields)

    def limit_at(self, diameter: float) -> float:
        share = (self.no_limit_at / diameter) ** 6
        return self.limit * math.sqrt(1 - share) if share < 1 else 0.0

    def exponent(self, limit: float) -> float:
        return _LIMIT_AT / math.log10(self.fracture / limit)

    def strength(self, limit: float) -> float:
        """The factor of safety, over the cube of the diameter."""
        power = self.exponent(limit)
        damage = math.fsum(n * (moment / self.largest) ** power for moment, n in self.schedule)
        return math.pi * self.fracture / (32 * self.largest * math.pow(damage, 1 / power))

    def bending(self, diameter: float) -> float:
        """The factor of safety on the bending moments."""
        limit = self.limit_at(diameter)
        return self.strength(limit) * diameter**3 if limit > 0 else 0.0

    def yielding(self, diameter: float) -> float:
        """The factor of safety against yielding (equations 5 and 6, without an axial force)."""
        load = math.hypot(self.largest, math.sqrt(3) / 2 * self.torque)
        return self.yields * math.pi * diameter**3 / (32 * load)

    def smallest(self, safety: float) -> float | None:
        """The smallest diameter with ``safety`` on the bending moments and against yielding."""
        against_yielding = math.cbrt(safety / self.yielding(1))
        low = self.no_limit_at
        if low == 0:  # no torque, or one too small to count
            return max(against_yielding, math.cbrt(safety / self.strength(self.limit)))
        # From here up at least half of the limit is left, so its diameter is enough.
        half = math.cbrt(safety / self.strength(self.limit / 2))
        high = max(low * (4 / 3) ** (1 / 6), half) * (1 + _ROUNDING)
        found = root_between(lambda diameter: self.bending(diameter) - safety, low, high)
        return None if found is None else max(against_yielding, found)


def _shaft_of(values: Mapping[str, Any], problems: Problems) -> _Shaft | None:
    tensile = values["tensile"]
    given, fracture = values["fatigue_limit"], values["fracture_strength"]
    limit = values["factor"] * (tensile / 2 if given is None else given)
    fracture = tensile + _ABOVE_TENSILE if fracture is None else fracture
    before = len(problems.issues)
    if values["yield_strength"] > tensile:
        message = "The yield strength is above the tensile strength."
        hint = "Give a yield strength of at most the tensile strength."
        problems.add(("inputs", "yield_strength"), message, hint)
    if fracture <= max(limit, given or 0):
        message = "The true fracture strength is not above the fatigue limit."
        hint = "Give one above the fatigue limit, or leave it out for the tensile strength and 345."
        problems.add(("inputs", "fracture_strength"), message, hint)
    if len(problems.issues) > before:
        return None
    schedule = [(1000 * one["moment"], one["cycles"]) for one in values["schedule"]]
    return _Shaft(1000 * values["torque"], schedule, limit, fracture, values["yield_strength"])


def _repeats(shaft: _Shaft, diameter: float) -> float | None:
    """How often the schedule can run before Miner's sum is 1; ``None`` for beyond counting."""
    factor, limit = shaft.bending(diameter), shaft.limit_at(diameter)
    if factor == 0:
        return 0.0
    power = shaft.exponent(limit) * math.log10(factor)
    return 10**power if power <= _MOST_REPEATS else None


def _not_shown(shaft: _Shaft, repeats: float | None, limit: float) -> tuple[str, ...]:
    told = [
        "The strengths and the factor on the fatigue limit are the ones given: the answer does not "
        "check them, nor that a design standard is met.",
        "It does not show bending stiffness, critical speed, an axial force, or a torque that "
        "varies.",
        "The factor on the bending moments does not cover a larger torque.",
    ]
    if limit == 0:
        told.append("The torque alone leaves this diameter no fatigue limit.")
    turns = math.fsum(n for _, n in shaft.schedule)
    if min(turns, turns if repeats is None else repeats * turns) < _SHORT:
        told.append(
            f"Below about {_SHORT:,} cycles the steel yields at its notches: so short a life asks "
            "for an analysis of the strain there, which this is not."
        )
    if repeats is None:
        told.append(
            f"The schedule can be repeated more than 10^{_MOST_REPEATS} times; it is not counted."
        )
    elif repeats * turns > 10**_LIMIT_AT:
        told.append(
            "Past a million cycles the line goes on falling, as damaged steel has no limit it is "
            "safe below; tests of such long lives are few."
        )
    return tuple(told)


def _shaft_fatigue(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    shaft = _shaft_of(values, problems)
    if shaft is None:
        return None
    diameter, safety = values["diameter"], values["safety"]
    bending, yielding = shaft.bending(diameter), shaft.yielding(diameter)
    limit, repeats = shaft.limit_at(diameter), _repeats(shaft, diameter)
    holds = min(bending, yielding) >= safety * (1 - _ROUNDING)
    decides = "fatigue" if bending <= yielding else "yielding"
    stress = 32 / (math.pi * diameter**3)
    rows = tuple((one["moment"], one["cycles"], 1000 * one["moment"] * stress)
                 for one in values["schedule"])  # fmt: skip
    return Answer(
        values=(
            Value("holds", f"Has a safety of {figure(safety)}", "yes" if holds else "no", None),
            Value("decides", "What decides", decides, None),
            Value("bending_safety", "Factor of safety on the bending moments", bending),
            Value("yield_safety", "Factor of safety against yielding", yielding),
            Value("repeats", "Times the schedule can be repeated", repeats),
            Value("smallest_diameter", "Smallest diameter with that safety",
                  shaft.smallest(safety), "mm"),
            Value("limit", "Fatigue limit left to the shaft", limit, "MPa"),
        ),
        tables=(
            Table(
                "stresses",
                "Bending stress",
                (
                    Column("moment", "Bending moment", "N m"),
                    Column("cycles", "Cycles"),
                    Column("stress", "Stress", "MPa"),
                ),
                rows,
            ),
        ),
        not_shown=_not_shown(shaft, repeats, limit),
    )  # fmt: skip


SHAFT_FATIGUE = Calculator(
    kind="shaft_fatigue",
    title="Shaft fatigue",
    summary=(
        "Whether a solid round shaft outlasts a steady torque and bending that reverses as it "
        "turns, and the smallest diameter that does."
    ),
    domain="machine_parts",
    fields=(
        Field("diameter", "Diameter in mm", Number(0.1, 1e4)),
        Field("torque", "Steady torque in N m", Number(0, 1e9)),
        Field(
            "schedule",
            "Bending moments",
            Rows(
                Group(
                    (
                        Field("moment", "Bending moment in N m", Number(1e-3, 1e9)),
                        Field("cycles", "Cycles", Number(1, 1e12, whole=True)),
                    )
                ),
                100,
            ),
            "One turn of the shaft is one cycle.",
        ),
        Field("tensile", "Tensile strength in MPa", _STRENGTH),
        Field("yield_strength", "Yield strength in MPa", _STRENGTH),
        Field(
            "fatigue_limit",
            "Fatigue limit in MPa",
            _STRENGTH,
            "Of a polished test bar in bending, at a million cycles. Half the tensile strength "
            "when left out.",
            required=False,
        ),
        Field(
            "fracture_strength",
            "True fracture strength in MPa",
            _STRENGTH,
            "The tensile strength and 345 MPa when left out.",
            required=False,
        ),
        Field(
            "factor",
            "Factor on the fatigue limit",
            Number(0.01, 2),
            "The product of the factors for surface, size, reliability, notches and the rest.",
        ),
        Field("safety", "Factor of safety asked for", Number(1, 100)),
    ),
    citation=Citation(
        formula=(
            "Stress-life line with Miner's rule: S. H. Loewenthal, Design of Power-Transmitting "
            "Shafts, NASA RP-1123 (1984), equations 5, 6 and 28 to 31"
        ),
        example=(
            "The same, pages 18 and 19: SAE 1045 steel, 3,000 N m, bending of 2,000, 1,500 and "
            "1,000 N m over 100,000 cycles, safety 2: a diameter of 0.056 m"
        ),
        url="https://ntrs.nasa.gov/citations/19840018973",
    ),
    example={
        "diameter": 56,
        "torque": 3000,
        "schedule": [
            {"moment": 2000, "cycles": 15000},
            {"moment": 1500, "cycles": 35000},
            {"moment": 1000, "cycles": 50000},
        ],
        "tensile": 724,
        "yield_strength": 634,
        "fatigue_limit": 323,
        "fracture_strength": 1227,
        "factor": 0.4,
        "safety": 2,
    },
    compute=_shaft_fatigue,
)
