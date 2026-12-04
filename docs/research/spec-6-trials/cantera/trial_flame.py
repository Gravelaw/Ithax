"""Spec 6 annex H trial: Cantera adiabatic flame temperature of methane and air.

Cantera computes the equilibrium; the script only sets the inlet state and reads the result.

Install (outside the repository):
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install cantera==3.2.0
Run (from this folder):
    <venv>/bin/python -I trial_flame.py > output.txt

Case: methane and air (O2:N2 = 1:3.76 by mole) at 298.15 K and 1 atm, equivalence ratios
0.8, 1.0 and 1.2, held at constant enthalpy and pressure and brought to chemical
equilibrium (equilibrate("HP")) with the GRI-Mech 3.0 species set shipped as gri30.yaml.
Known answer: the stoichiometric equilibrium adiabatic flame temperature of air and methane
at 298.15 K and 1 atm, 2224.25 K (O. A. Marzouk, Engineering, Technology & Applied Science
Research 13(4), 2023, 11437-11444, doi:10.48084/etasr.6132; computed with NASA CEARUN and
GRI-Mech 3.0). It is a computed reference, not a measurement. The other two ratios are
printed for the shape of the curve only.
"""

import time

import cantera as ct

KNOWN_STOICH_K = 2224.25


def flame_temperature(phi: float) -> tuple[float, float]:
    gas = ct.Solution("gri30.yaml")
    gas.TP = 298.15, ct.one_atm
    gas.set_equivalence_ratio(phi, "CH4", "O2:1.0, N2:3.76")
    gas.equilibrate("HP")
    return gas.T, gas["CO"].X[0]


def main() -> None:
    print(f"cantera {ct.__version__}, mechanism gri30.yaml")
    for phi in (0.8, 1.0, 1.2):
        began = time.perf_counter()
        temperature, x_co = flame_temperature(phi)
        seconds = time.perf_counter() - began
        line = f"phi {phi:.1f}: T_ad {temperature:.1f} K, X_CO {x_co:.4e}, time {seconds:.3f} s"
        if phi == 1.0:
            line += f"; published {KNOWN_STOICH_K:.2f} K, difference {temperature - KNOWN_STOICH_K:+.1f} K"
        print(line)


if __name__ == "__main__":
    main()
