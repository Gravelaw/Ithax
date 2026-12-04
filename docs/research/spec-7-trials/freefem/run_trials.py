"""Spec 7 trial: FreeFEM (LGPL, apt package freefem++) on two closed-form cases.

Install: apt-get install -y freefem++   (Ubuntu 24.04: 4.13+dfsg-1build5)
Run (from this folder): python3 -I run_trials.py > output.txt

1. Lubrication: Reynolds equation for an infinitely wide plane inclined slider
   (slider.edp). Known answer, load per unit width:
   W/B = 6 mu U L^2 / (ho^2 K^2) * (ln(1 + K) - 2 K / (2 + K)), K = h_in/h_out - 1
   (Hamrock, Schmid & Jacobson, Fundamentals of Fluid Film Lubrication, 2nd ed., 2004,
   chapter 8, ISBN 978-0-8247-5371-9).
2. Acoustics: Helmholtz eigenfrequencies of a rigid-walled 2D cavity (cavity.edp).
   Known answer: f = (c / 2) sqrt((m / Lx)^2 + (n / Ly)^2) (Kinsler et al., Fundamentals
   of Acoustics, 4th ed., 2000, section 9.3, ISBN 978-0-471-84789-2).
The scripts only state the problem in FreeFEM's own language; FreeFEM solves it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import run_supervised


def run(script: str) -> list[tuple[str, float]]:
    out = run_supervised(["FreeFem++", "-nw", "-v", "0", script], 600.0, check=True).stdout
    rows = [line.split() for line in out.splitlines() if line.startswith("RESULT")]
    return [(r[1], float(r[2])) for r in rows]


def slider() -> None:
    mu, u, length, ho, k = 0.05, 5.0, 0.1, 20e-6, 1.0
    exact = 6 * mu * u * length**2 / (ho**2 * k**2) * (math.log(1 + k) - 2 * k / (2 + k))
    got = dict(run("slider.edp"))["load_per_width_N_per_m"]
    print(
        f"slider: FreeFEM W/B {got:.6e} N/m, closed form {exact:.6e} N/m, "
        f"rel diff {got / exact - 1:+.2e}"
    )


def cavity() -> None:
    lx, ly, c = 1.0, 0.6, 343.0
    exact = sorted(c / 2 * math.hypot(m / lx, n / ly) for m in range(6) for n in range(6))
    got = [v for key, v in run("cavity.edp") if key == "f_Hz"]
    for i, f in enumerate(got):
        diff = "" if exact[i] == 0 else f", rel diff {f / exact[i] - 1:+.2e}"
        print(f"cavity mode {i}: FreeFEM {f:.4f} Hz, closed form {exact[i]:.4f} Hz{diff}")


if __name__ == "__main__":
    banner = run_supervised(["FreeFem++", "-nw"], 60.0, check=False)  # exit: no script, exits 1
    print(banner.stdout.splitlines()[0])
    slider()
    cavity()
