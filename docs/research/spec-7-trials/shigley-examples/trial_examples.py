"""Spec 7 trial: closed-form machine element formulas against Shigley worked examples.

No engine: this checks that the published worked examples a calculator would be tested
against can be reproduced from the book's own equations and tabulated inputs.
Run: python3 -I trial_examples.py > output.txt   (standard library only)

Book: Budynas & Nisbett, Shigley's Mechanical Engineering Design, 8th ed. (2008,
ISBN 978-0-07-312193-2); example numbers are the same in the 10th ed. (2015,
ISBN 978-0-07-339820-4) for 10-1 and 11-1 as seen in course copies; other editions to check.
Inputs and printed answers were read from copies of the examples found on 2026-12-03
(see docs/research/spec-7-machine-elements.md, Sources).
"""

import math


def report(name: str, got: float, printed: float, unit: str) -> None:
    print(
        f"{name}: computed {got:.5g} {unit}, printed {printed:g} {unit}, "
        f"rel diff {got / printed - 1:+.2e}"
    )


def ex_8_2() -> None:
    """Member stiffness, conical frusta (eq. 8-22) and Wileman fit (eq. 8-23)."""
    e, d, grip = 30e6, 0.5, 0.5 + 0.5 + 0.095
    km = (
        0.5774
        * math.pi
        * e
        * d
        / (2 * math.log(5 * (0.5774 * grip + 0.5 * d) / (0.5774 * grip + 2.5 * d)))
    )
    report("Ex 8-2 km frusta", km / 1e6, 15.97, "Mlbf/in")
    km2 = e * d * 0.78715 * math.exp(0.62873 * d / grip)
    report("Ex 8-2 km Wileman", km2 / 1e6, 15.73, "Mlbf/in")


def ex_8_4() -> None:
    """Bolt and member stiffness and joint constant C."""
    ad, at, e, ld, lt = math.pi * 0.625**2 / 4, 0.226, 30.0, 0.75, 0.75
    kb = ad * at * e / (ad * lt + at * ld)
    report("Ex 8-4 kb", kb, 5.21, "Mlbf/in")
    em, d, grip = 14.0, 0.625, 1.5
    km = (
        0.5774
        * math.pi
        * em
        * d
        / (2 * math.log(5 * (0.5774 * grip + 0.5 * d) / (0.5774 * grip + 2.5 * d)))
    )
    report("Ex 8-4 km", km, 8.95, "Mlbf/in")
    report("Ex 8-4 C", kb / (kb + km), 0.368, "-")


def ex_10_1() -> None:
    """Helical compression spring, music wire, squared ends, 12.5 total coils."""
    d, od, nt, g = 0.037, 0.4375, 12.5, 11.85e6
    dm = od - d
    c = dm / d
    kb = (4 * c + 2) / (4 * c - 3)
    sut = 201 / d**0.145
    ssy = 0.45 * sut
    fy = math.pi * d**3 * ssy * 1e3 / (8 * kb * dm)
    k = d**4 * g / (8 * dm**3 * (nt - 2))
    report("Ex 10-1 Sut", sut, 324, "kpsi")
    report("Ex 10-1 Fy", fy, 6.44, "lbf")
    report("Ex 10-1 k", k, 4.12, "lbf/in")


def ex_11_1() -> None:
    """Catalogue rating C10 for 5000 h at 1725 rev/min, 400 lbf, ball bearing (a = 3)."""
    c10 = 400 * (5000 * 1725 * 60 / 1e6) ** (1 / 3)
    report("Ex 11-1 C10", c10, 3211, "lbf")


def ex_14_1() -> None:
    """Lewis bending with Barth velocity factor; P = 8, N = 16, F = 1.5 in, 1200 rev/min."""
    v = math.pi * (16 / 8) * 1200 / 12
    kv = (1200 + v) / 1200
    wt = 1.5 * 0.296 * 10_000 / (kv * 8)
    report("Ex 14-1 V", v, 628, "ft/min")
    report("Ex 14-1 Wt", wt, 365, "lbf")
    report("Ex 14-1 hp", wt * v / 33_000, 6.95, "hp")


if __name__ == "__main__":
    for f in (ex_8_2, ex_8_4, ex_10_1, ex_11_1, ex_14_1):
        f()
