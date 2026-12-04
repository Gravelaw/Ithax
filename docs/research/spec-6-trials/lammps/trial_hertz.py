"""Spec 6 annex F trial: LAMMPS GRANULAR on Hertzian normal impact (known answer).

The script only writes LAMMPS input files, runs the `lmp` executable as a separate process
and reads the thermo lines from its log; the contact physics is LAMMPS's.

Install (outside the repository):
    apt-get install lammps                      # Ubuntu 24.04: 20240207+dfsg-1.1build3, /usr/bin/lmp
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install "lammps[mpi]==2025.7.22.4.0"
    # the wheel's lmp needs the mpich wheel's libmpi.so.12: LD_LIBRARY_PATH=$PWD/venv/lib
Run (from any folder):
    python trial_hertz.py /usr/bin/lmp <venv>/lib/python3.12/site-packages/lammps/lmp > output.txt

Cases, steel spheres of radius R = 1 mm, density 7800 kg/m^3, E = 200 GPa, nu = 0.3, with
pair_style granular, hertz/material, no tangential force:
  pair    two equal spheres, head-on, 1 m/s each (approach speed V = 2 m/s), no damping;
  wall    one sphere onto a flat wall (fix wall/gran) at V = 1 m/s, no damping;
  pair_e  as pair, with `damping coeff_restitution` and a target restitution of 0.8.
Known answer (Johnson, Contact Mechanics, 1985, section 11.4, eq. 11.23-11.24):
  delta_max = (15 m* V^2 / (16 E* R*^(1/2)))^(2/5)
  t_c = 2 (delta_max / V) * integral_0^1 dx / sqrt(1 - x^(5/2)) = (4/5) B(2/5, 1/2) delta_max / V
      ~= 2.9432 delta_max / V, which is t_c ~= 2.87 (m*^2 / (R* E*^2 V))^(1/5).
  m* = m1 m2 / (m1 + m2), R* = R1 R2 / (R1 + R2), 1/E* = (1-nu1^2)/E1 + (1-nu2^2)/E2;
  for the wall m* = m, R* = R, and the wall is given the sphere's material (fix arguments).
Contact start and end are the zero crossings of the surface gap, interpolated linearly
between steps of 1 ns.
"""

import math
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import command_args, exit_status, run_supervised, succeeded

R, RHO, E, NU = 1.0e-3, 7800.0, 2.0e11, 0.3
MODEL = "hertz/material {E} {eta} {nu} damping {damping} tangential linear_nohistory 0.0 0.0"

HEAD = """units si
atom_style sphere
atom_modify map array
boundary f f f
newton off
comm_modify vel yes
region box block -0.01 0.01 -0.01 0.01 -0.01 0.01
create_box 1 box
"""

TAIL = """fix 1 all nve/sphere
timestep 1e-9
thermo_style custom step time v_gap v_vrel
thermo_modify format float %.12e
thermo 1
run {steps}
"""


def model(damping: str, eta: float) -> str:
    return MODEL.format(E=E, eta=eta, nu=NU, damping=damping)


def pair_input(damping: str, eta: float) -> str:
    return (
        HEAD
        + f"""create_atoms 1 single {-(R + 1e-6)} 0 0
create_atoms 1 single {R + 1e-6} 0 0
set type 1 diameter {2 * R}
set type 1 density {RHO}
velocity all set 0 0 0
set atom 1 vx 1.0
set atom 2 vx -1.0
pair_style granular
pair_coeff * * {model(damping, eta)}
variable gap equal x[2]-x[1]-{2 * R}
variable vrel equal vx[1]-vx[2]
"""
        + TAIL.format(steps=8000)
    )


def wall_input() -> str:
    return (
        HEAD
        + f"""create_atoms 1 single {R + 1e-6} 0 0
set type 1 diameter {2 * R}
set type 1 density {RHO}
velocity all set -1.0 0 0
pair_style granular
pair_coeff * * {model("viscoelastic", 0.0)}
fix w all wall/gran granular {model("viscoelastic", 0.0)} xplane 0.0 NULL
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
    delta = -min(r[1] for r in rows)
    e = -rows[-1][2] / rows[0][2]
    return t_c, delta, e


def run(lmp: str, text: str) -> tuple[str, float]:
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "in.case").write_text(text)
        began = time.perf_counter()
        done = run_supervised(
            [lmp, "-in", "in.case", "-log", "log.lammps", "-screen", "none"],
            600.0,
            cwd=folder,
            check=False,  # exit: a failure is a finding, reported as FAILED and not parsed
        )
        seconds = time.perf_counter() - began
        log = Path(folder, "log.lammps").read_text() if Path(folder, "log.lammps").exists() else ""
        if not succeeded(done):
            error = [ln for ln in (log + done.stdout + done.stderr).splitlines() if "ERROR" in ln]
            return "FAILED: " + (error[0] if error else f"exit {exit_status(done)}"), seconds
        return log, seconds


def main() -> None:
    mass = 4.0 / 3.0 * math.pi * R**3 * RHO
    e_star = 1.0 / (2 * (1 - NU**2) / E)
    cases = {
        "pair": (pair_input("viscoelastic", 0.0), hertz(mass / 2, R / 2, e_star, 2.0), 1.0),
        "wall": (wall_input(), hertz(mass, R, e_star, 1.0), 1.0),
        "pair_e": (pair_input("coeff_restitution", 0.8), None, 0.8),
    }
    for lmp in command_args(1):
        version = run_supervised([lmp, "-h"], 60.0).stdout.splitlines()
        print(f"== {lmp}: {version[1] if len(version) > 1 else '?'}")
        for name, (text, known, e_known) in cases.items():
            log, seconds = run(lmp, text)
            if log.startswith("FAILED"):
                print(f"{name:7s} {log}")
                continue
            t_c, delta, e = measure(thermo(log))
            line = (
                f"{name:7s} t_c {t_c:.6e} s, delta_max {delta:.6e} m, e {e:.8f} (target {e_known})"
            )
            if known:
                line += (
                    f"; Hertz t_c {known[1]:.6e} s (rel {t_c / known[1] - 1:+.2e}),"
                    f" delta_max {known[0]:.6e} m (rel {delta / known[0] - 1:+.2e})"
                )
            print(line + f"; wall time {seconds:.2f} s")


if __name__ == "__main__":
    main()
