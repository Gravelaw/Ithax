"""Spec 6 trial: licences of what the vtk 9.7.2 wheel bundles. Reads files only; starts no
process (review of #303: trial scripts start processes only through trial_children).

1. The wheel's own licence files and declared licence (installed copy).
2. The third-party libraries compiled into the wheel (vtkmodules/libvtk<lowercase>.so).
3. For each VTK ThirdParty module, the SPDX identifier VTK's own CMakeLists.txt declares at
   tag v9.7.2 (raw.githubusercontent.com/Kitware/VTK/v9.7.2/ThirdParty/<name>/CMakeLists.txt).

Usage: python3 vtk_licences.py <site-packages with vtk 9.7.2> > output_vtk_licences.txt
"""

from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import path_arg

THIRD_PARTY = (
    "cgns diy2 doubleconversion eigen exodusII expat exprtk fast_float fides fmt freetype gl2ps "
    "glad h5hut hdf5 ioss jpeg jsoncpp kissfft libharu libproj libxml2 loguru lz4 lzma metaio "
    "netcdf nlohmannjson ogg pegtl png pugixml scn sqlite theora tiff token utf8 verdict "
    "viskores vpic x11 xdmf2 zlib"
).split()
URL = "https://raw.githubusercontent.com/Kitware/VTK/v9.7.2/ThirdParty/{}/CMakeLists.txt"
FIELDS = re.compile(r"^(License|License-File|Classifier: License)")


def spdx(name: str) -> str:
    try:
        with urllib.request.urlopen(URL.format(name), timeout=60) as response:
            text = " ".join(response.read().decode().split())
    except OSError:
        return "(no SPDX line found)"
    found = re.search(r'SPDX_LICENSE_IDENTIFIER "([^"]*)"', text)
    return found.group(1) if found else "(no SPDX line found)"


def main() -> None:
    sp = path_arg(1)
    di = next(sp.glob("vtk-*.dist-info"))
    print(f"== {di.name}")
    print(
        "\n".join(line for line in (di / "METADATA").read_text().splitlines() if FIELDS.match(line))
    )
    files = sorted(
        f"./{p.relative_to(di)}"
        for p in di.rglob("*")
        if p.is_file() and "licen" in str(p.relative_to(di))
    )
    print(f"licence files: {' '.join(files)}")
    print(
        f"first line of licences/LICENSE: {(di / 'licenses' / 'LICENSE').read_text().splitlines()[3].lstrip()}"
    )
    print("== bundled third-party libraries")
    libs = sorted(
        p.name for p in (sp / "vtkmodules").iterdir() if re.match(r"^libvtk[a-z0-9_]", p.name)
    )
    print(" ".join(re.sub(r"\.so.*", "", name[len("libvtk") :]) for name in libs), "")
    print("== SPDX identifiers declared in VTK v9.7.2 ThirdParty/*/CMakeLists.txt")
    for name in THIRD_PARTY:
        print(f"{name}: {spdx(name)}")


if __name__ == "__main__":
    main()
