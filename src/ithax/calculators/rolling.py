"""What a cold rolling pass needs (spec 7 "Calculators of machine parts and rolling";
`docs/research/m37-machine-parts.md`; #991).

The mean pressure of a slab with friction gives the force on a unit of width as a L + b L^2, L being
the length of contact. Hitchcock's flattened radius gives L^2 = R draft + R c (a L + b L^2), so L is
the one root above 0 of (1 - R c b) L^2 - R c a L - R draft = 0. The neutral angle is Bland and
Ford's, without tension. Lengths are in mm and stresses in MPa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Value
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Number, Problems
from ithax.model.units import UNIT_SIZES

__all__ = ["COLD_ROLLING"]

#: In seconds.
_MINUTE = float(UNIT_SIZES["min"])
#: The share by which a limit may be missed by rounding alone.
_ROUNDING = 1e-9
#: The longest contact, as a share of the roll's radius, for which its arc is taken as short.
_LONGEST = 0.5
#: How many times its own radius a roll may flatten to before the answer says it is rough.
_FLATTENED = 2
_THICKNESS = Number(0.001, 1000)


@dataclass(frozen=True)
class _Contact:
    length: float
    radius: float
    #: On a unit of width, in N/mm.
    force: float


def _flow_stress(values: Mapping[str, Any], strain: float) -> float:
    """The mean of K e^n over the pass, from the strain the strip had before."""
    before, power = values["strain"], values["hardening"] + 1
    if before <= strain:
        grown = (before + strain) ** power - before**power
        return float(values["strength"] * grown / (power * strain))
    # The difference of two powers, told from 0 without loss for a small pass.
    grown = before**power * math.expm1(power * math.log1p(strain / before))
    return float(values["strength"] * grown / (power * strain))


def _contact(values: Mapping[str, Any], flow: float, problems: Problems) -> _Contact | None:
    radius, draft = values["radius"], values["entry"] - values["exit"]
    flat = 2 / math.sqrt(3) * flow
    rising = flat * values["friction"] / (values["entry"] + values["exit"])
    modulus = values["modulus"]
    given = 0.0 if modulus is None else (
        16 * (1 - values["poisson"] ** 2) / (math.pi * 1000 * modulus)
    )  # fmt: skip
    square, line = 1 - radius * given * rising, radius * given * flat
    length = math.inf
    if square > 0:
        length = (line + math.sqrt(line**2 + 4 * square * radius * draft)) / (2 * square)
    if length > _LONGEST * radius * (1 + _ROUNDING):
        message = "The strip would touch the rolls along more than half their radius."
        # On larger rolls the draft takes a smaller share of the radius, and flattening a larger.
        size = "smaller" if radius * given * rising / 4 > draft / radius else "larger"
        flattens = given > 0 and math.sqrt(radius * draft) <= _LONGEST * radius
        hint = f"Try a smaller reduction, or {size}{' or stiffer' if flattens else ''} rolls."
        problems.add(("inputs", "exit"), message, hint)
        return None
    return _Contact(length, length**2 / draft, flat * length + rising * length**2)


def _neutral(values: Mapping[str, Any], radius: float) -> float | None:
    """The angle at which strip and rolls go equally fast; ``None`` when the strip lags."""
    leaves, draft = values["exit"], values["entry"] - values["exit"]
    ratio = math.sqrt(radius / leaves)
    entry = 2 * ratio * math.atan(math.sqrt(draft / leaves))
    neutral = (entry - math.log1p(draft / leaves) / values["friction"]) / 2
    return math.tan(neutral / (2 * ratio)) / ratio if neutral > 0 else None


def _forward_slip(neutral: float, radius: float, leaves: float) -> float:
    """How much faster than the rolls the strip leaves. At the neutral point it goes as fast as
    they do along the strip, and the same volume passes there and at the exit."""
    risen = 2 * math.sin(neutral / 2) ** 2  # 1 less the cosine
    return (1 - risen) * (1 + 2 * radius * risen / leaves) - 1


def _not_shown(
    values: Mapping[str, Any], contact: _Contact, bites: bool, neutral: float | None
) -> tuple[str, ...]:
    told = [
        "The strip is taken as pulled by nothing at either end; tension lowers the force.",
        "It is taken as much wider than thick, and cold: the answer does not show spread, heat, "
        "the effect of speed, the shape of the strip, or the give of the mill's frame.",
        "Friction and flow stress are the ones given, and the power is what the strip takes, "
        "without the losses of bearings and drive.",
    ]
    if values["modulus"] is None:
        told.append("The rolls are taken as stiff; thin, hard strip flattens them.")
    elif contact.radius > _FLATTENED * values["radius"] * (1 + _ROUNDING):
        told.append(
            "The rolls flatten to more than twice their radius: they are taken as still round, so "
            "force and power are rough here."
        )
    unknown = [name for name in ("force", "power") if values[name] is None]
    if unknown:
        told.append(f"The mill's greatest {' and '.join(unknown)} is not given, so not checked.")
    if not bites:
        told.append("Friction alone does not draw this strip between the rolls.")
    if neutral is None:
        told.append("Friction is too low for a neutral point, so the rolls would slip.")
    return tuple(told)


def _cold_rolling(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    draft = values["entry"] - values["exit"]
    if draft <= 0:
        message = "The strip does not leave thinner than it enters."
        problems.add(("inputs", "exit"), message, "Give an exit thickness below the entry's.")
        return None
    flow = _flow_stress(values, math.log1p(draft / values["exit"]))
    contact = _contact(values, flow, problems)
    if contact is None:
        return None
    force = contact.force * values["width"] / 1000
    torque = force * values["arm"] * contact.length / 1000
    power = torque * 2 * math.pi * values["speed"] / _MINUTE
    greatest = values["friction"] ** 2 * values["radius"]
    bites = draft <= greatest * (1 + _ROUNDING)
    neutral = _neutral(values, contact.radius)
    slip = None if neutral is None else _forward_slip(neutral, contact.radius, values["exit"])
    around = 2 * math.pi * values["radius"] / 1000 * values["speed"] / _MINUTE
    short = [
        name
        for name, needed, most in (
            ("force", force, values["force"]),
            ("power", power, values["power"]),
        )
        if most is not None and needed > most * (1 + _ROUNDING)
    ]
    if not bites or neutral is None:
        short.append("friction")
    checked = values["force"] is not None or values["power"] is not None
    holds = "no" if short else "yes" if checked else None
    return Answer(
        values=(
            Value("holds", "The mill can make this pass", holds, None),
            Value("lacks", "What is not enough", ", ".join(short) or (holds and "nothing"), None),
            Value("force", "Rolling force", force, "kN"),
            Value("torque", "Torque of one roll", torque, "kN m"),
            Value("power", "Power of one roll", power, "kW"),
            Value("flow_stress", "Mean flow stress", flow, "MPa"),
            Value("contact_length", "Length of contact", contact.length, "mm"),
            Value("flattened_radius", "Radius of the flattened roll", contact.radius, "mm"),
            Value("greatest_draft", "Most that friction draws in, in thickness", greatest, "mm"),
            Value("neutral_angle", "Angle of the neutral point", neutral, "rad"),
            Value("forward_slip", "Forward slip", slip),
            Value("exit_speed", "Speed of the strip as it leaves",
                  None if slip is None else around * (1 + slip), "m/s"),
        ),
        not_shown=_not_shown(values, contact, bites, neutral),
    )  # fmt: skip


COLD_ROLLING = Calculator(
    kind="cold_rolling",
    title="Cold rolling pass",
    summary=(
        "The force, torque and power of one cold pass of flat strip, and whether the mill can "
        "give them."
    ),
    domain="rolling",
    fields=(
        Field("entry", "Thickness in, in mm", _THICKNESS),
        Field("exit", "Thickness out, in mm", _THICKNESS),
        Field("width", "Width in mm", Number(0.1, 1e4)),
        Field("radius", "Radius of the rolls in mm", Number(1, 1e4)),
        Field("speed", "Speed of the rolls in rpm", Number(0.001, 1e5)),
        Field("friction", "Friction", Number(0.001, 1), "Between the strip and the rolls."),
        Field(
            "strength",
            "Strength of the strip in MPa",
            Number(1, 1e5),
            "K of the flow stress K * strain ^ n.",
        ),
        Field("hardening", "Hardening of the strip", Number(0, 1), "n of the same."),
        Field(
            "strain",
            "Strain before the pass",
            Number(0, 10),
            "From earlier passes; 0 for annealed strip.",
            required=False,
            default=0,
        ),
        Field(
            "arm",
            "Lever arm of the torque",
            Number(0.1, 1),
            "As a share of the length of contact; 0.4 is also quoted for cold strip.",
            required=False,
            default=0.5,
        ),
        Field(
            "modulus",
            "Modulus of the rolls in GPa",
            Number(1, 1e4),
            "210 for steel. The rolls do not flatten when left out.",
            required=False,
        ),
        Field(
            "poisson",
            "Poisson's ratio of the rolls",
            Number(0, 0.5),
            required=False,
            default=0.3,
        ),
        Field("force", "Greatest force of the mill in kN", Number(1e-3, 1e9), required=False),
        Field("power", "Greatest power of one roll in kW", Number(1e-3, 1e9), required=False),
    ),
    citation=Citation(
        formula=(
            "Mean pressure of a slab with friction: R. Singh, ME 206, Rolling, IIT Bombay, slides "
            "20 to 23; flattened radius (Hitchcock) and neutral angle (Bland and Ford): H. L. F. "
            "Nascimento and others (2016), equations 2, 3, 7, 15 and 16; forward slip: the same "
            "volume of strip passes the neutral point and the exit"
        ),
        example=(
            "ME 206, slides 24 to 26: 75 to 60 mm, 250 mm wide, rolls of 750 mm at 100 rpm: "
            "18.74 MN and 7.36 MW a roll, too much for motors of 5 MW"
        ),
        url="https://www.me.iitb.ac.in/~ramesh/courses/ME206/Rolling.pdf",
    ),
    example={
        "entry": 75,
        "exit": 60,
        "width": 250,
        "radius": 375,
        "speed": 100,
        "friction": 0.2,
        "strength": 1100,
        "hardening": 0.14,
        "strain": 0,
        "arm": 0.5,
        "power": 5000,
    },
    compute=_cold_rolling,
)
