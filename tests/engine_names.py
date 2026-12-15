"""The names of the engines this checkout installs, for tests that list them (review of
PR #509: five tests and the Linux package test each held their own list, and the package
test was missed when Mesa joined). Read from ``pyproject.toml``'s ``ithax.engines`` entry
points, which ``uv sync`` installs, in name order, as the registry and ``/v1/engines``
list them. ``tests/test_engine_names.py`` refuses a literal list of engine names
elsewhere in the tests.
"""

import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
#: Every engine name, sorted.
ENGINE_NAMES: list[str] = sorted(
    tomllib.loads(PYPROJECT.read_text("utf-8"))["project"]["entry-points"]["ithax.engines"]
)
