"""Spec 6 trial: fit a per-engine memory and time model and test it on another shape.

Reads the CSV rows of output_ccx_scaling.txt (cantilever, the calibration set) and
output_ccx_validate.txt (plate with a hole, the test set). For each equation solver fits
    peak memory (MB) = a * equations^b     and     CPU time (s) = c * equations^d
by least squares in log-log space on calibration runs with at least 10,000 equations
(smaller runs are dominated by the fixed cost of the program). Then predicts each test run
and prints predicted / measured; spec 6's acceptance row asks for memory within a factor
of two. CPU time (user + system) is fitted rather than wall time because the research
container was shared with other sessions (see the load column of the outputs). Also prints the exponents nested dissection predicts for 3D meshes (George 1973;
Lipton, Rose and Tarjan 1979): factor storage O(n^(4/3)), operations O(n^2).

Run (any Python 3.11+ with numpy, from this folder):
    python fit_estimator.py > output_fit.txt
"""

import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
MIN_EQ = 10_000


def rows(name: str) -> list[tuple[str, int, float, float]]:
    out = []
    for line in (HERE / name).read_text().splitlines():
        parts = line.split(",")
        if len(parts) == 9 and parts[1][0].isdigit():  # solver,size,nodes,neq,wall,cpu,rss,uy,load
            out.append((parts[0], int(parts[3]), float(parts[5]), float(parts[6])))
    return out


def fit(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    b, log_a = np.polyfit(np.log(x), np.log(y), 1)
    return float(np.exp(log_a)), float(b)


def main() -> None:
    cal, test = rows("output_ccx_scaling.txt"), rows("output_ccx_validate.txt")
    for solver in sorted({r[0] for r in cal}):
        c = [r for r in cal if r[0] == solver and r[1] >= MIN_EQ]
        neq = np.array([r[1] for r in c], float)
        a, b = fit(neq, np.array([r[3] for r in c]))
        ct, dt = fit(neq, np.array([r[2] for r in c]))
        print(
            f"{solver}: calibrated on {len(c)} cantilever runs, {int(neq.min())} to "
            f"{int(neq.max())} equations"
        )
        print(f"  memory_MB = {a:.4g} * n^{b:.3f};  cpu_s = {ct:.4g} * n^{dt:.3f}")
        for n, t, m in [(r[1], r[2], r[3]) for r in cal if r[0] == solver]:
            print(
                f"    cantilever n={n:>7}: memory {a * n**b:8.1f} / {m:8.1f} MB = "
                f"{a * n**b / m:5.2f}; time {ct * n**dt:7.2f} / {t:7.2f} s = {ct * n**dt / t:5.2f}"
            )
        for n, t, m in [(r[1], r[2], r[3]) for r in test if r[0] == solver]:
            pm, pt = a * n**b, ct * n**dt
            flag = "within 2x" if 0.5 <= pm / m <= 2 else "OUTSIDE 2x"
            print(
                f"    plate     n={n:>7}: memory {pm:8.1f} / {m:8.1f} MB = {pm / m:5.2f} "
                f"({flag}); time {pt:7.2f} / {t:7.2f} s = {pt / t:5.2f}"
            )
    print("nested dissection, 3D: factor storage exponent 4/3 = 1.333, operations exponent 2")
    openfoam()


def openfoam() -> None:
    """Cost per cell-iteration from the annex B trial's lid-driven cavity runs (OpenFOAM 14)."""
    path = HERE.parent / "openfoam" / "output.txt"
    if not path.exists():
        return
    text = path.read_text()
    runs = re.findall(
        r"cavity n=(\d+) foamRun\s+exit 0\s+wall\s+([\d.]+) s\s+peak RSS\s+([\d.]+) MB"
        r".*?cells (\d+), SIMPLE iterations (\d+)",
        text,
        re.S,
    )
    print("OpenFOAM 14 lid-driven cavity (from ../openfoam/output.txt):")
    for n, wall, rss, cells, its in runs:
        us = float(wall) / (int(cells) * int(its)) * 1e6
        print(
            f"  n={n}: cells {cells}, iterations {its}, wall {wall} s, peak {rss} MB -> "
            f"{us:.2f} us per cell-iteration"
        )


if __name__ == "__main__":
    main()
