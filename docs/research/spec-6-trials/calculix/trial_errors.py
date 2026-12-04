"""Trial: how ccx reports errors, and thread scaling on one case.

Starts from the coarse C3D20R cantilever deck of trial_cantilever.py and breaks
it in one way per case. For each case it records the exit code, the *ERROR and
*WARNING lines on stdout, and which output files exist afterwards.

Install: see ccxlib.py. Run:
    /tmp/gmsh-venv/bin/python trial_errors.py > output_errors.txt
"""

from __future__ import annotations

import re
import shutil

import ccxlib
import trial_cantilever as tc

CASES = {
    "valid deck": lambda s: s,
    "unknown keyword": lambda s: s.replace("*STEP\n", "*STEPP\n", 1),
    "section without material": lambda s: s.replace(
        "*MATERIAL, NAME=STEEL\n*ELASTIC\n210000., 0.3\n", ""
    ),
    "undefined node set": lambda s: s.replace("clamped_end, 1, 3", "clamped_ends, 1, 3"),
    "no supports (singular)": lambda s: s.replace("*BOUNDARY\nclamped_end, 1, 3\n", ""),
    "inverted element": None,  # node order of element 1 reversed, below
    "missing input file": None,
}


def invert_first_element(s: str) -> str:
    lines = s.splitlines()
    i = next(k for k, line in enumerate(lines) if line.startswith("*ELEMENT")) + 1
    # C3D20R: 16 entries on the first line, 5 on the continuation line
    first = [x.strip() for x in lines[i].rstrip(",").split(",")]
    second = [x.strip() for x in lines[i + 1].split(",")]
    conn = first[1:] + second
    corners = conn[4:8] + conn[0:4]
    mids = conn[12:16] + conn[8:12] + conn[16:20]
    items = [first[0], *corners, *mids]
    lines[i] = ", ".join(items[:16]) + ","
    lines[i + 1] = ", ".join(items[16:])
    return "\n".join(lines) + "\n"


def main() -> None:
    print(ccxlib.ccx_version())
    base = tc.RUNS / "errors_base"
    base.mkdir(parents=True, exist_ok=True)
    mesh = tc.build(base, "hex20", 5.0)
    tc.deck(base, mesh, "C3D20R")
    text = (base / "job.inp").read_text()
    for name, mutate in CASES.items():
        wd = tc.RUNS / ("errors_" + re.sub(r"\W+", "_", name))
        shutil.rmtree(wd, ignore_errors=True)
        wd.mkdir(parents=True)
        if name == "inverted element":
            (wd / "job.inp").write_text(invert_first_element(text))
        elif mutate is not None:
            (wd / "job.inp").write_text(mutate(text))
        r = ccxlib.run_ccx(wd, check=False)  # exit: broken decks, expected to fail
        msgs = [ln.strip() for ln in r.stdout.splitlines() if "*ERROR" in ln or "*WARNING" in ln]
        uniq = list(dict.fromkeys(msgs))
        print(f"{name}: exit {ccxlib.exit_status(r.outcome)}, wall {r.wall_s:.2f} s")
        for m in uniq[:3]:
            print(f"    {m}")
        if len(uniq) > 3:
            print(f"    ... {len(uniq) - 3} more distinct message lines")
        if not uniq:
            print(
                "    (no *ERROR or *WARNING line); last stdout line: "
                + r.stdout.strip().splitlines()[-1][:100]
            )
        if ccxlib.ran(r):
            rows = ccxlib.dat_table(wd / "job.dat", r"displacements \(vx,vy,vz\)")
            print(
                "    largest |u| on loaded_end in .dat: "
                f"{max(abs(v) for row in rows for v in row[1:]):.4g} mm"
            )
        print(f"    files: {sorted(p.name for p in wd.iterdir())}")
    # thread scaling on the finest tetrahedral cantilever
    wd = tc.RUNS / "errors_threads"
    wd.mkdir(parents=True, exist_ok=True)
    mesh = tc.build(wd, "tet10", 1.5)
    tc.deck(wd, mesh, "C3D10")
    for threads in (1, 2, 4):
        r = ccxlib.run_ccx(wd, threads=threads)
        print(f"threads {threads}: {ccxlib.resource_line(r, mesh)}")


if __name__ == "__main__":
    main()
