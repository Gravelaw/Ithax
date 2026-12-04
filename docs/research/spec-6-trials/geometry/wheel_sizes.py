"""Spec 6 trial: wheel sizes, upload dates and declared licences of the candidates, from PyPI.

Reads https://pypi.org/pypi/<name>/<version>/json for each pinned candidate and prints the
size of the CPython 3.12 manylinux x86_64 wheel (or the pure-Python wheel), its upload
date, and the licence fields the project declares (declared metadata, not the licence file;
the notes read the files themselves where it matters).

Run (any Python 3.11+, network to pypi.org):
    python wheel_sizes.py > output_wheel_sizes.txt
"""

import json
import urllib.request

PINS = [
    ("cadquery-ocp-novtk", "8.0.1.1.0"),
    ("cadquery-ocp", "7.9.3.1.1"),
    ("build123d", "0.13.0"),
    ("cadquery", "2.8.0"),
    ("gmsh", "4.15.2"),
    ("meshio", "5.3.5"),
    ("vtk", "9.7.2"),
    ("pyvista", "0.49.3"),
    ("trame", "4.0.0"),
    ("trame-vtk", "2.11.17"),
    ("trame-server", "4.1.3"),
    ("trame-client", "4.1.4"),
    ("wslink", "2.6.0"),
    ("h5py", "3.16.0"),
    ("pygccx", None),
    ("ccx2paraview", None),
    ("pyfrd", None),
]


def pick(files: list[dict]) -> dict | None:
    for f in files:
        name = f["filename"]
        if "cp312" in name and "manylinux" in name and "x86_64" in name:
            return f
    for f in files:  # e.g. gmsh: py2.py3-none-manylinux
        if "manylinux" in f["filename"] and "x86_64" in f["filename"]:
            return f
    for f in files:
        if f["filename"].endswith("py3-none-any.whl") or "-none-any.whl" in f["filename"]:
            return f
    return None


def main() -> None:
    for name, version in PINS:
        url = (
            f"https://pypi.org/pypi/{name}/{version}/json"
            if version
            else f"https://pypi.org/pypi/{name}/json"
        )
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = json.load(r)
        except Exception as exc:
            print(f"{name} {version}: not found ({exc})")
            continue
        info = data["info"]
        f = pick(data["urls"])
        size = (
            f"{f['size'] / 1e6:.1f} MB {f['filename']} uploaded {f['upload_time'][:10]}"
            if f
            else "no matching wheel"
        )
        lic = info.get("license_expression") or (info.get("license") or "")[:60].replace("\n", " ")
        cls = [c.split(" :: ")[-1] for c in info.get("classifiers", []) if c.startswith("License")]
        print(f"{name} {info['version']}: {size}; license={lic!r} classifiers={cls}")


if __name__ == "__main__":
    main()
