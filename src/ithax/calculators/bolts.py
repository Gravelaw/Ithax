"""Does a bolted joint stay closed, and does its bolt hold (spec 7 "Calculators of machine parts
and rolling"; `docs/research/m37-machine-parts.md`; #989).

NASA/TM-20250005284: the parts are squeezed in two cones of 30 degrees, one from the head and one
from the nut, that meet where they are as wide (equation F.27 for each piece of a part). The outside
load enters at two depths. What lies between them is unloaded by it and what lies outside is not, so
the bolt feels the share n * bolt / (bolt + parts), n being the share of the parts' give that lies
between the two depths.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Value, figure
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Group, Number, Problems, Rows

__all__ = ["BOLTED_JOINT"]

_SLOPE = math.tan(math.radians(30))
#: The share by which a factor of safety may miss the one asked for, by rounding alone.
_ROUNDING = 1e-9
_LENGTH = Number(0.01, 1e4)
_MODULUS = Number(0.001, 1e4)
_FORCE = Number(0, 1e10)


@dataclass(frozen=True)
class _Parts:
    """What is clamped, in mm and MPa, from the head to the nut."""

    head: float
    nut: float
    hole: float
    #: Each part's thickness and modulus.
    layers: Sequence[tuple[float, float]]

    @property
    def length(self) -> float:
        return math.fsum(thick for thick, _ in self.layers)

    @property
    def widest(self) -> float:
        """The depth at which the two cones meet; one cone alone when one end is that much wider."""
        meet = self.length / 2 + (self.nut - self.head) / (4 * _SLOPE)
        return min(max(meet, 0.0), self.length)

    def _width(self, depth: float) -> float:
        from_head = self.head + 2 * _SLOPE * depth
        return min(from_head, self.nut + 2 * _SLOPE * (self.length - depth))

    def _pieces(self, start: float, end: float) -> Iterator[tuple[float, float, float]]:
        """The parts between two depths, cut where the cones meet: from, to and modulus."""
        top = 0.0
        for thick, modulus in self.layers:
            bottom = top + thick
            cuts = [max(top, start), min(max(self.widest, top, start), bottom, end)]
            cuts.append(min(bottom, end))
            for one, other in itertools.pairwise(cuts):
                if other > one:
                    yield one, other, modulus
            top = bottom

    def give(self, start: float, end: float) -> float:
        """How far the parts between two depths give for 1 N: 1 over their stiffness."""
        return math.fsum(self._give(*piece) for piece in self._pieces(start, end))

    def _give(self, start: float, end: float, modulus: float) -> float:
        small, wide = sorted((self._width(start), self._width(end)))
        # ln[(wide - hole)(small + hole) / ((wide + hole)(small - hole))], told from 1 without loss.
        gain = 2 * self.hole * (wide - small) / ((wide + self.hole) * (small - self.hole))
        return math.log1p(gain) / (math.pi * modulus * self.hole * _SLOPE)


@dataclass(frozen=True)
class _Joint:
    bolt: float
    clamped: float
    #: The share of the parts' give between the depths at which the load enters, and outside them.
    introduction: float
    outside: float
    preload: float

    @property
    def share(self) -> float:
        """The share of the outside load that the bolt feels while the joint is closed."""
        return self.introduction * self.bolt / (self.bolt + self.clamped)

    @property
    def rest(self) -> float:
        """1 less the share, without loss where the bolt is far stiffer than the parts."""
        return (self.clamped + self.outside * self.bolt) / (self.bolt + self.clamped)

    @property
    def opens_at(self) -> float:
        return self.preload / self.rest

    def opens(self, load: float) -> bool:
        return load >= self.opens_at

    def bolt_load(self, load: float) -> float:
        return load if self.opens(load) else self.preload + self.share * load

    def left(self, load: float) -> float:
        return 0.0 if self.opens(load) else max(self.preload - self.rest * load, 0.0)


def _preload(values: Mapping[str, Any], problems: Problems) -> float | None:
    preload, torque, nut_factor = (values[name] for name in ("preload", "torque", "nut_factor"))
    if (preload is None) == (torque is None):
        message = "The joint needs either a preload or the torque that gives it."
        problems.add(("inputs", "preload"), message, "Give one of 'preload' and 'torque'.")
        return None
    if torque is None:
        return float(preload)
    if nut_factor is None:
        message = "A torque gives a preload only through a nut factor."
        problems.add(
            ("inputs", "nut_factor"), message, "Add 'nut_factor', such as 0.2 for dry steel."
        )
        return None
    return float(1000 * torque / (nut_factor * values["bolt"]["diameter"]))


def _parts(values: Mapping[str, Any], problems: Problems) -> _Parts | None:
    head, nut, hole = values["head"], values["nut"], values["hole"]
    before = len(problems.issues)
    if hole < values["bolt"]["diameter"]:
        message = "The hole is smaller than the bolt."
        problems.add(("inputs", "hole"), message, "Give a hole at least as wide as the bolt.")
    for name, across in (("head", head), ("nut", nut)):
        if across <= hole:
            message = f"The {name} is not wider than the hole."
            hint = "Give the diameter that presses on the parts, wider than the hole."
            problems.add(("inputs", name), message, hint)
    layers = [(one["thickness"], one["modulus"]) for one in values["parts"]]
    parts = _Parts(head, nut, hole, layers)
    if values["load_from"] >= values["load_to"]:
        message = "The load must enter at two depths, the second below the first."
        problems.add(("inputs", "load_to"), message, "Give a depth above 'load_from'.")
    elif values["load_to"] > parts.length * (1 + _ROUNDING):
        message = f"The parts are {figure(parts.length)} mm thick in all, less than 'load_to'."
        problems.add(("inputs", "load_to"), message, "Give a depth within the parts.")
    elif values["load_from"] >= parts.length * (1 - _ROUNDING):
        message = "The load enters below the last part, so nothing lies between its two depths."
        problems.add(("inputs", "load_from"), message, "Give a depth above the last part's end.")
    return parts if len(problems.issues) == before else None


def _joint(values: Mapping[str, Any], parts: _Parts, preload: float) -> _Joint:
    bolt = values["bolt"]
    stiffness = bolt["stiffness"]
    if stiffness is None:
        stiffness = math.pi / 4 * bolt["diameter"] ** 2 * bolt["modulus"] / parts.length
    first, last = values["load_from"], values["load_to"]
    if last >= parts.length * (1 - _ROUNDING):  # the whole thickness, however it was summed
        last = parts.length
    between = parts.give(first, last)
    outside = parts.give(0, first) + parts.give(last, parts.length)
    whole = between + outside
    return _Joint(stiffness, 1 / whole, between / whole, outside / whole, preload)


def _not_shown(values: Mapping[str, Any], opens: bool) -> tuple[str, ...]:
    told = [
        "It does not show bending or shear of the bolt, fatigue, prying, stripped threads, or how "
        "hard the head presses on the parts.",
        "The strengths and stiffnesses are the ones given: the answer does not check them, nor "
        "that a design standard is met.",
        "The parts are taken to be wider than the cones of 30 degrees that the bolt squeezes, and "
        "the preload not to fall as the joint settles.",
        "The two depths at which the load enters decide much, and are the ones given: farther "
        "apart the bolt feels more of the load, closer together the joint opens sooner.",
    ]
    if values["bolt"]["stiffness"] is None:
        told.append(
            "The bolt's stiffness is that of a plain rod as long as the parts; a threaded length "
            "makes it lower."
        )
    if values["torque"] is not None:
        told.append(
            "The preload that a torque gives scatters widely from bolt to bolt, and the answer "
            "holds for the one worked out here."
        )
    if opens:
        told.append("The joint opens, so the bolt carries the whole load.")
    return tuple(told)


def _over(strength: float, load: float) -> float | None:
    """The factor of safety; ``None`` where there is no load to speak of."""
    factor = strength / load if load else math.inf
    return factor if math.isfinite(factor) else None


def _bolted_joint(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    preload, parts = _preload(values, problems), _parts(values, problems)
    if preload is None or parts is None:
        return None
    joint, load, safety = _joint(values, parts, preload), values["load"], values["safety"]
    carried, left = joint.bolt_load(load), joint.left(load)
    stress = carried / values["bolt"]["area"]
    bolt_safety = _over(values["bolt"]["proof"], stress)
    opening = _over(joint.opens_at, load)
    least = safety * (1 - _ROUNDING)
    closed = not joint.opens(load) and (opening is None or opening >= least)
    holds = closed and (bolt_safety is None or bolt_safety >= least)
    return Answer(
        values=(
            Value("holds", f"Has a safety of {figure(safety)}", "yes" if holds else "no", None),
            Value("opening_safety", "Factor of safety against opening", opening),
            Value("bolt_safety", "Factor of safety of the bolt on its proof strength", bolt_safety),
            Value("preload", "Preload", preload, "N"),
            Value("bolt_load", "Load of the bolt", carried, "N"),
            Value("bolt_stress", "Stress of the bolt", stress, "MPa"),
            Value("clamp_load", "Force left between the parts", left, "N"),
            Value("opens_at", "Load that opens the joint", joint.opens_at, "N"),
            Value("share", "Share of the load that the bolt feels", joint.share),
            Value("introduction", "Load introduction factor", joint.introduction),
            Value("bolt_stiffness", "Stiffness of the bolt", joint.bolt, "kN/mm"),
            Value("clamped_stiffness", "Stiffness of the parts", joint.clamped, "kN/mm"),
        ),
        not_shown=_not_shown(values, joint.opens(load) and load > 0),
    )


_BOLT = Group(
    (
        Field("diameter", "Diameter in mm", _LENGTH),
        Field("modulus", "Modulus in GPa", _MODULUS),
        Field("area", "Stress area of the thread in mm2", Number(1e-4, 1e8)),
        Field("proof", "Proof strength in MPa", Number(1, 1e5)),
        Field(
            "stiffness",
            "Stiffness in kN/mm",
            Number(1e-6, 1e12),
            "That of a plain rod as long as the parts when left out.",
            required=False,
        ),
    )
)
_PART = Group(
    (
        Field("thickness", "Thickness in mm", _LENGTH),
        Field("modulus", "Modulus in GPa", _MODULUS),
    )
)

BOLTED_JOINT = Calculator(
    kind="bolted_joint",
    title="Bolted joint",
    summary=(
        "Whether a preloaded joint stays closed under a load that pulls it apart, and what its "
        "bolt then carries."
    ),
    domain="machine_parts",
    fields=(
        Field("bolt", "Bolt", _BOLT),
        Field("head", "Diameter under the head in mm", _LENGTH, "What presses on the parts."),
        Field("nut", "Diameter under the nut in mm", _LENGTH, "What presses on the parts."),
        Field("hole", "Hole in mm", _LENGTH),
        Field("parts", "Parts, from the head to the nut", Rows(_PART, 50), "Washers too."),
        Field(
            "load_from",
            "First depth of the load in mm",
            Number(0, 1e6),
            "Below the head, where the load enters the upper parts. Farther from the second "
            "depth is harder on the bolt, closer opens the joint sooner.",
        ),
        Field("load_to", "Second depth of the load in mm", Number(0, 1e6), "For the lower parts."),
        Field("preload", "Preload in N", _FORCE, "Or give the torque.", required=False),
        Field("torque", "Tightening torque in N m", _FORCE, required=False),
        Field(
            "nut_factor",
            "Nut factor",
            Number(0.01, 10),
            "How friction turns a torque into a preload; for a torque alone.",
            required=False,
        ),
        Field("load", "Outside load on one bolt in N", _FORCE),
        Field("safety", "Factor of safety asked for", Number(1, 100)),
    ),
    citation=Citation(
        formula=(
            "Cones of 30 degrees and load introduction factor: J. K. Ramsey, NASA/TM-20250005284, "
            "equation F.27 and Table J.2; preload of a torque: torque / (nut factor * diameter), "
            "N. F. Knight and others, NASA 20080015659, equation 1"
        ),
        example=(
            "NASA/TM-20250005284, Appendix C and Table J.2: a 3/8 in bolt, preload 3,000 lb and "
            "load 2,500 lb: 4,761,678 lb/in, factor 0.2958, bolt 3,182.222 lb, joint 682.2219 lb"
        ),
        url="https://ntrs.nasa.gov/citations/20250005284",
    ),
    example={
        "bolt": {
            "diameter": 9.525,
            "modulus": 199.95,
            "area": 56.65,
            "proof": 586,
            "stiffness": 272.673,
        },
        "head": 13.81125,
        "nut": 14.605,
        "hole": 9.7409,
        "parts": [
            {"thickness": 10.668, "modulus": 73.0844},
            {"thickness": 1.27, "modulus": 73.0844},
            {"thickness": 38.1, "modulus": 199.948},
            {"thickness": 1.9812, "modulus": 200.6374},
        ],
        "load_from": 5.334,
        "load_to": 30.988,
        "preload": 13344.67,
        "load": 11120.55,
        "safety": 1.5,
    },
    compute=_bolted_joint,
)
