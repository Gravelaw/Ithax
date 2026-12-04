"""Spec 7 trial: kawin (KWN precipitation) on its own Al-Zr example.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install kawin==0.5.0
Run (from any folder):
    <venv>/bin/python trial_alzr.py > output.txt

The case is kawin's example 01_Binary_Precipitation.ipynb (read 2026-12-03 from
raw.githubusercontent.com/materialsgenomefoundation/kawin/main/examples/): Al3Zr in fcc Al,
x0 = 0.4 at.% Zr, 450 C, gamma 0.1 J/m2, a = 0.405 nm, nucleation on dislocations
(1e15 m-2), D = 0.0768 exp(-242000/RT) m2/s, 500 h. The notebook uses 'AlScZr.tdb', which
is not in the wheel; this trial uses ALZR_TDB from kawin.tests.databases (Wang, Jin, Zhao
2001 with SGTE unaries), which the wheel ships.

Known answer used: at long times the precipitate volume fraction approaches the equilibrium
fraction, computed independently here with pycalphad (lever rule on the equilibrium phase
amounts at the same temperature and composition; molar volumes are equal in this set-up,
so the phase fraction equals the volume fraction).
"""

import time

import numpy as np
from kawin.precipitation import MatrixParameters, PrecipitateModel, PrecipitateParameters
from kawin.tests.databases import ALZR_TDB
from kawin.thermo import BinaryThermodynamics
from pycalphad import Database, equilibrium
from pycalphad import variables as v

T = 723.15
X0 = 4e-3


def kwn() -> PrecipitateModel:
    therm = BinaryThermodynamics(
        Database(ALZR_TDB), elements=["AL", "ZR"], phases=["FCC_A1", "AL3ZR"]
    )
    therm.setGuessComposition(0.24)
    therm.setDiffusivity(lambda temp: 0.0768 * np.exp(-242000 / (8.314 * temp)), "FCC_A1")
    a = 0.405e-9
    matrix = MatrixParameters(solutes=["ZR"])
    matrix.initComposition = X0
    matrix.volume.setVolume(a**3, "VA", 4)
    matrix.nucleationSites.setDislocationDensity(1e15)
    precipitate = PrecipitateParameters("AL3ZR")
    precipitate.gamma = 0.1
    precipitate.volume.setVolume(a**3, "VA", 4)
    precipitate.nucleation.setNucleationType("dislocations")
    model = PrecipitateModel(matrix, precipitate, thermodynamics=therm, temperature=T)
    model.solve(500 * 3600, verbose=False)
    return model


def equilibrium_fraction() -> float:
    eq = equilibrium(
        Database(ALZR_TDB),
        ["AL", "ZR", "VA"],
        ["FCC_A1", "AL3ZR"],
        {v.X("ZR"): X0, v.T: T, v.P: 101325, v.N: 1},
    )
    names = [str(p) for p in eq.Phase.values.squeeze()]
    amounts = eq.NP.values.squeeze()
    return float(sum(a for n, a in zip(names, amounts, strict=True) if n == "AL3ZR"))


def main() -> None:
    from importlib.metadata import version

    import pycalphad

    print(f"kawin {version('kawin')}, pycalphad {pycalphad.__version__}, numpy {np.__version__}")
    start = time.time()
    model = kwn()
    print(f"KWN solve, 500 h at {T} K: {time.time() - start:.1f} s")
    data = model.data
    for hours in (1, 10, 100, 500):
        i = int(np.argmin(np.abs(data.time - hours * 3600)))
        print(
            f"  t {data.time[i] / 3600:8.2f} h: volume fraction {data.volFrac[i, 0]:.5f},"
            f" number density {data.precipitateDensity[i, 0]:.3e} /m3,"
            f" mean radius {data.Ravg[i, 0] * 1e9:.3f} nm"
        )
    print(f"pycalphad equilibrium AL3ZR phase fraction: {equilibrium_fraction():.5f}")


if __name__ == "__main__":
    main()
