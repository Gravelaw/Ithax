"""No test holds its own list of engine names: each reads ``engine_names.ENGINE_NAMES``
(review of PR #509, a fifth copy of the class)."""

import re
from pathlib import Path

from engine_names import ENGINE_NAMES

TESTS = Path(__file__).resolve().parent
_NAME = r"(?:highs|mesa|pysd|scip|simpy)"
#: Three engine names quoted in a row, as a full list or set of them would hold them, or the
#: install check's sentence naming them. Two (a subset, the Phase 1 pair) are allowed.
LITERAL = re.compile(rf'"{_NAME}",\s*"{_NAME}",\s*"{_NAME}"|engines {_NAME}, {_NAME}, ')


def test_the_engine_names_come_from_the_entry_points() -> None:
    assert ENGINE_NAMES == sorted(ENGINE_NAMES)
    assert {"highs", "simpy"} <= set(ENGINE_NAMES)


def test_no_test_lists_the_engines_itself() -> None:
    found = [
        f"{path.relative_to(TESTS)}:{number}"
        for path in sorted(TESTS.rglob("*.py"))
        if path.name not in {"engine_names.py", "test_engine_names.py"}
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1)
        if LITERAL.search(line)
    ]
    assert found == []


def test_the_check_sees_a_literal_list() -> None:
    assert LITERAL.search('assert names == ["highs", "mesa", "simpy"]')
    assert LITERAL.search('f"engines highs, mesa, simpy; "')
    assert not LITERAL.search('assert PHASE_1_ENGINES == ("highs", "simpy")')
    assert not LITERAL.search('adapters["simpy"]')
