"""Spec 6 annex B smoke test: OpenFOAM 14's conjugate heat transfer tutorial
multiRegion/CHT/coolingCylinder2D (fluid and solid regions, foamMultiRun), shortened to
endTime 2 s. No known answer: it shows only that the multi-region executor runs from the
Ubuntu package. Install as in trial_openfoam.py. Every process runs under
docs/research/trial_children.py (review of #303).

Run: python3 trial_cht_smoke.py /path/to/scratch/dir > output_cht.txt
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from foamcase import foam_env
from trial_children import run_supervised

TUTORIAL = Path("/opt/openfoam14/tutorials/multiRegion/CHT/coolingCylinder2D")


def main() -> None:
    work = Path(sys.argv[1]) / "cht"
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(TUTORIAL, work)
    env = foam_env()

    def foam(*args: str, deadline_s: float = 120.0) -> str:
        return run_supervised(
            list(args), deadline_s, cwd=work, env=env, check=True, merge_stderr=True
        ).stdout

    foam("foamDictionary", "system/controlDict", "-entry", "endTime", "-set", "2")
    fmt = "Allrun: wall %e s, peak RSS of the largest child %M KB"
    print(foam("/usr/bin/time", "-f", fmt, "./Allrun", deadline_s=3600.0).splitlines()[-1])
    regions = sorted(p.name for p in (work / "constant").iterdir() if p.is_dir())
    print(f"regions: {' '.join(regions)} ")
    solvers = foam("foamDictionary", "system/controlDict", "-entry", "regionSolvers", "-value")
    print(f"regionSolvers in controlDict:  {' '.join(solvers.split())} ")
    log = (work / "log.foamMultiRun").read_text().splitlines()
    times = [line for line in log if line.lstrip().startswith("Time = ")]
    print(f"time steps run: {len(times)}")
    print("\n".join([line for line in log if "Solving for e" in line][:2]))
    print(f"last time: {times[-1].replace(' ', '')}")
    print("\n".join(line for line in log[-3:] if line.strip()))


if __name__ == "__main__":
    main()
