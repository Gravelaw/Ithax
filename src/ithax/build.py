"""Which build of Ithax this is (#815): its version, and the commit it was built from.

Every build between two releases has the same version, so the packages also hold the commit
(``hatch_build.py`` writes it, from ``scripts/package_wheel.py`` and
``scripts/package_linux.py``). A source checkout has none: its code changes without one. What a
run records is the digest of the code that made it (``ithax.code_digest``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import ithax

__all__ = ["COMMIT_FILE", "Build", "this_build"]

#: The file in the package that holds the commit, 40 hexadecimal digits.
COMMIT_FILE = Path(__file__).with_name("_commit.txt")
_COMMIT = re.compile("[0-9a-f]{40}")


@dataclass(frozen=True)
class Build:
    """A build; ``version`` is ``None`` for a service from before builds were named."""

    version: str | None
    commit: str | None

    def __str__(self) -> str:
        """The build as a user is told of it: ``Ithax 0.2.0 (build 1a2b3c4)``."""
        if self.version is None:
            return "An older Ithax"
        return f"Ithax {self.version} ({f'build {self.commit[:7]}' if self.commit else 'source'})"


def this_build() -> Build:
    """The build of this package, as its files are now."""
    try:
        commit = COMMIT_FILE.read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        commit = ""
    return Build(ithax.__version__, commit if _COMMIT.fullmatch(commit) else None)
