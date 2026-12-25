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
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "wheel"
#: One file of each part, without which the installed app shows no interface or no template.
NEEDED = (
    "ithax/_share/ui/index.html",
    "ithax/_share/ui/THIRD-PARTY-NOTICES.txt",
    "ithax/_share/templates/coffee_shop/model.json",
    "ithax/_share/licences.json",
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the wheel with the interface in it.")
    parser.add_argument("--prebuilt", action="store_true", help="take ui/dist as it is")
    if not parser.parse_args().prebuilt:
        _run(["npm", "ci"], ROOT / "ui")
        _run(["npm", "run", "build"], ROOT / "ui")
    for old in OUT.glob("ithax-*"):
        old.unlink()
    _run(["uv", "build", "--wheel", "--out-dir", str(OUT)], ROOT, {"ITHAX_WHEEL_SHARE": "1"})
    (wheel,) = OUT.glob("ithax-*.whl")
    with zipfile.ZipFile(wheel) as built:
        missing = set(NEEDED) - set(built.namelist())
    if missing:
        print(f"{wheel.name} lacks {', '.join(sorted(missing))}", file=sys.stderr)
        return 1
    pins = wheel.with_name("-".join(wheel.name.split("-")[:2]) + "-pins.txt")
    _run([*EXPORT, "--output-file", str(pins)], ROOT)
    print(f"{wheel}\n{pins}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
