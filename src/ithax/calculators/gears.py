"""Do the teeth of two spur gears hold, and how long until they pit (spec 7 "Calculators of
machine parts and rolling"; `docs/research/m37-machine-parts.md`; #990).

Strength is AGMA's form of the bending and the contact stress, as lecture 9 of IIT Madras' Machine
Design II works it out. Life is Lundberg and Palmgren's law for gears of NASA RP-1152, equations 67
to 73. Lengths are in mm, forces in N and stresses in MPa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Column, Table, Value, figure
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Group, Number, Problems
from ithax.model.units import UNIT_SIZES

__all__ = ["GEAR_LIFE", "GEAR_STRENGTH"]

#: In seconds.
_MINUTE, _HOUR = float(UNIT_SIZES["min"]), float(UNIT_SIZES["h"])
#: The share by which a factor of safety may miss the one asked for, by rounding alone.
_ROUNDING = 1e-9
#: Of gears made of AISI 9310 steel, for N and mm (RP-1152, equation 68), in millions of cycles.
_LIFE = 6.44e9
#: The Weibull slope of the lives of gear teeth (RP-1152).
_SLOPE = 2.5
#: Above so many pairs in contact the law's life runs off, to no limit at two.
_NEARLY_TWO = 1.9

_TEETH = Number(5, 1000, whole=True)
_STRENGTH = Number(1, 1e5)
_FACTOR = Number(0.1, 100)
_MODULE = Field("module", "Module in mm", Number(0.01, 1000))
_WIDTH = Field("width", "Width of the teeth in mm", Number(0.01, 1e4))
_ANGLE = Field("angle", "Pressure angle in degrees", Number(10, 35), required=False, default=20)
_SPEED = Field("speed", "Speed of the pinion in rpm", Number(0.001, 1e6))
_POWER = Field("power", "Power in kW", Number(1e-6, 1e7))


@dataclass(frozen=True)
class _Tooth:
    name: str
    bending: float
    bending_safety: float
    contact_safety: float
    #: The greatest load on the pitch line with the safety asked for, in bending and in contact.
    bending_load: float
    contact_load: float


def _in_order(pinion: int, gear: int, place: str, problems: Problems) -> bool:
    if gear < pinion:
        message = f"The gear has fewer teeth ({gear:,}) than the pinion ({pinion:,})."
        problems.add(("inputs", place, "teeth"), message, "The pinion is the smaller of the two.")
        return False
    return True


def _teeth(values: Mapping[str, Any], raised: float, load: float) -> tuple[list[_Tooth], float]:
    """Both gears' teeth, and the contact stress; ``raised`` is the product of the factors."""
    pinion, gear, safety = values["pinion"], values["gear"], values["safety"]
    width, module, angle = values["width"], values["module"], math.radians(values["angle"])
    ratio = gear["teeth"] / pinion["teeth"]
    form = math.sin(angle) * math.cos(angle) / 2 * ratio / (ratio + 1)
    across = module * pinion["teeth"]
    contact = values["elastic"] * math.sqrt(load * raised / (width * across * form))
    teeth = []
    for name, one in (("pinion", pinion), ("gear", gear)):
        bending = load * raised / (width * module * one["shape"])
        in_bending, in_contact = one["bending"] / bending, one["contact"] / contact
        allowed = load * in_bending / safety, load * (in_contact / safety) ** 2
        teeth.append(_Tooth(name, bending, in_bending, in_contact, *allowed))
    return teeth, contact


def _strength_values(values: Mapping[str, Any]) -> Answer:
    safety, speed = values["safety"], values["speed"]
    along = math.pi * values["module"] * values["pinion"]["teeth"] / 1000 * speed / _MINUTE
    load = 1000 * values["power"] / along
    dynamic = values["dynamic"]
    if dynamic is None:
        dynamic = (50 + math.sqrt(200 * along)) / 50
    raised = dynamic * values["overload"] * values["mounting"]
    teeth, contact = _teeth(values, raised, load)
    factors = {
        f"{kind} of the {one.name}": factor
        for one in teeth
        for kind, factor in (("bending", one.bending_safety), ("contact", one.contact_safety))
    }
    # The one that leaves room for the least load: contact stress grows with the load's root.
    allowed = [load for one in teeth for load in (one.bending_load, one.contact_load)]
    most, decides = min(zip(allowed, factors, strict=True), key=lambda pair: pair[0])
    holds = min(factors.values()) >= safety * (1 - _ROUNDING)
    rows = tuple(
        (
            one.name,
            one.bending,
            one.bending_safety,
            contact,
            one.contact_safety,
            one.bending_load,
            one.contact_load,
        )
        for one in teeth
    )
    return Answer(
        values=(
            Value("holds", f"Has a safety of {figure(safety)}", "yes" if holds else "no", None),
            Value("decides", "What decides", decides, None),
            Value("safety", "Factor of safety of what decides", factors[decides]),
            Value("greatest_power", "Greatest power with that safety", most * along / 1000, "kW"),
            Value("load", "Load on the pitch line", load, "N"),
            Value("pitch_speed", "Speed of the pitch line", along, "m/s"),
            Value("dynamic", "Dynamic factor", dynamic),
        ),
        tables=(Table("teeth", "Teeth", _TEETH_COLUMNS, rows),),
        not_shown=(
            "The strengths and the factors are the ones given, with those for life, temperature "
            "and reliability in the strengths: the answer does not check them, nor that a design "
            "standard is met.",
            "The factor of safety in contact is on the stress; the load it leaves room for is its "
            "square.",
            "It does not show wear, scuffing, the heat of the oil, or the shafts and bearings, nor "
            "whether the teeth of the two gears fit together.",
        ),
    )


_TEETH_COLUMNS = (
    Column("gear", "Gear", None),
    Column("bending", "Bending stress", "MPa"),
    Column("bending_safety", "Factor of safety in bending"),
    Column("contact", "Contact stress", "MPa"),
    Column("contact_safety", "Factor of safety in contact"),
    Column("bending_load", "Greatest load in bending", "N"),
    Column("contact_load", "Greatest load in contact", "N"),
)


def _gear_strength(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    if not _in_order(values["pinion"]["teeth"], values["gear"]["teeth"], "gear", problems):
        return None
    return _strength_values(values)


def _gear(title: str, name: str) -> Field:
    shape = "From the tables or charts of the standard; often called J."
    parts = (
        Field("teeth", "Teeth", _TEETH),
        Field("shape", "Geometry factor in bending", Number(0.01, 10), shape),
        Field("bending", "Bending strength in MPa", _STRENGTH),
        Field("contact", "Contact strength in MPa", _STRENGTH),
    )
    return Field(name, title, Group(parts))


GEAR_STRENGTH = Calculator(
    kind="gear_strength",
    title="Strength of spur gears",
    summary=(
        "Whether the teeth of two spur gears hold in bending and at their surface, and the "
        "greatest power they carry."
    ),
    domain="machine_parts",
    fields=(
        _MODULE,
        _WIDTH,
        _ANGLE,
        _SPEED,
        _POWER,
        Field("overload", "Overload factor", _FACTOR, "1 for an even drive and load."),
        Field("mounting", "Mounting factor", _FACTOR, "How unevenly the width is loaded."),
        Field(
            "dynamic",
            "Dynamic factor",
            _FACTOR,
            "That of hobbed gears at the pitch line's speed when left out.",
            required=False,
        ),
        Field(
            "elastic",
            "Elastic coefficient in the root of MPa",
            Number(1, 1e4),
            "191 for steel on steel.",
            required=False,
            default=191,
        ),
        _gear("Pinion", "pinion"),
        _gear("Gear", "gear"),
        Field("safety", "Factor of safety asked for", Number(1, 100)),
    ),
    citation=Citation(
        formula=(
            "AGMA's bending and contact stress with the geometry factors J and I: K. Gopinath and "
            "M. M. Mayuram, Machine Design II, IIT Madras, lecture 9, equations 9.1, 9.9 and 9.11"
        ),
        example=(
            "The same, problems 1 and 2: 18 and 36 teeth of module 2.5 mm at 1,720 rpm carry 947 "
            "and 962 N in bending at a safety of 1.5, 3.84 kW, and 931 N in contact at 1.2"
        ),
        url="https://archive.nptel.ac.in/content/storage2/courses/112106137/pdf/2_9.pdf",
    ),
    example={
        "module": 2.5,
        "width": 35,
        "angle": 20,
        "speed": 1720,
        "power": 3.8,
        "overload": 1.25,
        "mounting": 1.6,
        "elastic": 191,
        "pinion": {"teeth": 18, "shape": 0.338, "bending": 150.7, "contact": 954},
        "gear": {"teeth": 36, "shape": 0.385, "bending": 134.6, "contact": 954},
        "safety": 1.5,
    },
    compute=_gear_strength,
)


@dataclass(frozen=True)
class _Mesh:
    """Two uncorrected spur gears of standard height at their standard distance, in mm."""

    module: float
    angle: float
    teeth: tuple[int, int]

    def base(self, at: int) -> float:
        return self.teeth[at] * self.module / 2 * math.cos(self.angle)

    def reach(self, at: int) -> float:
        """From where the line of contact touches the gear's base circle to its tip circle."""
        tip = self.teeth[at] * self.module / 2 + self.module
        return math.sqrt(tip**2 - self.base(at) ** 2)

    @property
    def between(self) -> float:
        """Along the line of contact, from one base circle to the other."""
        return math.fsum(self.teeth) * self.module / 2 * math.sin(self.angle)

    @property
    def step(self) -> float:
        """The pitch along the base circle."""
        return math.pi * self.module * math.cos(self.angle)

    @property
    def path(self) -> float:
        return self.reach(0) + self.reach(1) - self.between

    @property
    def curvature(self) -> float:
        """Equation 69."""
        radii = (count * self.module / 2 * math.sin(self.angle) for count in self.teeth)
        return math.fsum(1 / radius for radius in radii)

    def tip_thickness(self, at: int) -> float:
        """Of a tooth at its tip circle; below 0 its flanks meet before it is as high as that."""
        tip = self.teeth[at] * self.module / 2 + self.module
        there = math.acos(self.base(at) / tip)
        grown = (math.tan(self.angle) - self.angle) - (math.tan(there) - there)
        return 2 * tip * (math.pi / (2 * self.teeth[at]) + grown)

    def starts(self, at: int) -> float:
        """Where contact starts, from the gear's base circle; below 0 the teeth interfere."""
        return self.between - self.reach(1 - at)

    def flank(self, at: int) -> float:
        """The length of the tooth that carries the load alone (RP-1152, page 36)."""
        alone = 2 * self.step - self.path
        return alone * (self.starts(at) + self.path - self.step + alone / 2) / self.base(at)


def _mesh(values: Mapping[str, Any], problems: Problems) -> _Mesh | None:
    teeth = (values["pinion"], values["gear"])
    mesh = _Mesh(values["module"], math.radians(values["angle"]), teeth)
    if teeth[1] < teeth[0]:
        message = f"The gear has fewer teeth ({teeth[1]:,}) than the pinion ({teeth[0]:,})."
        problems.add(("inputs", "gear"), message, "The pinion is the smaller of the two.")
        return None
    if mesh.starts(0) < 0:
        message = "The gear's teeth would cut into the pinion's below its base circle."
        hint = "Give the pinion more teeth, or a larger pressure angle."
        problems.add(("inputs", "pinion"), message, hint)
        return None
    if mesh.tip_thickness(0) <= 0:
        message = "The pinion's teeth come to a point before they are of standard height."
        hint = "Give the pinion more teeth, or a smaller pressure angle."
        problems.add(("inputs", "pinion"), message, hint)
        return None
    pairs = mesh.path / mesh.step
    if not 1 <= pairs < 2:
        found = "Two pairs of teeth or more are" if pairs >= 2 else "Less than one pair is"
        message = f"{found} in contact; the formula is for one to two."
        problems.add(("inputs", "angle"), message, "Change the pressure angle or the teeth.")
        return None
    return mesh


def _gear_life(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    mesh = _mesh(values, problems)
    if mesh is None:
        return None
    speed, reliability = values["speed"], values["reliability"]
    load = 1e6 * values["power"] / (speed * 2 * math.pi / _MINUTE) / mesh.base(0)
    common = values["material"] * _LIFE * load**-4.3 * values["width"] ** 3.9 * mesh.curvature**-5
    held = (math.log(100 / reliability) / math.log(1 / 0.9)) ** (1 / _SLOPE)
    rows, hours = [], []
    for at, name in enumerate(("pinion", "gear")):
        tooth = common * mesh.flank(at) ** -0.4
        whole = tooth * mesh.teeth[at] ** (-1 / _SLOPE)
        an_hour = _HOUR / _MINUTE * speed * mesh.teeth[0] / mesh.teeth[at] / 1e6
        hours.append(whole / an_hour)
        lives = tooth / an_hour, held * tooth / an_hour, whole / an_hour, held * whole / an_hour
        rows.append((name, tooth, *lives))
    first = min(hours)
    pair = first * math.fsum((first / one) ** _SLOPE for one in hours) ** (-1 / _SLOPE)
    at_that = f"at {figure(reliability)}%"
    return Answer(
        values=(
            Value("pair_life_at", f"Life of the pair {at_that}", held * pair, "h"),
            Value("pair_life", "Life of the pair at 90%", pair, "h"),
            Value("load", "Load on a tooth", load, "N"),
            Value("contact_ratio", "Pairs of teeth in contact", mesh.path / mesh.step),
        ),
        tables=(
            Table(
                "gears",
                "Each gear",
                (
                    Column("gear", "Gear", None),
                    Column("tooth_cycles", "Life of a tooth at 90%, in millions of turns"),
                    Column("tooth_life", "Life of a tooth at 90%", "h"),
                    Column("tooth_life_at", f"Life of a tooth {at_that}", "h"),
                    Column("gear_life", "Life of the gear at 90%", "h"),
                    Column("gear_life_at", f"Life of the gear {at_that}", "h"),
                ),
                tuple(rows),
            ),
        ),
        not_shown=_life_not_shown(mesh),
    )


def _life_not_shown(mesh: _Mesh) -> tuple[str, ...]:
    told = [
        "It is the life until a tooth's surface pits: it does not show whether a tooth breaks, "
        "wears or scuffs, nor the life of shafts and bearings.",
        "The law is fitted to tests of aircraft gears of AISI 9310 steel: another steel, "
        "finish or oil can change the life many times over. The material factor is as given.",
        "The load is taken as steady and even over the width, without overload or shock.",
    ]
    if mesh.path / mesh.step > _NEARLY_TWO:
        told.append(
            "Nearly two pairs of teeth are always in contact: the law counts only the short "
            "stretch that carries the load alone, so it gives too long a life here."
        )
    return tuple(told)


GEAR_LIFE = Calculator(
    kind="gear_life",
    title="Life of spur gears",
    summary="How long two spur gears run until their teeth pit, at the reliability asked for.",
    domain="machine_parts",
    fields=(
        _MODULE,
        _WIDTH,
        _ANGLE,
        Field("pinion", "Teeth of the pinion", _TEETH),
        Field("gear", "Teeth of the gear", _TEETH),
        _SPEED,
        _POWER,
        Field(
            "material",
            "Life of the steel against AISI 9310",
            Number(0.001, 1000),
            "1 for AISI 9310, melted in a vacuum.",
            required=False,
            default=1,
        ),
        Field(
            "reliability",
            "Reliability in percent",
            Number(1, 99.9999),
            "The share of pairs that last at least that long.",
            required=False,
            default=99,
        ),
    ),
    citation=Citation(
        formula=(
            "Lundberg and Palmgren's law for spur gears: J. J. Coy, D. P. Townsend and E. V. "
            "Zaretsky, Gearing, NASA RP-1152 (1985), equations 67 to 73"
        ),
        example=(
            "The same, section 5.1: two gears of 28 teeth, 149 kW at 10,000 rpm: a tooth lasts 627 "
            "million cycles or 1,045 h, and 408 h at 99%"
        ),
        url="https://ntrs.nasa.gov/citations/19860005142",
    ),
    example={
        "module": 3.175,
        "width": 9.52,
        "angle": 20,
        "pinion": 28,
        "gear": 28,
        "speed": 10000,
        "power": 149,
        "material": 1,
        "reliability": 99,
    },
    compute=_gear_life,
)
