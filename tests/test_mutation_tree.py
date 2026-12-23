"""The check that the weekly mutation run's copy holds what its tests need (#675):
``tests/mutation_tree.py``."""

import os
import re
import subprocess
import sys
from pathlib import Path

import mutation_tree

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = """
[tool.mutmut]
source_paths = ["src/"]
pytest_add_cli_args_test_selection = ["tests/model/", "tests/test_one.py"]
also_copy = ["examples/"]
[tool.pytest.ini_options]
pythonpath = ["tests", "scripts"]
addopts = "-p mutation_tree -p no:cacheprovider -rA"
"""


def test_the_selection_and_the_copy_are_read_from_pyproject() -> None:
    selected, copied = mutation_tree.mutation_tree()
    assert "tests/model/" in selected and mutation_tree.SELECTED == selected
    assert {"src/", "tests/", "scripts/", "examples/"} <= set(copied)
    for name in (*selected, *copied):
        assert (ROOT / name).exists(), name


def test_a_file_the_copy_does_not_hold_is_named(tmp_path: Path) -> None:
    root = tmp_path / "root"
    names = ["notes/x.md", "src/a.py", "tests/b.json", ".venv/c.py", ".github/a.yml"]
    for name in [*names, "../elsewhere.txt"]:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).touch()
    opened = [str(root / name) for name in (*names, "../elsewhere.txt", "absent", "notes")]
    assert mutation_tree.outside_the_copy(opened, ("src/", "tests/"), root) == [
        ".github/a.yml",
        "notes/x.md",
    ]


def test_a_selected_test_that_needs_another_file_fails(tmp_path: Path) -> None:
    """One session over a small repository: a test that opens such a file as it runs, one whose
    fixture does, one whose module imports from outside (also when another module had imported
    it), one that needs nothing, and one the mutation run does not select."""
    read = 'open("notes/a.txt").close()'
    files = {
        "pyproject.toml": PYPROJECT,
        ".github/x": "",
        "notes/a.txt": "",
        "examples/a.txt": "",
        "scripts/helper.py": "def made(): pass\n",
        "tests/mutation_tree.py": (ROOT / "tests" / "mutation_tree.py").read_text("utf-8"),
        "tests/model/test_a.py": (
            "import pytest\n@pytest.fixture\ndef given():\n"
            f"    {read}\ndef test_run():\n    {read}\ndef test_fixture(given): pass\n"
            'def test_fine():\n    open("examples/a.txt").close()\n'
        ),
        "tests/model/test_b.py": "import helper\ndef test_import(): pass\n",
        "tests/test_one.py": "from helper import made\ndef test_from(): pass\n",
        "tests/test_other.py": f"import helper\ndef test_other():\n    {read}\n",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "tests"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path / "tests")},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    states = re.findall(r"^(PASSED|FAILED|ERROR) \S+::(\w+)", done.stdout, re.MULTILINE)
    assert {name: state for state, name in states} == {
        "test_run": "FAILED",
        "test_fixture": "ERROR",
        "test_fine": "PASSED",
        "test_import": "ERROR",
        "test_from": "ERROR",
        "test_other": "PASSED",
    }, done.stdout + done.stderr
    assert "needs files its copy does not hold: ['notes/a.txt']" in done.stdout
    assert "'scripts/helper.py'" in done.stdout
