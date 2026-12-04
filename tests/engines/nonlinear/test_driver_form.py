"""Spec 1 "Engine licence rule" (owner decision #307): a driver that loads an engine in its
own process lives in its own directory with its own licence file, imports nothing from
``ithax`` and imports only what is recorded here. Every top-level package in ``src`` other
than ``ithax`` is such a driver (#348)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[3] / "src"

#: Each driver, its licence's first line and the modules it may import.
DRIVERS = {
    "ithax_scip_driver": (
        "MIT License",
        {
            "__future__",
            "collections.abc",
            "json",
            "math",
            "pathlib",
            "pyscipopt",
            "pyscipopt.scip",
            "sys",
            "typing",
        },
    ),
}


def imported(folder: Path) -> set[str]:
    """Every module the driver's files import."""
    found: set[str] = set()
    for path in sorted(folder.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                found |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, f"{path.name}: a relative import"
                found.add(node.module or "")
    return found


def test_every_package_beside_ithax_is_a_recorded_driver() -> None:
    packages = {path.name for path in SRC.iterdir() if (path / "__init__.py").is_file()}
    assert packages - {"ithax"} == set(DRIVERS)


@pytest.mark.parametrize("name", sorted(DRIVERS))
def test_a_driver_has_its_own_licence_file(name: str) -> None:
    first, _ = DRIVERS[name]
    licence = (SRC / name / "LICENSE").read_text("utf-8")
    assert licence.splitlines()[0] == first
    assert "GNU Affero" in licence  # it says where its own terms stop


@pytest.mark.parametrize("name", sorted(DRIVERS))
def test_a_driver_imports_only_its_recorded_modules_and_nothing_from_ithax(name: str) -> None:
    _, allowed = DRIVERS[name]
    modules = imported(SRC / name)
    assert not {module for module in modules if module.split(".")[0] == "ithax"}
    assert modules <= allowed, modules - allowed


def test_the_form_check_sees_an_ithax_import(tmp_path: Path) -> None:
    (tmp_path / "driver.py").write_text("from ithax.files import atomic_write\nimport json\n")
    assert imported(tmp_path) == {"ithax.files", "json"}
