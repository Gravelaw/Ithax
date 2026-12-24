"""No message, file or list is made from a set in the set's own order, which changes from one
process to the next (#726; ``set_order``)."""

import ast
from pathlib import Path

import pytest

import ithax
import set_order

SRC = Path(ithax.__file__).resolve().parent
#: (file, function): why the order cannot be seen.
ALLOWED = {
    ("engines/process/runner.py", "_stop_all"): "cancels every one",
    ("engines/process/runner.py", "_submitted"): "ends every one",
    ("model/bounded_child.py", "end_children"): "stops every one",
    ("runs/index.py", "update"): "deletes every row",
    ("runs/targets.py", "_stop"): "kills every one",
}


def test_no_set_is_taken_in_its_own_order() -> None:
    trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in SRC.rglob("*.py")}
    attributes = set_order.set_attributes(trees.values())
    found = {
        (path.relative_to(SRC).as_posix(), function): line
        for path, tree in trees.items()
        for function, line in set_order.uses(tree, attributes)
    }
    new = {place: line for place, line in found.items() if place not in ALLOWED}
    assert not new, "sort the items, or keep them in a dict made in the order to show"
    assert set(ALLOWED) <= set(found), "an entry of ALLOWED that is no longer needed"


@pytest.mark.parametrize(
    "code",
    [
        "def f(spec):\n    known = {x.name for x in spec}\n    return ', '.join(known)",
        "def f(known: frozenset[str]):\n    return f'one of {known}'",
        "def f(known: Collection[str]):\n    return _words(list(known))",
        "def f(a, b):\n    return [issue(name) for name in a.keys() - b.keys()]",
        "def f(a):\n    left = set(a)\n    for name in left:\n        issues.append(name)",
        "def g(a) -> set[str]: ...\ndef f(a):\n    return (*g(a),)",
        "KNOWN = {'a', 'b'}\ndef f():\n    return ' '.join(KNOWN)",
        "class C:\n    names: set[str]\n    def f(self):\n        return list(self.names)",
    ],
)
def test_the_check_finds_each_form(code: str) -> None:
    tree = ast.parse(code)
    assert [name for name, _ in set_order.uses(tree, set_order.set_attributes([tree]))]


@pytest.mark.parametrize(
    "code",
    [
        "def f(spec):\n    known = {x.name for x in spec}\n    return ', '.join(sorted(known))",
        "def f(known: set[str], given):\n    return [name for name in given if name in known]",
        "def f(known: set[str]):\n    return all(name for name in known) and {x for x in known}",
        "KNOWN = {'a'}\ndef f(KNOWN: list[str]):\n    return ' '.join(KNOWN)",
    ],
)
def test_the_check_takes_code_whose_answer_has_one_order(code: str) -> None:
    tree = ast.parse(code)
    assert not list(set_order.uses(tree, set_order.set_attributes([tree])))
