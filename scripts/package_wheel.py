"""Build the wheel that carries the interface and the templates: ``python scripts/package_wheel.py``
(spec 3 "Packaging"; #833).

It makes ``dist/wheel/ithax-<version>-py3-none-any.whl``: the interface built from its lock file
(unless ``--prebuilt`` says to take ``ui/dist`` as it is), then the wheel, with the parts that
``hatch_build.py`` names. Beside it, ``ithax-<version>-pins.txt`` holds the versions of ``uv.lock``,
the ones CI tests, and leaves out what the lock leaves out (pymoo's plots, stockpyl's
documentation tools). The two are the native Windows preview, installed with::

    uv tool install --python 3.13 --overrides ithax-<version>-pins.txt <the wheel>

The command ``ithax`` then opens the app in a browser.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "wheel"
#: One file of each part, without which the installed app shows no interface or no template, and
#: the commit it was built from (#815).
NEEDED = (
    "ithax/_share/ui/index.html",
    "ithax/_share/ui/THIRD-PARTY-NOTICES.txt",
    "ithax/_share/templates/coffee_shop/model.json",
    "ithax/_share/licences.json",
    "ithax/_commit.txt",
)


#: The locked versions, as ``uv tool install --overrides`` takes them.
EXPORT = (
    *("uv", "export", "--quiet", "--locked", "--no-emit-project"),
    *("--no-hashes", "--no-annotate", "--no-header"),
)


def _run(command: list[str], folder: Path, extra: dict[str, str] | None = None) -> None:
    # The full path: on Windows npm is a script, npm.cmd, which is found only by looking.
    found = shutil.which(command[0])
    if found is None:
        raise SystemExit(f"{command[0]} is not installed")
    subprocess.run(
        [found, *command[1:]], cwd=folder, env={**os.environ, **(extra or {})}, check=True
    )


def with_extras(pins: str, lock: Mapping[str, Any]) -> str:
    """``pins`` with the extras that the packages of ``lock`` ask of each other. An override
    replaces a requirement whole, so one without them leaves out what they bring in."""
    extras: dict[str, set[str]] = {}
    for package in lock["package"]:
        for needed in package.get("dependencies", []):
            extras.setdefault(needed["name"], set()).update(needed.get("extra", []))
    lines = []
    for line in pins.splitlines():
        name, equals, rest = line.partition("==")
        asked = ",".join(sorted(extras.get(name, ())))
        lines.append(f"{name}[{asked}]{equals}{rest}" if asked else line)
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the wheel with the interface in it.")
    parser.add_argument("--prebuilt", action="store_true", help="take ui/dist as it is")
    if not parser.parse_args().prebuilt:
        _run(["npm", "ci"], ROOT / "ui")
        _run(["npm", "run", "build"], ROOT / "ui")
    for old in OUT.glob("ithax-*"):
        old.unlink()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    parts = {"ITHAX_WHEEL_SHARE": "1", "ITHAX_COMMIT": head.stdout.strip()}
    _run(["uv", "build", "--wheel", "--out-dir", str(OUT)], ROOT, parts)
    (wheel,) = OUT.glob("ithax-*.whl")
    with zipfile.ZipFile(wheel) as built:
        missing = set(NEEDED) - set(built.namelist())
    if missing:
        print(f"{wheel.name} lacks {', '.join(sorted(missing))}", file=sys.stderr)
        return 1
    pins = wheel.with_name("-".join(wheel.name.split("-")[:2]) + "-pins.txt")
    _run([*EXPORT, "--output-file", str(pins)], ROOT)
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    pins.write_text(with_extras(pins.read_text("utf-8"), lock), "utf-8", newline="\n")
    print(f"{wheel}\n{pins}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
