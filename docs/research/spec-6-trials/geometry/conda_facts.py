"""Spec 6 trial: conda-forge facts for the geometry layers that are not on PyPI.

Reads https://api.anaconda.org/package/conda-forge/<name>: latest version, declared licence,
and the newest linux-64 package file with its size and upload date. Starts no process
(review of #303: trial scripts start processes only through trial_children).

Run: python3 conda_facts.py > output_conda_facts.txt
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any


def facts(name: str) -> str:
    url = f"https://api.anaconda.org/package/conda-forge/{name}"
    with urllib.request.urlopen(url, timeout=60) as response:
        d: dict[str, Any] = json.load(response)
    files = sorted(
        (f for f in d.get("files", []) if f.get("attrs", {}).get("subdir") == "linux-64"),
        key=lambda f: f.get("upload_time", ""),
    )
    f = files[-1] if files else {}
    return (
        f"{name} {d.get('latest_version')} license={d.get('license')} | newest linux-64 file: "
        f"{f.get('basename')} {round(f.get('size', 0) / 1e6, 1)} MB {f.get('upload_time', '')[:10]}"
    )


if __name__ == "__main__":
    for package in ("pythonocc-core", "freecad", "occt"):
        print(facts(package))
