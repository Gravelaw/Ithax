"""No test holds its own list of engine names: each reads ``engine_names.ENGINE_NAMES``
(review of PR #509, a fifth copy of the class, then two more the first guard missed).

The guard parses each test file. In an ``assert``, a list, tuple or set whose items name
three or more engines is refused, whether the items are the names as text,
``InstalledEngine("name", ...)`` calls, or ``{"name": "name", ...}`` rows, and on any
number of lines; so is the install check's sentence "engines a, b, c". Two names (a
subset, the Phase 1 pair) are allowed, and so is a set of stub engines a test gives the
loader (``ENGINES = (...)``), which says nothing of what is installed.
"""

import ast
import re
from pathlib import Path

from engine_names import ENGINE_NAMES

TESTS = Path(__file__).resolve().parent
_NAME = "(?:" + "|".join(map(re.escape, ENGINE_NAMES)) + ")"
SENTENCE = re.compile(rf"engines {_NAME}, {_NAME}, ")
EXEMPT = {"engine_names.py", "test_engine_names.py"}


def _named(item: ast.expr) -> str | None:
    """The engine an item of a literal names, if it names one."""
    if isinstance(item, ast.Constant) and item.value in ENGINE_NAMES:
        return str(item.value)
    if isinstance(item, ast.Call) and item.args:
        return _named(item.args[0])
    if isinstance(item, ast.Dict):
        for key, value in zip(item.keys, item.values, strict=True):
            if isinstance(key, ast.Constant) and key.value == "name" and value is not None:
                return _named(value)
    return None


def engine_lists(source: str) -> list[int]:
    """The lines where a literal names three or more engines, or the sentence does."""
    found = [
        node.lineno
        for statement in ast.walk(ast.parse(source))
        if isinstance(statement, ast.Assert)
        for node in ast.walk(statement)
        if isinstance(node, ast.List | ast.Tuple | ast.Set)
        and len({name for name in map(_named, node.elts) if name}) >= 3
    ]
    found += [
        number for number, line in enumerate(source.splitlines(), start=1) if SENTENCE.search(line)
    ]
    return sorted(found)


def test_the_engine_names_come_from_the_entry_points() -> None:
    assert ENGINE_NAMES == sorted(ENGINE_NAMES)
    assert {"highs", "simpy"} <= set(ENGINE_NAMES)


def test_no_test_lists_the_engines_itself() -> None:
    found = [
        f"{path.relative_to(TESTS)}:{line}"
        for path in sorted(TESTS.rglob("*.py"))
        if path.name not in EXEMPT
        for line in engine_lists(path.read_text("utf-8"))
    ]
    assert found == []


def test_the_guard_sees_each_form() -> None:
    three = ENGINE_NAMES[:3]
    assert engine_lists(f"assert names == {three!r}") == [1]
    lines = "".join(f"    {n!r},\n" for n in three)
    assert engine_lists(f"assert x == (\n{lines})") == [1]
    calls = ", ".join(f'InstalledEngine("{n}", ("d",))' for n in three)
    assert engine_lists(f"assert x == ({calls})") == [1]
    assert engine_lists(f"ENGINES = ({calls})") == []  # stubs for the loader
    rows = ", ".join(f'{{"name": "{n}", "licence": "MIT"}}' for n in three)
    assert engine_lists(f"assert x == [{rows}]") == [1]
    assert engine_lists(f'line = "engines {", ".join(three)}; "') == [1]
    assert engine_lists(f"assert pair == {ENGINE_NAMES[:2]!r}") == []
    assert engine_lists('adapters["simpy"]') == []
