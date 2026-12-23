"""The weekly mutation run's copy of the tree, and the check that its tests need no more (#675).

mutmut (``.github/workflows/mutation.yml``) runs the tests that ``[tool.mutmut]`` selects in
``mutants/``, which holds only some folders of the repository. A selected test that needs
another file passes in every pull request and stops the weekly run before its first mutant.
This plugin records each file a selected test opens or imports in its own process, while its
module is imported, in its set-up and while it runs, and fails the test when the copy would not
hold it. Such a folder is added to ``also_copy`` in ``pyproject.toml``. A file that only a
child process opens is not seen. ``tests/xdist_routes.py`` loads the plugin.
"""

import os
import sys
import tomllib
from collections.abc import Generator, Iterable
from pathlib import Path
from types import FunctionType, ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
#: What mutmut 3.8.1 copies without being told, of what this repository has.
ALWAYS = ("tests/", "pyproject.toml", "uv.lock")
#: What tools write or install in the tree, which is no part of the repository.
TOOLS = (".venv/", ".hypothesis/", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/", ".coverage")

#: The files opened by the hook being recorded; None while none is.
_opened: list[set[str] | None] = [None]
#: What each selected module needed outside the copy while it was imported.
_at_import: dict[Path, list[str]] = {}


def mutation_tree(root: Path = ROOT) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The selected tests and what the copy holds, each as the start of a path."""
    settings = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["tool"]["mutmut"]
    copied = (*ALWAYS, *settings["source_paths"], *settings["also_copy"])
    return tuple(settings["pytest_add_cli_args_test_selection"]), copied


def outside_the_copy(names: Iterable[str], copied: tuple[str, ...], root: Path = ROOT) -> list[str]:
    """The files of the repository in ``names`` that the copy would not hold."""
    paths = {Path(os.path.abspath(name)) for name in names}
    found = {path.relative_to(root).as_posix() for path in paths if path.is_relative_to(root)}
    outside = sorted(name for name in found if not name.startswith((*copied, *TOOLS)))
    # A name opened relative to another folder's handle, or none at all, is no file here.
    return [name for name in outside if (root / name).is_file() and not name.endswith(".pyc")]


def _audit(event: str, arguments: tuple[object, ...]) -> None:
    opened = _opened[0]
    if opened is not None and event == "open" and isinstance(arguments[0], str):
        opened.add(arguments[0])


#: Nothing is selected in a copy of the tree, such as mutmut's own.
SELECTED, COPIED = mutation_tree() if (ROOT / ".github").is_dir() else ((), ())
sys.addaudithook(_audit)


def _selected(path: Path) -> bool:
    return path.is_relative_to(ROOT) and path.relative_to(ROOT).as_posix().startswith(SELECTED)


def _recorded() -> Generator[None, object, tuple[object, list[str]]]:
    """Run the wrapped hook; its result, and what it opened outside the copy."""
    opened: set[str] = set()
    _opened[0] = opened
    try:
        result = yield
    finally:
        _opened[0] = None
    return result, outside_the_copy(opened, COPIED)


def _sources(held: Iterable[object]) -> list[str]:
    """The files of the modules in ``held``, and of those its functions and classes are from."""
    files = []
    for item in held:
        module = item if isinstance(item, ModuleType) else None
        if isinstance(item, FunctionType | type):
            module = sys.modules.get(item.__module__)
        if module is not None and isinstance(module.__dict__.get("__file__"), str):
            files.append(module.__dict__["__file__"])
    return files


def _judge(path: Path, outside: Iterable[str]) -> None:
    needed = sorted({*outside, *_at_import.get(path, [])})
    if needed:
        pytest.fail(
            f"a test of the weekly mutation run needs files its copy does not hold: {needed}."
            " Add their folder to also_copy of [tool.mutmut] in pyproject.toml"
        )


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Generator[None, object, object]:
    if not isinstance(collector, pytest.Module) or not _selected(collector.path):
        return (yield)
    result, outside = yield from _recorded()
    # A module another test imported first is not opened again, so the names are read too.
    held = list(vars(collector.obj).values()) if getattr(result, "passed", False) else []
    _at_import[collector.path] = [*outside, *outside_the_copy(_sources(held), COPIED)]
    return result


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None, object, object]:
    if not _selected(item.path):
        return (yield)
    result, outside = yield from _recorded()
    _judge(item.path, outside)
    return result


@pytest.hookimpl(wrapper=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> Generator[None, object, object]:
    if not _selected(pyfuncitem.path):
        return (yield)
    result, outside = yield from _recorded()
    _judge(pyfuncitem.path, outside)
    return result
