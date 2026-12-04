"""Spec 6 trial: what the OCP wheels bundle, read from the installed files (no code run).

Lists: declared licence, licence files shipped, the bundled shared libraries outside OCCT
itself (libTK*), and the auditwheel SBOM's component list (the system packages the
libraries were copied from when the wheel was built). Sizes are du -sh, run under
docs/research/trial_children.py (review of #303).

Usage: python3 inspect_ocp_wheels.py <site-packages of a venv with cadquery-ocp-novtk 8.0.1.1.0>
       <site-packages of a venv with cadquery-ocp 7.9.3.1.1> > output_ocp_wheels.txt
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import run_supervised

FIELDS = re.compile(r"^(Name|Version|License|Requires-Dist):")
LICENCE = re.compile(r"licen|copying", re.IGNORECASE)


def report(sp: Path, di: Path) -> None:
    print(f"== {di.name}")
    print(
        "\n".join(line for line in (di / "METADATA").read_text().splitlines() if FIELDS.match(line))
    )
    roots = [sp / "OCP", di, *sp.glob("cadquery_ocp*.libs")]
    shipped = [p for root in roots for p in root.rglob("*") if LICENCE.search(p.name)]
    print(f"licence files in the wheel: {len(shipped)}")
    libs_dir = sorted(sp.glob("cadquery_ocp*.libs"))[0]
    libs = sorted(p.name for p in libs_dir.iterdir())
    occt = [name for name in libs if name.startswith("libTK")]
    print(f"bundled libraries: {len(libs)}, of which OCCT toolkits (libTK*): {len(occt)}")
    others = [re.sub(r"-[0-9a-f]{8}\.", ".", name) for name in libs if not name.startswith("libTK")]
    print(f"non-OCCT libraries: {' '.join(others)} ")
    print("auditwheel SBOM components:")
    sbom = json.loads((di / "sboms" / "auditwheel.cdx.json").read_text())
    for purl in sorted({str(c.get("purl")) for c in sbom.get("components", [])[1:]}):
        print(f"   {purl}")
    sizes = run_supervised(["du", "-sh", str(sp / "OCP"), str(libs_dir)], 300.0, check=True).stdout
    print("".join(f"size {line}\n" for line in sizes.splitlines()), end="")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        sp = Path(arg)
        for di in sorted(sp.glob("cadquery_ocp*-*.dist-info")):
            if "proxy" not in di.name:
                report(sp, di)
