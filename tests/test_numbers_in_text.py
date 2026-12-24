"""A count in a text people read has thousands separators (#748): "1,048,576 records".

Python's own ``,`` format (``f"{count:,} records"``) is the one way; the interface's is
``ui/src/components/counts.ts``, with a check of its own beside it. This test finds an f-string
in ``src`` that puts a value with no format before a counted noun. A number that is not a count
stays as written: a value of the model file, or one the user types into it, is shown as the
file holds it, and a line, column or item number names a place."""

import ast
import re
from pathlib import Path

import ithax

SRC = Path(ithax.__file__).resolve().parent

COUNTED = re.compile(
    r" (more(?! than)|others?|bytes?|records?|rows?|cells?|characters?|digits?|errors?|warnings?"
    r"|problems?|issues?|issue\(s\)|scenarios|replications?|settings|solves|runs|words|sheets|events)\b"
)


def bare_counts(source: str) -> list[int]:
    """The lines of ``source`` with an unformatted value before a counted noun."""
    found = []
    for text in ast.walk(ast.parse(source)):
        if not isinstance(text, ast.JoinedStr):
            continue
        for value, after in zip(text.values, text.values[1:], strict=False):
            if (
                isinstance(value, ast.FormattedValue)
                and value.format_spec is None
                and isinstance(after, ast.Constant)
                and COUNTED.match(str(after.value))
            ):
                found.append(value.lineno)
    return sorted(found)


def test_a_count_in_a_text_has_thousands_separators() -> None:
    bare = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        for line in bare_counts(path.read_text(encoding="utf-8"))
    ]
    assert bare == []


def test_bare_counts_finds_a_count_without_its_format_only() -> None:
    source = (
        'a = f"{count} more errors"\n'
        'b = f"{count:,} more errors"\n'
        'c = f"more than {MAX_CELLS} cells" f", {rows} rows"\n'
        'd = f"column {number} of {name}"\n'
        'e = f"{word}records"\n'
    )
    assert bare_counts(source) == [1, 3, 3]
