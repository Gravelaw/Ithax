"""Spec 6 annex E trial: pycalphad on the iron-carbon benchmark with openly licensed databases.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install pycalphad==0.12.0
Databases (each downloaded into its own empty folder; SHA-256 in the research note):
    Naraghi, Selleby, Agren 2014, supplementary data (CC BY 4.0):
        https://ars.els-cdn.com/content/image/1-s2.0-S0364591614000285-mmc1.zip -> Fe-C.TDB
    MatCalc open steel database mc_fe 2.062 (ODbL 1.0 / DbCL 1.0):
        https://www.matcalc.at/images/stories/Download/Database/mc_fe_v2062.tdb
    cfe_broshe.tdb, shipped in the pycalphad 0.12.0 wheel (pycalphad/tests/databases/).
Run (from this folder):
    <venv>/bin/python trial_fe_c.py NARAGHI_TDB MCFE_TDB BROSHE_TDB > output.txt

The script only calls pycalphad's equilibrium() and reads phase fractions and compositions.
An invariant temperature is found by scanning temperature at an overall composition inside
the three-phase tie line: the higher-temperature phase (austenite for the eutectoid, liquid
for the eutectic) is present above the invariant and absent below it. The scan is coarse
(2 K) and then fine (0.01 K) over the bracketing interval.

Known answers (Fe-Fe3C metastable unless noted):
- eutectoid 1000.8 +/- 0.4 K, measured by Smith and Darken, as cited by Naraghi et al. 2014
  (Calphad 46, 148-158, doi:10.1016/j.calphad.2014.03.004), who calculate 1001 K and give
  Gustafson 1985 as 1000 K;
- Hallstedt's dataset FeC-10Hal header: eutectoid 999.78 K (85Gus), eutectic 1421.51 K (85Gus);
- textbook values 727 C (1000.15 K), 0.76 to 0.80 wt% C eutectoid; 1147 C (1420.15 K),
  4.30 wt% C eutectic; 2.14 wt% C maximum in austenite; 0.022 wt% C in ferrite.
"""

import sys
import time
import warnings
from pathlib import Path

import numpy as np
from pycalphad import Database, equilibrium
from pycalphad import variables as v

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from matcalc_dialect import plain_tdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import path_args

M_C, M_FE = 12.011, 55.845


def x_of_w(w: float) -> float:
    n_c, n_fe = w / M_C, (100 - w) / M_FE
    return n_c / (n_c + n_fe)


def w_of_x(x: float) -> float:
    return 100 * x * M_C / (x * M_C + (1 - x) * M_FE)


def state(
    db: Database, phases: list[str], x: float, temps: "np.ndarray | list[float]"
) -> tuple[np.ndarray, np.ndarray]:
    eq = equilibrium(db, ["FE", "C", "VA"], phases, {v.X("C"): x, v.T: temps, v.P: 101325, v.N: 1})
    ph = eq.Phase.values[0, 0, :, 0, :]
    xc = eq.X.sel(component="C").values[0, 0, :, 0, :]
    return ph, xc


def present(ph_row: np.ndarray, name: str) -> bool:
    return name in [str(p) for p in ph_row]


def invariant(
    db: Database, phases: list[str], w: float, hot: str, t_lo: float, t_hi: float
) -> tuple[float, dict[str, float]]:
    x = x_of_w(w)
    for step in (2.0, 0.01):
        temps = np.arange(t_lo, t_hi + step / 2, step)
        ph, _ = state(db, phases, x, temps)
        flags = [present(row, hot) for row in ph]
        i = flags.index(True)
        t_lo, t_hi = temps[i - 1], temps[i]
    ph, xc = state(db, phases, x, [t_hi])
    comps = {str(p): w_of_x(c) for p, c in zip(ph[0], xc[0], strict=True) if str(p)}
    return float(t_hi), comps


def report(label: str, db: Database, carbide: str) -> None:
    liquid = "LIQUID" if "LIQUID" in db.phases else "GLASS_LIQ"
    base = [liquid, "FCC_A1", "BCC_A2", carbide]
    cases = (
        ("eutectoid", 0.40, "FCC_A1", 900.0, 1100.0),
        ("eutectic", 3.50, liquid, 1350.0, 1500.0),
    )
    for name, w, hot, t_lo, t_hi in cases:
        try:
            t, c = invariant(db, base, w, hot, t_lo, t_hi)
        except ValueError:
            print(f"  {label} {name} ({carbide}): {hot} not found between {t_lo} and {t_hi} K")
            continue
        print(
            f"  {label} {name} ({carbide}): T {t:.2f} K = {t - 273.15:.2f} C;"
            f" just above: " + ", ".join(f"{k} {val:.3f} wt% C" for k, val in c.items())
        )


def main() -> None:
    import pycalphad

    print(f"pycalphad {pycalphad.__version__}, numpy {np.__version__}")
    print(
        "overall 0.40 wt% C for eutectoids, 3.50 wt% C for eutectics; 'just above' is"
        " the equilibrium 0.01 K above the invariant"
    )
    naraghi, mcfe, broshe = (str(p) for p in path_args(1)[:3])
    for how, arg in (("path", mcfe), ("latin-1 text", None)):
        try:
            if arg:
                Database(arg)
            else:
                with open(mcfe, encoding="latin-1") as fh:
                    Database(fh.read())
        except Exception as exc:  # report the first line of pycalphad's own error
            first = str(exc).strip().splitlines()[0]
            print(f"mc_fe 2.062 as published, given as {how}: {type(exc).__name__}: {first}")
    with open(naraghi, encoding="latin-1") as fh:
        text = fh.read()
    dbs = {"Naraghi 2014 (CC BY 4.0), file as published": Database(text)}
    # Third-generation description: Thermo-Calc reads p = 0.37 as the Chen-Sundman/Xiong
    # magnetic model; pycalphad selects that model only when the AFM factor is 0.
    xiong = text.replace("BCC_A2 MAGNETIC  -1.0    0.37", "BCC_A2 MAGNETIC  0    0.37")
    assert xiong != text
    dbs["Naraghi 2014, BCC magnetic term read as Xiong model (AFM factor 0)"] = Database(xiong)
    dbs["MatCalc mc_fe 2.062 (ODbL)"] = Database(
        plain_tdb(mcfe, {"LIQUID", "FCC_A1", "BCC_A2", "CEMENTITE", "GRAPHITE"}, {"FE", "C"})
    )
    dbs["cfe_broshe (pycalphad tests)"] = Database(broshe)
    for name, db in dbs.items():
        start = time.time()
        print(name)
        carbide = "CEMENTITE" if "CEMENTITE" in db.phases else "CEMENTITE_D011"
        report("metastable", db, carbide)
        report("stable", db, "GRAPHITE")
        print(f"  time {time.time() - start:.1f} s")


if __name__ == "__main__":
    warnings.simplefilter("ignore", UserWarning)
    main()
