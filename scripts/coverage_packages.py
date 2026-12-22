"""Coverage by package (#573; plan review of 2026-12-17, F9): lines and branches of each
``src/ithax/<package>`` and of the top-level modules, from the coverage data in this folder,
so the cause of a drop under the gate in ``scripts/check.sh`` is visible at once.

``python scripts/coverage_packages.py`` prints one row per package; it gates nothing.
"""

import json
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

#: The counts of a file's coverage summary that a row adds up.
COUNTS = ("covered_lines", "num_statements", "covered_branches", "num_branches")


def package_of(path: str) -> str:
    """``ithax.<package>`` for a file in a package, ``ithax`` for a top-level module."""
    parts = Path(path).parts
    if "ithax" not in parts:
        return "(other)"
    rest = parts[parts.index("ithax") + 1 :]
    return "ithax" if len(rest) <= 1 else f"ithax.{rest[0]}"


def by_package(files: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """The summed counts of ``coverage json``'s ``files`` by package."""
    rows: dict[str, dict[str, int]] = {}
    for path, data in files.items():
        row = rows.setdefault(package_of(path), dict.fromkeys(COUNTS, 0))
        for count in COUNTS:
            row[count] += int(data["summary"][count])
    return rows


def percent(row: Mapping[str, int]) -> float:
    """Lines and branches together, as coverage's own total counts them."""
    total = row["num_statements"] + row["num_branches"]
    covered = row["covered_lines"] + row["covered_branches"]
    return 100.0 if total == 0 else 100.0 * covered / total


def table(rows: Mapping[str, Mapping[str, int]]) -> str:
    lines = [f"{'package':<24} {'lines':>13} {'branches':>13} {'cover':>8}"]
    for name in sorted(rows):
        row = rows[name]
        lines.append(
            f"{name:<24} {row['covered_lines']:>6}/{row['num_statements']:<6}"
            f" {row['covered_branches']:>6}/{row['num_branches']:<6} {percent(row):>7.2f}%"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    del argv
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "coverage.json"
        command = [sys.executable, "-m", "coverage", "json", "-q", "-o", str(report)]
        done = subprocess.run(command, check=False)
        if done.returncode != 0:
            return done.returncode
        files = json.loads(report.read_text(encoding="utf-8"))["files"]
    print(table(by_package(files)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
