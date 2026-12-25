"""Fails unless this Python has every version a pins file asks for here (#833; review of PR #955,
where an extra lost from the file left a package out): ``python -I installed_pins.py <pins>``, run
with the installed app's Python, which has ``packaging``."""

from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement


def problems(pins: str) -> list[str]:
    """What is missing or at another version, for each line of ``pins`` that applies here."""
    found: list[str] = []
    for line in filter(None, map(str.strip, pins.splitlines())):
        wanted = Requirement(line)
        if wanted.marker is not None and not wanted.marker.evaluate():
            continue
        try:
            version = metadata.version(wanted.name)
        except metadata.PackageNotFoundError:
            found.append(f"{line}: not installed")
            continue
        if not wanted.specifier.contains(version, prereleases=True):
            found.append(f"{line}: {version} is installed")
    return found


def main() -> int:
    found = problems(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print("\n".join(found) or "every pinned version is installed")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
