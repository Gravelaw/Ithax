"""Spec 7 trial: ROSS (Apache-2.0) fluid-film journal bearing against the short-bearing solution.

Install (scratch venv, outside the repository; ROSS 3.2.0 needs Python >= 3.13):
    uv venv -p 3.13 venv && VIRTUAL_ENV=$PWD/venv uv pip install ross-rotordynamics==3.2.0
Run (from this folder):
    <venv>/bin/python -I trial_short_bearing.py > output.txt

Case: a full 360 deg plain journal bearing, D = 100 mm, L = 25 mm (L/D = 0.25), radial
clearance 50 um, ISO VG 32 at 40 degC (isothermal), 3000 rev/min, vertical load W.
ROSS's docstring says a pad of exactly 2 pi follows the short-bearing (Ocvirk)
approximation. Known answer (half-Sommerfeld short bearing, Hamrock, Schmid & Jacobson,
Fundamentals of Fluid Film Lubrication, 2nd ed., 2004, chapter 10, ISBN 978-0-8247-5371-9):
    W = mu U L^3 / (4 c^2) * eps / (1 - eps^2)^2 * sqrt(pi^2 (1 - eps^2) + 16 eps^2)
    tan(phi) = pi sqrt(1 - eps^2) / (4 eps),   U = omega R.
The script reads ROSS's equilibrium eccentricity ratio and attitude angle for W and
compares the load the closed form gives at ROSS's eccentricity.
"""

import math
import warnings

import ross
from ross.bearings.lubricants import lubricants_dict
from ross.bearings.plain_journal import PlainJournal
from ross.units import Q_

D, L, C, RPM = 0.100, 0.025, 50e-6, 3000.0


def short_bearing_load(mu: float, eps: float) -> float:
    u = RPM * 2 * math.pi / 60 * D / 2
    return (
        mu
        * u
        * L**3
        / (4 * C**2)
        * eps
        / (1 - eps**2) ** 2
        * math.sqrt(math.pi**2 * (1 - eps**2) + 16 * eps**2)
    )


def main() -> None:
    warnings.simplefilter("ignore")
    mu = lubricants_dict["ISOVG32"]["liquid_viscosity1"]
    print(f"ross {ross.__version__}, mu(40 degC) {mu:.6e} Pa s")
    for load in (500.0, 2000.0, 8000.0):
        b = PlainJournal(
            n=0,
            pad_axial_length=L,
            journal_diameter=D,
            radial_clearance=C,
            n_pads=1,
            pad_arc=Q_(360, "deg"),
            oil_supply_temperature=Q_(40, "degC"),
            speed=Q_([RPM], "RPM"),
            fys_load=-load,
            lubricant="ISOVG32",
            thermal_type=None,
            initial_position=(0.3, -0.3),
        )
        eps, att = b.equilibrium_pos
        w = short_bearing_load(mu, eps)
        phi = math.degrees(math.atan(math.pi * math.sqrt(1 - eps**2) / (4 * eps)))
        print(
            f"W {load:7.0f} N: ROSS eps {eps:.5f}, attitude {math.degrees(att):8.3f} deg; "
            f"closed form W(eps) {w:9.2f} N ({w / load - 1:+.2e}), phi(eps) {phi:.3f} deg"
        )


if __name__ == "__main__":
    main()
