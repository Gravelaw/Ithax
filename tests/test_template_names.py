"""No test holds its own list or count of the templates: each reads
``template_names.TEMPLATE_IDS`` (#442: three tests listed or counted ten, and each failed
when spec 5's two templates joined).

The guard parses each test file. In an ``assert``, a list, tuple or set naming three or
more template ids is refused, as is a count written as text ("10 templates"). A test may
still name a few templates it means (spec 4's groups, a parametrized case).
"""

import ast
import re
from pathlib import Path

from template_names import TEMPLATE_IDS

TESTS = Path(__file__).resolve().parent
COUNT = re.compile(r"\b\d+ templates\b")
EXEMPT = {"template_names.py", "test_template_names.py"}


def template_lists(source: str) -> list[int]:
    """The lines of an ``assert`` that lists three or more template ids, or states a
    count of templates in text."""
    found: list[int] = []
    for statement in ast.walk(ast.parse(source)):
        if not isinstance(statement, ast.Assert):
            continue
        for node in ast.walk(statement):
            if isinstance(node, ast.List | ast.Tuple | ast.Set):
                named = {
                    item.value
                    for item in node.elts
                    if isinstance(item, ast.Constant) and item.value in TEMPLATE_IDS
                }
                if len(named) >= 3:
                    found.append(node.lineno)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if COUNT.search(node.value):
                    found.append(node.lineno)
    return sorted(found)


def test_the_template_ids_come_from_the_templates_folder() -> None:
    assert TEMPLATE_IDS == sorted(TEMPLATE_IDS)
    assert {"coffee_shop", "drug_infusion", "epidemic_agents"} <= set(TEMPLATE_IDS)


def test_no_test_lists_or_counts_the_templates_itself() -> None:
    found = [
        f"{path.relative_to(TESTS)}:{line}"
        for path in sorted(TESTS.rglob("*.py"))
        if path.name not in EXEMPT
        for line in template_lists(path.read_text("utf-8"))
    ]
    assert found == []


def test_the_guard_sees_each_form() -> None:
    three = TEMPLATE_IDS[:3]
    assert template_lists(f"assert ids == {set(three)!r}") == [1]
    lines = "".join(f"    {name!r},\n" for name in three)
    assert template_lists(f"assert x == [\n{lines}]") == [1]
    assert template_lists('assert "10 templates" in out') == [1]
    assert template_lists(f"GROUP = {set(three)!r}") == []  # a group a test means
    assert template_lists(f"assert pair == {TEMPLATE_IDS[:2]!r}") == []
