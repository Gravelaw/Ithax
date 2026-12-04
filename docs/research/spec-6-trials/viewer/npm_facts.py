"""Spec 6 trial: facts about the browser-side viewer candidates from the npm registry.

For each package: latest version, publish date of that version, declared licence, unpacked
size of the tarball, and direct dependency count. Reads https://registry.npmjs.org/<name>.

Run (any Python 3.11+, network to registry.npmjs.org):
    python npm_facts.py > output_npm_facts.txt
"""

import json
import urllib.request

PACKAGES = [
    "@kitware/vtk.js",
    "three",
    "itk-vtk-viewer",
    "@itk-viewer/viewer",
    "@kitware/trame-react",
    "trame-react",
    "@react-three/fiber",
    "@react-three/drei",
    "vtk.js",
    "@xyflow/react",
]


def main() -> None:
    for name in PACKAGES:
        url = "https://registry.npmjs.org/" + name.replace("/", "%2F")
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = json.load(r)
        except Exception as exc:
            print(f"{name}: not found ({exc})")
            continue
        latest = data.get("dist-tags", {}).get("latest")
        v = data["versions"].get(latest, {})
        size = v.get("dist", {}).get("unpackedSize")
        deps = len(v.get("dependencies", {}) or {})
        print(
            f"{name} {latest} published {data.get('time', {}).get(latest, '?')[:10]}; "
            f"license={v.get('license')!r}; unpacked {size / 1e6 if size else float('nan'):.1f} MB;"
            f" {deps} dependencies; deprecated={v.get('deprecated', False)!r}"
        )


def vtkjs_deps(version: str = "38.1.1") -> None:
    """Licences of @kitware/vtk.js's direct dependencies (latest of each, as declared)."""
    url = f"https://registry.npmjs.org/@kitware%2Fvtk.js/{version}"
    with urllib.request.urlopen(url, timeout=30) as r:
        d = json.load(r)
    print(f"@kitware/vtk.js {version} dependencies:")
    for name, rng in d["dependencies"].items():
        with urllib.request.urlopen(
            "https://registry.npmjs.org/" + name.replace("/", "%2F") + "/latest", timeout=30
        ) as r:
            print(f"  {name} {rng}: {json.load(r).get('license')}")
    print(f"  peerDependencies: {d.get('peerDependencies')}")


if __name__ == "__main__":
    main()
    vtkjs_deps()
