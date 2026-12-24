"""Writes ``tests/fixtures/sd_rename_cases.json`` from the service's own rename inside a
system dynamics expression (``ithax.model.sd_expressions.renamed``; #642).

The interface's port (``ui/src/canvas/sdExpression.ts``) must give the same result on every
case, and ``tests/model/test_sd_rename_cases.py`` checks that the file is what this script
writes now. So a change to the service's grammar fails until the file is written again and
the port agrees with it. Run ``.venv/bin/python scripts/sd_rename_cases.py`` to write it.

The cases are the named ones below, one or more for each grammar rule, and a generated
batch: every sequence of up to three tokens from ``ALPHABET``, joined by spaces.
Enumeration rather than random draws keeps the batch the same on every run.

With ``--answer`` it writes no file: it reads a JSON list of ``{text, old, new}`` from its
standard input and prints the list of the service's results. That is the service's side of the
comparison on random texts (``ui/src/canvas/sdExpression.generated.test.ts``; #653).
"""

from __future__ import annotations

import itertools
import sys
from collections.abc import Sequence
from pathlib import Path

from ithax.files import atomic_write
from ithax.model.sd_expressions import MAX_DEPTH, renamed
from ithax.strict_json import encode_json, read_json

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "sd_rename_cases.json"

#: The tokens the generated batch joins: names (the renamed one, a longer one), a parameter,
#: ``time``, a number, every operator and bracket, a function's opening, and a comma.
ALPHABET = ("a", "ab", "$a", "time", "1", "+", "-", "*", "/", "^", "(", ")", "min(", ",")


def _nested(opening: str, closing: str, levels: int) -> str:
    return opening * levels + "a" + closing * levels


def named() -> list[tuple[str, str, str, str]]:
    """Each named case: its name, the text, the old name and the new one."""
    deep, deeper = MAX_DEPTH, MAX_DEPTH + 1
    return [
        ("a name", "a + 1", "a", "c"),
        ("every use, spliced in place", "a*a +  a", "a", "c"),
        ("a longer name that starts with the old one is not it", "ab + a_b + ba + a", "a", "c"),
        ("a parameter of the same name is not the block", "$a + a", "a", "c"),
        ("time is not a block", "time + a", "time", "c"),
        ("a function's name is not a block", "min(a, max(a, 2))", "min", "c"),
        ("inside a call and its arguments", "min(a, max(a, 2))", "a", "c"),
        ("inside if_then_else's comparison", "if_then_else(a >= 2, a, 0)", "a", "c"),
        ("a power binds to the right", "a ^ -a ^ 2", "a", "c"),
        ("a number with an exponent", "1.5e3 * a", "a", "c"),
        ("an incomplete sum does not parse", "a +", "a", "c"),
        ("an unknown function does not parse", "foo(a)", "a", "c"),
        ("a wrong number of arguments does not parse", "min(a)", "a", "c"),
        ("a comparison outside if_then_else does not parse", "a < 2", "a", "c"),
        ("if_then_else without a comparison does not parse", "if_then_else(a, 1, 2)", "a", "c"),
        ("an upper-case letter does not parse", "A + a", "a", "c"),
        ("a leading zero does not parse", "01 + a", "a", "c"),
        ("a number too large does not parse", "1e999 + a", "a", "c"),
        ("an unclosed bracket does not parse", "(a + 1", "a", "c"),
        ("32 levels of brackets parse", _nested("(", ")", deep), "a", "c"),
        ("33 levels of brackets do not parse", _nested("(", ")", deeper), "a", "c"),
        ("32 unary minuses parse", "-" * deep + "a", "a", "c"),
        ("33 unary minuses do not parse", "-" * deeper + "a", "a", "c"),
        ("32 powers parse", "a" + "^a" * deep, "a", "c"),
        ("33 powers do not parse", "a" + "^a" * deeper, "a", "c"),
        ("32 nested calls parse", _nested("abs(", ")", deep), "a", "c"),
        ("33 nested calls do not parse", _nested("abs(", ")", deeper), "a", "c"),
        ("32 levels mixing kinds parse", _nested("-(abs(", "))", deep // 3) + "^a", "a", "c"),
        ("an empty text does not parse", "", "a", "c"),
        ("Python's spaces: NEL and the separators U+001C to U+001F", "a\x85+\x1c a\x1f", "a", "c"),
        ("a no-break space is a space", "a\u00a0+ a", "a", "c"),
        ("a byte order mark is not a space", "\ufeffa + a", "a", "c"),
        ("a name followed by a bracket that is not a function", "a(1)", "a", "c"),
        ("time called as a function does not parse", "time(a)", "a", "c"),
        ("a renamed block named in a parameter-like word", "$aa + aa", "aa", "cc"),
        ("division and subtraction", "a / 2 - a", "a", "c"),
        ("exp, ln and abs", "exp(a) + ln(a) + abs(-a)", "a", "c"),
        ("each comparison: ==", "if_then_else(a == 1, a, 2)", "a", "c"),
        ("each comparison: !=", "if_then_else(a != a, 1, a)", "a", "c"),
        ("each comparison: <=", "if_then_else(a <= 1, 1, 2)", "a", "c"),
        ("each comparison: >", "if_then_else(a > 1, 1, 2)", "a", "c"),
        ("each comparison: <", "if_then_else(a < 1, 1, 2)", "a", "c"),
        ("a character no token starts with does not parse", "a % 2", "a", "c"),
        ("a trailing comma does not parse", "min(a, 2,)", "a", "c"),
        ("a call with no argument does not parse", "exp()", "a", "c"),
        ("a decimal needs digits after its point", "1. + a", "a", "c"),
        ("an exponent with a sign", "2e-3 * a + 2E+3", "a", "c"),
    ]


def generated() -> list[tuple[str, str, str, str]]:
    """Every sequence of one to three tokens of ``ALPHABET``, joined by spaces."""
    found: list[tuple[str, str, str, str]] = []
    for length in (1, 2, 3):
        for tokens in itertools.product(ALPHABET, repeat=length):
            text = " ".join(tokens)
            found.append((f"generated: {text}", text, "a", "c"))
    return found


def cases() -> dict[str, object]:
    """The fixture: each case with the service's result."""
    return {
        "cases": [
            {"name": name, "text": text, "old": old, "new": new, "renamed": renamed(text, old, new)}
            for name, text, old, new in [*named(), *generated()]
        ]
    }


def answers(asked: bytes) -> list[str]:
    """The service's result for each ``{text, old, new}`` of the JSON list ``asked``."""
    cases = read_json(asked)
    assert isinstance(cases, list)
    return [renamed(case["text"], case["old"], case["new"]) for case in cases]


def main(arguments: Sequence[str] = ()) -> int:
    if list(arguments) == ["--answer"]:
        sys.stdout.buffer.write(encode_json(answers(sys.stdin.buffer.read())))
        return 0
    atomic_write(FIXTURE, encode_json(cases()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
