"""The weekly mutation run's copy of the tree, and the check that its tests need no more (#675).

mutmut (``.github/workflows/mutation.yml``) runs the tests that ``[tool.mutmut]`` selects in
``mutants/``, which holds only some folders of the repository. A selected test that needs
another file passes in every pull request and stops the weekly run before its first mutant.
This plugin fails a selected test when the copy would not hold a file it needs:

- one it opens in its own process, while its module is imported, in its set-up or as it runs;
- one that an ``import`` statement of its module names, anywhere in it, or of a module under
  ``tests/`` that it imports. These are looked up once the test has run, so a module another
  test had imported, or one read from cached bytecode, is found too.

Such a folder is added to ``also_copy`` in ``pyproject.toml``. Not seen: a file only a child
process opens; one only asked about (``Path.exists``, a folder's listing); and a module imported
by a computed name, or by a ``conftest.py``, when another test had imported it before.
``tests/xdist_routes.py`` loads the plugin.
"""

import ast
import importlib.util
import os
import sys
import tomllib
from collections.abc import Generator, Iterable
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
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


def _source(name: str) -> str:
    """The source file of cached bytecode, which may be all that an import opens."""
    try:
        return importlib.util.source_from_cache(name) if name.endswith(".pyc") else name
    except ValueError:  # not a name Python gives its own cache, such as pytest's
        return name


def outside_the_copy(names: Iterable[str], copied: tuple[str, ...], root: Path = ROOT) -> list[str]:
    """The files of the repository in ``names`` that the copy would not hold."""
    paths = {Path(os.path.abspath(_source(name))) for name in names}
    found = {path.relative_to(root).as_posix() for path in paths if path.is_relative_to(root)}
    outside = sorted(name for name in found if not name.startswith((*copied, *TOOLS)))
    # A name opened relative to another folder's handle, or none at all, is no file here.
    return [name for name in outside if (root / name).is_file()]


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


@cache
def _imports(file: str, package: str) -> frozenset[str]:
    """Every module an ``import`` statement of ``file`` may name, those in functions too."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(Path(file).read_bytes())):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = importlib.util.resolve_name("." * node.level + base, package)
            names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
    return frozenset(names)


def imported_files(file: Path, package: str) -> set[str]:
    """The repository's files behind the imports of ``file`` that are loaded now, and behind
    those of the modules under ``tests/`` among them."""
    found: set[str] = set()
    waiting = [(str(file), package)]
    while waiting:  # bound: each file is added to ``found``, and so to ``waiting``, once
        for name in _imports(*waiting.pop()):
            module = sys.modules.get(name)
            loaded = getattr(module, "__file__", None)
            if not isinstance(loaded, str) or loaded in found or not loaded.startswith(str(ROOT)):
                continue
            found.add(loaded)
            if loaded.startswith(str(TESTS)) and loaded.endswith(".py"):
                waiting.append((loaded, getattr(module, "__package__", None) or ""))
    return found


def _judge(item: pytest.Item, outside: Iterable[str]) -> None:
    package = getattr(getattr(item, "module", None), "__package__", None) or ""
    imported = outside_the_copy(imported_files(item.path, package), COPIED)
    needed = sorted({*outside, *_at_import.get(item.path, []), *imported})
    if needed:
        pytest.fail(
            f"a test of the weekly mutation run needs files its copy does not hold: {needed}."
            " Add their folder to also_copy of [tool.mutmut] in pyproject.toml"
        )


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Generator[None, object, object]:
    if not isinstance(collector, pytest.Module) or not _selected(collector.path):
        return (yield)
    result, _at_import[collector.path] = yield from _recorded()
    return result


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None, object, object]:
    if not _selected(item.path):
        return (yield)
    result, outside = yield from _recorded()
    _judge(item, outside)
    return result


@pytest.hookimpl(wrapper=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> Generator[None, object, object]:
    if not _selected(pyfuncitem.path):
        return (yield)
    result, outside = yield from _recorded()
    _judge(pyfuncitem, outside)
    return result
