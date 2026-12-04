"""Spec 6 annex F trial: Yade (Hertz-Mindlin) on Hertzian normal impact (known answer).

Yade runs this file in its own Python interpreter as a separate process; the script only
builds the scene, steps it and reads positions and velocities. The contact law is Yade's
Ip2_FrictMat_FrictMat_MindlinPhys + Law2_ScGeom_MindlinPhys_Mindlin.

Install (outside the repository; Yade is not in Ubuntu 24.04's archive, so from the Yade
project's own repository):
    curl -o yadedev_pub.gpg http://www.yade-dem.org/packages/yadedev_pub.gpg
    # SHA-256 b1d86445787a74c312efce0c41c1a1a73a5a921b66e78cdc0625c56367390b9b,
    # key 94FA0D2E9733510A562268C41A6CA1E5AA915EEB
    gpg --dearmor < yadedev_pub.gpg > /etc/apt/keyrings/yade.gpg
    echo "deb [signed-by=/etc/apt/keyrings/yade.gpg] http://www.yade-dem.org/packages/ noble main" \
      > /etc/apt/sources.list.d/yade.list
    apt-get update && apt-get install yadedaily   # 20261105-9673~0a44ad3~noble1-1
Run (from this folder):
    yadedaily -n -x trial_hertz.py > output.txt

Cases as ../lammps/trial_hertz.py: steel spheres, R = 1 mm, density 7800 kg/m^3,
E = 200 GPa, nu = 0.3, friction 0, no gravity, time step 1 ns.
  pair    two spheres head-on, 1 m/s each, no damping;
  pair_e  as pair, normal restitution en = 0.8 (Mindlin damping from en).
Known answer: Hertz (Johnson, Contact Mechanics, 1985, section 11.4):
  delta_max = (15 m* V^2 / (16 E* R*^(1/2)))^(2/5),  t_c = (4/5) B(2/5, 1/2) delta_max / V.
"""

import math
import time

from yade import O, config, utils  # type: ignore[import-not-found]
from yade.wrapper import (  # type: ignore[import-not-found]
    Bo1_Sphere_Aabb,
    ForceResetter,
    FrictMat,
    Ig2_Sphere_Sphere_ScGeom,
    InsertionSortCollider,
    InteractionLoop,
    Ip2_FrictMat_FrictMat_MindlinPhys,
    Law2_ScGeom_MindlinPhys_Mindlin,
    MatchMaker,
    NewtonIntegrator,
)

R, RHO, E, NU = 1.0e-3, 7800.0, 2.0e11, 0.3


def hertz(m_eff, r_eff, e_eff, v):
    delta = (15 * m_eff * v**2 / (16 * e_eff * math.sqrt(r_eff))) ** 0.4
    beta = math.gamma(0.4) * math.gamma(0.5) / math.gamma(0.9)
    return delta, 0.8 * beta * delta / v


def run(en):
    O.reset()
    mat = O.materials.append(FrictMat(young=E, poisson=NU, density=RHO, frictionAngle=0.0))
    a = O.bodies.append(utils.sphere((-(R + 1e-6), 0, 0), R, material=mat))
    b = O.bodies.append(utils.sphere((R + 1e-6, 0, 0), R, material=mat))
    O.bodies[a].state.vel = (1.0, 0, 0)
    O.bodies[b].state.vel = (-1.0, 0, 0)
    physics = Ip2_FrictMat_FrictMat_MindlinPhys()
    if en is not None:
        physics.en = MatchMaker(algo="val", val=en)
    O.engines = [
        ForceResetter(),
        InsertionSortCollider([Bo1_Sphere_Aabb()]),
        InteractionLoop(
            [Ig2_Sphere_Sphere_ScGeom()], [physics], [Law2_ScGeom_MindlinPhys_Mindlin()]
        ),
        NewtonIntegrator(damping=0.0, gravity=(0, 0, 0)),
    ]
    O.dt = 1e-9
    rows = []
    began = time.perf_counter()
    for _ in range(8000):
        O.step()
        pa, pb = O.bodies[a].state.pos[0], O.bodies[b].state.pos[0]
        va, vb = O.bodies[a].state.vel[0], O.bodies[b].state.vel[0]
        rows.append((O.time, pb - pa - 2 * R, va - vb))
    return rows, time.perf_counter() - began


def crossing(p, q):
    return p[0] + (q[0] - p[0]) * p[1] / (p[1] - q[1])


def measure(rows):
    start = next(i for i in range(1, len(rows)) if rows[i][1] < 0 <= rows[i - 1][1])
    end = next(i for i in range(start, len(rows)) if rows[i][1] >= 0 > rows[i - 1][1])
    t_c = crossing(rows[end - 1], rows[end]) - crossing(rows[start - 1], rows[start])
    return t_c, -min(r[1] for r in rows), -rows[-1][2] / 2.0


def main() -> None:
    mass = 4.0 / 3.0 * math.pi * R**3 * RHO
    known = hertz(mass / 2, R / 2, 1.0 / (2 * (1 - NU**2) / E), 2.0)
    print(f"Yade {getattr(config, 'version', '?')}")
    for name, en in (("pair", None), ("pair_e", 0.8)):
        rows, seconds = run(en)
        t_c, delta, e = measure(rows)
        line = f"{name:7s} t_c {t_c:.6e} s, delta_max {delta:.6e} m, e {e:.8f} (target {en or 1.0})"
        if en is None:
            line += (
                f"; Hertz t_c {known[1]:.6e} s (rel {t_c / known[1] - 1:+.2e}),"
                f" delta_max {known[0]:.6e} m (rel {delta / known[0] - 1:+.2e})"
            )
        print(line + f"; time {seconds:.2f} s")


if __name__ == "__main__":
    main()
