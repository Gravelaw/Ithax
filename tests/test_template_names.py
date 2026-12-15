"""No test holds its own list or count of the templates: each reads
``template_names.TEMPLATE_IDS`` (#442: three tests listed or counted ten, and each failed
when spec 5's two templates joined).

The guard parses each test file. In an ``assert``, a list, tuple or set naming three or
more template ids is refused, as are a count written as text ("10 templates") and a count
compared with a whole number (``report.templates == 10``, ``len(templates) == 12``). A test
may still name a few templates it means (spec 4's groups, a parametrized case). Not caught,
and left to review: a list bound to a name before the ``assert`` reads it, and a
``pytest.mark.parametrize`` list of ids.

The interface's tests read ``templates/`` too, or the service that serves it
(``ui/src/learn/lesson.test.ts`` and four end-to-end tests pinned ten and failed on PR
#537), so ``ui/src``'s ``*.test.ts`` and ``*.test.tsx`` and ``ui/e2e``'s files are scanned by
text: an array literal naming three or more templates by id or title, a count written as
text, a fixed ``toHaveLength`` on a list read with ``readdirSync``, or a fixed
``toHaveCount`` on the gallery or its "Start the lesson" buttons. An array that is a group
the test means (the Build form's templates) says so on the line before it, with
``// template group: ...``.
"""

import ast
import re
from pathlib import Path

from template_names import TEMPLATE_IDS, TEMPLATE_TITLES

TESTS = Path(__file__).resolve().parent
UI = TESTS.parent / "ui"
COUNT = re.compile(r"\b\d+ templates\b")
#: A comment on the line before an interface test's array of three or more templates that
#: says the test means that group (the Build form's), not the whole library.
GROUP = "template group:"
EXEMPT = {"template_names.py", "test_template_names.py"}


def _counts_templates(compare: ast.Compare) -> bool:
    """A comparison of a count of templates with a whole-number literal of 3 or more:
    ``x.templates`` or ``len(...)`` of something named for templates, against ``10``. A
    smaller count is a test's own folder of one or two packages."""
    sides = [compare.left, *compare.comparators]
    literal = any(
        isinstance(side, ast.Constant) and type(side.value) is int and side.value >= 3
        for side in sides
    )

    def count(side: ast.expr) -> bool:
        if isinstance(side, ast.Attribute) and side.attr == "templates":
            return True
        is_len = isinstance(side, ast.Call) and ast.unparse(side.func) == "len"
        return is_len and "template" in ast.unparse(side).lower()

    return literal and any(count(side) for side in sides)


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
            elif isinstance(node, ast.Compare) and _counts_templates(node):
                found.append(node.lineno)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if COUNT.search(node.value):
                    found.append(node.lineno)
    return sorted(found)


def _line(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _arrays(source: str) -> set[int]:
    """The lines where an array literal names three or more templates, by id or title,
    unless the line before says it is a group the test means."""
    names = set(TEMPLATE_IDS) | set(TEMPLATE_TITLES)
    lines = source.splitlines()
    found: set[int] = set()
    for array in re.finditer(r"\[[^\[\]]*\]", source):
        quoted = re.findall(r"[\"'`]([^\"'`\n]+)[\"'`]", array.group())
        start = _line(source, array.start())
        meant = start > 1 and GROUP in lines[start - 2]
        if len(names.intersection(quoted)) >= 3 and not meant:
            found.add(start)
    return found


def ui_template_pins(source: str) -> list[int]:
    """The lines of an interface test that list three or more templates (by id or title, in
    one array literal, over any number of lines), state a count of templates in text, give
    a fixed length to a list read with ``readdirSync``, or a fixed count to the gallery's
    cards or its "Start the lesson" buttons."""
    read = set(re.findall(r"\b(\w+)\s*=\s*readdirSync\(", source))
    found = _arrays(source)
    for match in re.finditer(r"expect\((\w+)\)\.toHaveLength\(\d+\)", source):
        if match.group(1) in read:
            found.add(_line(source, match.start()))
    for number, line in enumerate(source.splitlines(), start=1):
        gallery = re.search(r"(gallery|Start the lesson).*toHaveCount\(\d+\)", line)
        if COUNT.search(line) or gallery:
            found.add(number)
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


def test_no_interface_test_lists_or_counts_the_templates_itself() -> None:
    tests = [
        *(UI / "src").rglob("*.test.ts"),
        *(UI / "src").rglob("*.test.tsx"),
        *(UI / "e2e").rglob("*.ts"),
    ]
    assert len(tests) > len(list((UI / "e2e").rglob("*.ts"))) > 0
    found = [
        f"{path.relative_to(UI)}:{line}"
        for path in sorted(tests)
        for line in ui_template_pins(path.read_text("utf-8"))
    ]
    assert found == []


def test_the_interface_guard_sees_each_form() -> None:
    three = ", ".join(f'"{name}"' for name in TEMPLATE_IDS[:3])
    assert ui_template_pins(f"expect(ids).toEqual([{three}]);") == [1]
    assert ui_template_pins("const ids = readdirSync(T);\nexpect(ids).toHaveLength(10);") == [2]
    assert ui_template_pins('expect(text).toMatch("12 templates");') == [1]
    assert ui_template_pins("expect(rows).toHaveLength(3);") == []  # not a folder's list
    assert ui_template_pins('expect(ids).toContain("coffee_shop");') == []
    titles = "".join(f'  "{title}",\n' for title in TEMPLATE_TITLES[:3])
    assert ui_template_pins(f"await expect(x).toHaveText([\n{titles}]);") == [1]
    assert ui_template_pins('await expect(page.locator(".gallery .card")).toHaveCount(10);') == [1]
    assert ui_template_pins(
        "expect(g.getByRole('button', { name: /^Start the lesson/ })).toHaveCount(9)"
    ) == [1]
    assert ui_template_pins('await expect(page.locator(".gallery .card")).toHaveCount(n);') == []
    ids = ", ".join(f'"{name}"' for name in TEMPLATE_IDS[:3])
    assert ui_template_pins(f"// {GROUP} the form's\nexpect(B).toEqual([{ids}]);") == []


def test_the_guard_sees_each_form() -> None:
    three = TEMPLATE_IDS[:3]
    assert template_lists(f"assert ids == {set(three)!r}") == [1]
    lines = "".join(f"    {name!r},\n" for name in three)
    assert template_lists(f"assert x == [\n{lines}]") == [1]
    assert template_lists('assert "10 templates" in out') == [1]
    assert template_lists("assert report.templates == 10") == [1]
    assert template_lists("assert len(listed_templates) == 12") == [1]
    assert template_lists("assert 12 == len(response.json()['templates'])") == [1]
    assert template_lists("assert report.templates == len(TEMPLATE_IDS)") == []
    assert template_lists("assert len(rows) == 3") == []
    assert template_lists("assert report.templates == 1") == []  # a test's own folder
    assert template_lists(f"GROUP = {set(three)!r}") == []  # a group a test means
    assert template_lists(f"assert pair == {TEMPLATE_IDS[:2]!r}") == []
