"""Spec 6 coupling trial: two preCICE participants as separate processes.

The driver writes precice-config.xml, starts two copies of this script as
participants (`Source` and `Target`), waits for both, and checks the data
`Target` received against the known answer.

- `Source` owns a 6 x 3 grid of vertices on [0, 1] x [0, 0.2] and, in time
  window n (n = 1, 2, 3), writes the linear field T = n (2x + 3y + 1).
- `Target` owns 5 vertices inside the same rectangle and reads T through
  (a) a radial-basis-function mapping with thin-plate splines and the default
  separate linear polynomial, which reproduces a linear field exactly
  (preCICE documentation, "Mapping configuration"), and (b) a nearest-neighbour
  mapping, whose answer is the value at the nearest Source vertex.
- Coupling scheme serial-explicit, Source first, time-window size 1.

Nothing here solves a physical problem: the participants only write and read
data, which is all an Ithax adapter would do with preCICE itself; the physics
runs in the coupled engines (OpenFOAM, CalculiX) through their own adapters.

Install (Ubuntu 24.04, as root):
  curl -LO https://github.com/precice/precice/releases/download/v3.5.0/libprecice3_3.5.0_noble.deb
  (sha256 b813f6e0cdb9ae940734ad09802b5bdec615f0b139fca451ca53d742a6c24872)
  apt-get install ./libprecice3_3.5.0_noble.deb
  python3 -m venv venv && venv/bin/pip install pyprecice==3.5.0
Run: venv/bin/python trial_precice.py /path/to/scratch/dir > output.txt

The participants run under docs/research/trial_children.py: a deadline of 120 s, and both
stopped and reaped if one fails, the deadline passes, or the driver gets SIGTERM or SIGINT.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import Child, exit_status, path_arg, supervise, text_arg

CONFIG = """<?xml version="1.0" encoding="UTF-8" ?>
<precice-configuration>
  <log><sink type="stream" output="stdout" filter="%Severity% > info" enabled="true" /></log>
  <data:scalar name="T" />
  <mesh name="Source-Mesh" dimensions="2"><use-data name="T" /></mesh>
  <mesh name="TargetRBF-Mesh" dimensions="2"><use-data name="T" /></mesh>
  <mesh name="TargetNN-Mesh" dimensions="2"><use-data name="T" /></mesh>
  <participant name="Source">
    <provide-mesh name="Source-Mesh" />
    <write-data name="T" mesh="Source-Mesh" />
  </participant>
  <participant name="Target">
    <receive-mesh name="Source-Mesh" from="Source" />
    <provide-mesh name="TargetRBF-Mesh" />
    <provide-mesh name="TargetNN-Mesh" />
    <read-data name="T" mesh="TargetRBF-Mesh" />
    <read-data name="T" mesh="TargetNN-Mesh" />
    <mapping:rbf direction="read" from="Source-Mesh" to="TargetRBF-Mesh" constraint="consistent">
      <basis-function:thin-plate-splines />
    </mapping:rbf>
    <mapping:nearest-neighbor direction="read" from="Source-Mesh" to="TargetNN-Mesh" constraint="consistent" />
  </participant>
  <m2n:sockets acceptor="Source" connector="Target" exchange-directory="{exchange}" />
  <coupling-scheme:serial-explicit>
    <participants first="Source" second="Target" />
    <max-time-windows value="3" />
    <time-window-size value="1.0" />
    <exchange data="T" mesh="Source-Mesh" from="Source" to="Target" />
  </coupling-scheme:serial-explicit>
</precice-configuration>
"""

SOURCE_PTS = [(i / 5, j / 10) for j in range(3) for i in range(6)]
TARGET_PTS = [(0.13, 0.04), (0.37, 0.17), (0.52, 0.1), (0.71, 0.02), (0.94, 0.15)]


def field(x: float, y: float, n: int) -> float:
    return n * (2 * x + 3 * y + 1)


def source(cfg: str) -> None:
    import numpy as np
    import precice

    p = precice.Participant("Source", cfg, 0, 1)
    ids = p.set_mesh_vertices("Source-Mesh", np.array(SOURCE_PTS))
    p.initialize()
    n = 0
    while p.is_coupling_ongoing():
        n += 1
        dt = p.get_max_time_step_size()
        p.write_data("Source-Mesh", "T", ids, np.array([field(x, y, n) for x, y in SOURCE_PTS]))
        p.advance(dt)
    p.finalize()


def target(cfg: str) -> None:
    import numpy as np
    import precice

    p = precice.Participant("Target", cfg, 0, 1)
    pts = np.array(TARGET_PTS)
    ids_rbf = p.set_mesh_vertices("TargetRBF-Mesh", pts)
    ids_nn = p.set_mesh_vertices("TargetNN-Mesh", pts)
    p.initialize()
    n = 0
    while p.is_coupling_ongoing():
        n += 1
        dt = p.get_max_time_step_size()
        # Serial-explicit, Source first: the value at the end of window n is already
        # received when Target starts window n.
        rbf = p.read_data("TargetRBF-Mesh", "T", ids_rbf, dt)
        nn = p.read_data("TargetNN-Mesh", "T", ids_nn, dt)
        print(
            "WINDOW", n, " ".join(f"{v:.15g}" for v in rbf), "|", " ".join(f"{v:.15g}" for v in nn)
        )
        p.advance(dt)
    p.finalize()


def nearest_source(x: float, y: float) -> tuple[float, float]:
    return min(SOURCE_PTS, key=lambda s: (s[0] - x) ** 2 + (s[1] - y) ** 2)


def driver(root: Path) -> None:
    import precice

    root.mkdir(parents=True, exist_ok=True)
    cfg = root / "precice-config.xml"
    cfg.write_text(CONFIG.format(exchange=root))
    print(
        f"pyprecice {precice.__version__}; library {precice.get_version_information().decode().split(';')[0]}"
    )
    t0 = time.perf_counter()
    outcomes = supervise(
        [
            Child([sys.executable, __file__, name, str(cfg)], cwd=root, log=root / f"log.{name}")
            for name in ("Source", "Target")
        ],
        deadline_s=120.0,
    )
    usage = {
        name: (exit_status(o), o.maxrss_mb)
        for name, o in zip(("Source", "Target"), outcomes, strict=True)
    }
    wall = time.perf_counter() - t0
    for name, (code, rss) in usage.items():
        print(f"  {name}: exit {code}, peak RSS {rss:.1f} MB")
    print(f"  wall time for the coupled run: {wall:.2f} s")
    windows = [
        line for line in (root / "log.Target").read_text().splitlines() if line.startswith("WINDOW")
    ]
    worst_rbf = worst_nn = 0.0
    for line in windows:
        head, nn_part = line.split("|")
        parts = head.split()
        n = int(parts[1])
        rbf = [float(v) for v in parts[2:]]
        nn = [float(v) for v in nn_part.split()]
        exp_rbf = [field(x, y, n) for x, y in TARGET_PTS]
        exp_nn = [field(*nearest_source(x, y), n) for x, y in TARGET_PTS]
        e_rbf = max(abs(a - b) for a, b in zip(rbf, exp_rbf, strict=False))
        e_nn = max(abs(a - b) for a, b in zip(nn, exp_nn, strict=False))
        worst_rbf, worst_nn = max(worst_rbf, e_rbf), max(worst_nn, e_nn)
        print(f"  window {n}: RBF read {[f'{v:.6f}' for v in rbf]}")
        print(f"            exact    {[f'{v:.6f}' for v in exp_rbf]}  max abs error {e_rbf:.2e}")
        print(
            f"            nearest-neighbour max abs error against nearest Source value {e_nn:.2e}"
        )
    print(
        f"  windows read: {len(windows)}; worst RBF error {worst_rbf:.2e}; worst NN error {worst_nn:.2e}"
    )


if __name__ == "__main__":
    if text_arg(1) == "Source":
        source(str(path_arg(2)))
    elif text_arg(1) == "Target":
        target(str(path_arg(2)))
    else:
        driver(path_arg(1))
