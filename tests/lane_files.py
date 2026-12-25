"""The docs lane (#573): the tests the job ``docs`` runs for a change to documents only, the
fixed list of paths that counts as documents, and the check that the two agree.

``.github/workflows/checks.yml`` holds the paths and ``scripts/check.sh`` the tests. This plugin
records every file a lane test opens in its own process, while its module is imported and while
it runs, and fails the test when it opened a Markdown document outside the list: a change to
that document alone would run every job, although the lane is what reads it. Such a document is
added to the list, or to ``FULL_RUN`` with the reason.

It also fails every other test that opens a document of the list, however its path is written:
a change to that document alone would not run the test (#775). What a fixture or a child process
opens is not seen; ``tests/test_workflows.py`` reads the sources for that.
``tests/xdist_routes.py`` loads the plugin.
"""

import functools
import os
import re
import sys
from collections.abc import Generator
from pathlib import Path
from types import FrameType

import pytest

from mutation_tree import imported_files

ROOT = Path(__file__).resolve().parent.parent
TESTS = f"{ROOT / 'tests'}{os.sep}"
CHECKS = ROOT / ".github" / "workflows" / "checks.yml"
CHECK_SH = ROOT / "scripts" / "check.sh"
#: Documents outside the list on purpose, by the start of their path, and why.
FULL_RUN = {
    "tests/decisions_fixtures/": "data of test_decisions_append_only.py, not documents",
    "templates/": "the lessons, which the app shows: every test of the templates reads them",
}
#: Tests that open every tracked file, whatever it is, and so say nothing about the list.
SCANS = frozenset({"test_no_tracked_file_holds_a_merge_conflict_marker"})

#: The files opened by the hook being recorded; None while none is.
_opened: list[set[str] | None] = [None]
#: What each file under ``tests/`` opened while it was imported, itself or through another, or
#: while its tests were collected.
_at_import: dict[str, set[str]] = {}


@functools.cache
def path_filter(name: str) -> re.Pattern[str]:
    """The path filter's ``light`` or ``heavy`` pattern, as the job ``changes`` holds it."""
    found = re.search(rf"^\s*{name}='([^']+)'$", CHECKS.read_text("utf-8"), re.MULTILINE)
    assert found is not None, name
    return re.compile(found.group(1))


def docs_lane_tests() -> set[str]:
    """The test files the job ``docs`` runs: ``DOCS_TESTS`` of ``scripts/check.sh``."""
    found = re.search(r"^DOCS_TESTS=\(\n(.*?)^\)$", CHECK_SH.read_text("utf-8"), re.M | re.S)
    assert found is not None
    return set(found.group(1).split())


def outside_the_list(opened: set[str], root: Path = ROOT) -> list[str]:
    """The Markdown documents of the repository in ``opened`` that the list leaves out."""
    light = path_filter("light")
    found = set()
    for name in opened:
        path = Path(os.path.abspath(name))
        if path.suffix == ".md" and path.is_relative_to(root):
            found.add(path.relative_to(root).as_posix())
    return sorted(
        path for path in found if not light.match(path) and not path.startswith(tuple(FULL_RUN))
    )


def documents_in(opened: set[str], root: Path = ROOT) -> list[str]:
    """The documents of the repository in ``opened`` that a docs-only change may change."""
    light, heavy = path_filter("light"), path_filter("heavy")
    paths = (Path(os.path.abspath(name)) for name in opened)
    found = {path.relative_to(root).as_posix() for path in paths if path.is_relative_to(root)}
    return sorted(path for path in found if light.match(path) and not heavy.match(path))


def _audit(event: str, arguments: tuple[object, ...]) -> None:
    if event != "open" or not isinstance(name := arguments[0], str):
        return
    if (opened := _opened[0]) is not None:
        opened.add(name)
    if name.endswith((".py", ".pyc")):
        return
    # A helper is imported once, by whichever test comes first, so what it opens then is kept
    # for every module that imports it: each module being imported is a frame of the stack (#801).
    frame: FrameType | None = sys._getframe()
    while frame is not None:  # bound: the depth of the stack
        if frame.f_code.co_name == "<module>" and frame.f_code.co_filename.startswith(TESTS):
            _at_import.setdefault(frame.f_code.co_filename, set()).add(name)
        frame = frame.f_back


def _opened_at_import(item: pytest.Function) -> set[str]:
    """What the module of ``item`` and the helpers it imports opened while they were imported."""
    package = getattr(item.module, "__package__", None) or ""
    files = {str(item.path), *imported_files(item.path, package)}
    return set().union(*(_at_import.get(file, ()) for file in files))


def _in_lane(path: Path) -> bool:
    return path.is_relative_to(ROOT) and path.relative_to(ROOT).as_posix() in LANE


def _watched(path: Path) -> bool:
    return bool(LANE) and path.is_relative_to(ROOT / "tests")


#: Empty in a copy of the tree without the workflows, such as the one mutmut runs the tests in.
LANE = docs_lane_tests() if CHECKS.is_file() else set[str]()
if LANE:
    # Read now, not while a test runs: tests/mutation_tree.py would count it as the test's.
    for _name in ("light", "heavy"):
        path_filter(_name)
sys.addaudithook(_audit)


def _recorded() -> Generator[None, object, tuple[object, set[str]]]:
    """Run the wrapped hook; its result, and what it opened."""
    opened: set[str] = set()
    _opened[0] = opened
    try:
        result = yield
    finally:
        _opened[0] = None
    return result, opened


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Generator[None, object, object]:
    """What is opened once the module is imported counts too, as by a parameter's ``ids``."""
    if not isinstance(collector, pytest.Module) or not _watched(collector.path):
        return (yield)
    result, opened = yield from _recorded()
    _at_import.setdefault(str(collector.path), set()).update(opened)
    return result


@pytest.hookimpl(wrapper=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> Generator[None, object, object]:
    if not _watched(pyfuncitem.path) or pyfuncitem.name in SCANS:
        return (yield)
    result, opened = yield from _recorded()
    opened |= _opened_at_import(pyfuncitem)
    if not _in_lane(pyfuncitem.path):
        if documents := documents_in(opened):
            pytest.fail(
                f"a test outside the docs lane opened documents: {documents}. A change to them"
                " alone would not run it: add its file to DOCS_TESTS in scripts/check.sh"
            )
    elif outside := outside_the_list(opened):
        pytest.fail(
            f"a test of the docs lane opened documents outside its list: {outside}. Add them to"
            " `light` in .github/workflows/checks.yml, or to FULL_RUN in tests/lane_files.py"
        )
    return result
