"""Spec 6 annex F trial: LIGGGHTS-PUBLIC on Hertzian normal impact (known answer).

The same cases as ../lammps/trial_hertz.py, written in LIGGGHTS's input language. The script
only writes the input file, runs `liggghts` as a separate process and reads its log.

Install (outside the repository):
    apt-get install liggghts       # Ubuntu 24.04: 3.8.0+repack1-9.1build2, /usr/bin/liggghts
Run (from any folder):
    python trial_hertz.py /usr/bin/liggghts > output.txt

Steel spheres, R = 1 mm, density 7800 kg/m^3, E = 200 GPa, nu = 0.3, pair_style gran model
hertz, tangential no_history, friction 0. LIGGGHTS sets the normal damping from the
coefficient of restitution; `hard_particles yes` is needed for E > 1 GPa in SI units.
  pair    two equal spheres head-on, 1 m/s each, restitution 1 (no damping);
  wall    one sphere onto a plane wall (fix wall/gran, same material) at 1 m/s, restitution 1;
  pair_e  as pair, restitution 0.8.
Known answer: Hertz (Johnson, Contact Mechanics, 1985, section 11.4), as in the LAMMPS trial.
"""

import math
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import command_arg, run_supervised, succeeded

R, RHO, E, NU = 1.0e-3, 7800.0, 2.0e11, 0.3

HEAD = """atom_style granular
atom_modify map array
boundary f f f
newton off
communicate single vel yes
units si
hard_particles yes
region reg block -0.01 0.01 -0.01 0.01 -0.01 0.01 units box
create_box 1 reg
neighbor 0.0005 bin
neigh_modify delay 0
fix m1 all property/global youngsModulus peratomtype {E}
fix m2 all property/global poissonsRatio peratomtype {NU}
fix m3 all property/global coefficientRestitution peratomtypepair 1 {e}
fix m4 all property/global coefficientFriction peratomtypepair 1 0.0
pair_style gran model hertz tangential no_history
pair_coeff * *
timestep 1e-9
"""

TAIL = """fix integr all nve/sphere
thermo_style custom step time v_gap v_vrel
thermo_modify format float %.12e
thermo 1
run {steps}
"""


def pair_input(e: float) -> str:
    return (
        HEAD.format(E=E, NU=NU, e=e)
        + f"""create_atoms 1 single {-(R + 1e-6)} 0 0 units box
create_atoms 1 single {R + 1e-6} 0 0 units box
set atom 1 diameter {2 * R} density {RHO} vx 1.0
set atom 2 diameter {2 * R} density {RHO} vx -1.0
variable gap equal x[2]-x[1]-{2 * R}
variable vrel equal vx[1]-vx[2]
"""
        + TAIL.format(steps=8000)
    )


def wall_input() -> str:
    return (
        HEAD.format(E=E, NU=NU, e=1.0)
        + f"""create_atoms 1 single {R + 1e-6} 0 0 units box
set atom 1 diameter {2 * R} density {RHO} vx -1.0
fix wall all wall/gran model hertz tangential no_history primitive type 1 xplane 0.0
variable gap equal x[1]-{R}
variable vrel equal -vx[1]
"""
        + TAIL.format(steps=10000)
    )


def hertz(m_eff: float, r_eff: float, e_eff: float, v: float) -> tuple[float, float]:
    delta = (15 * m_eff * v**2 / (16 * e_eff * math.sqrt(r_eff))) ** 0.4
    beta = math.gamma(0.4) * math.gamma(0.5) / math.gamma(0.9)
    return delta, 0.8 * beta * delta / v


def thermo(log: str) -> list[tuple[float, float, float]]:
    rows = []
    for line in log.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0].isdigit():
            rows.append((float(parts[1]), float(parts[2]), float(parts[3])))
    return rows


def crossing(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] + (b[0] - a[0]) * a[1] / (a[1] - b[1])


def measure(rows: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    start = next(i for i in range(1, len(rows)) if rows[i][1] < 0 <= rows[i - 1][1])
    end = next(i for i in range(start, len(rows)) if rows[i][1] >= 0 > rows[i - 1][1])
    t_c = crossing(rows[end - 1], rows[end]) - crossing(rows[start - 1], rows[start])
    return t_c, -min(r[1] for r in rows), -rows[-1][2] / rows[0][2]


def run(exe: str, text: str) -> tuple[str, float]:
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "in.case").write_text(text)
        began = time.perf_counter()
        done = run_supervised(
            [exe, "-in", "in.case", "-log", "log.liggghts", "-screen", "none"],
            600.0,
            cwd=folder,
            check=False,  # exit: a failure is a finding, reported as FAILED and not parsed
        )
        seconds = time.perf_counter() - began
        log = Path(folder, "log.liggghts").read_text()
        if not succeeded(done):
            return "FAILED: " + next((ln for ln in log.splitlines() if "ERROR" in ln), "?"), seconds
        return log, seconds


def main() -> None:
    exe = command_arg(1)
    mass = 4.0 / 3.0 * math.pi * R**3 * RHO
    e_star = 1.0 / (2 * (1 - NU**2) / E)
    cases = {
        "pair": (pair_input(1.0), hertz(mass / 2, R / 2, e_star, 2.0), 1.0),
        "wall": (wall_input(), hertz(mass, R, e_star, 1.0), 1.0),
        "pair_e": (pair_input(0.8), None, 0.8),
    }
    for name, (text, known, e_known) in cases.items():
        log, seconds = run(exe, text)
        if name == "pair":
            print("== " + exe + ": " + next(ln for ln in log.splitlines() if "LIGGGHTS" in ln))
        if log.startswith("FAILED"):
            print(f"{name:7s} {log}")
            continue
        t_c, delta, e = measure(thermo(log))
        line = f"{name:7s} t_c {t_c:.6e} s, delta_max {delta:.6e} m, e {e:.8f} (target {e_known})"
        if known:
            line += (
                f"; Hertz t_c {known[1]:.6e} s (rel {t_c / known[1] - 1:+.2e}),"
                f" delta_max {known[0]:.6e} m (rel {delta / known[0] - 1:+.2e})"
            )
        print(line + f"; wall time {seconds:.2f} s")


if __name__ == "__main__":
    main()
