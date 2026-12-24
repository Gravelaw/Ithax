"""One sentence per line in a Markdown document, without changing a word (#578).

A paragraph kept on one line hides what a change replaced, and any two changes to it conflict.
``reflow`` puts each sentence of a paragraph, list item or quotation on a line of its own, and
``join`` puts them back, so ``join(reflow(text)) == join(text)``. Both leave headings, table
rows, code blocks and blank lines as they are. A line break inside a paragraph is shown as a
space, so the rendered document is the same.

A sentence ends at ``.``, ``!`` or ``?`` before a space, but not inside a code span, a link,
parentheses or quotation marks, nor after an abbreviation. A bold label that opens a paragraph
(``**Rows.**``) stays with its first sentence. A split that would start a list, a heading or
another block is not made.

Usage: ``python scripts/reflow_specs.py [--join] <file>...`` rewrites the files;
``tests/test_docs.py`` checks that specs 1 to 4 keep the form.
"""

import argparse
import re
from pathlib import Path

FENCE = re.compile(r"\s*(?:```|~~~)")
#: The start of a line's text: quotation marks and a list marker, with their spaces.
PREFIX = re.compile(r"((?:> ?)*)( *(?:(?:[-*+]|\d{1,9}[.)]) +)?)")
#: Text that would open a block, or stay one, at the start of a line.
BLOCK = re.compile(
    r"[-*+](?: |$)|\d{1,9}[.)](?: |$)|#{1,6}(?: |$)|[>|<]|```|~~~|=+$|-+$|\[[^]]+\]:"
)
#: A line that is no part of a paragraph: a heading, a table row, HTML or a rule.
NOT_TEXT = re.compile(r"#{1,6}(?: |$)|[|<]|[-*_= ]+$")
CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
LINK = re.compile(r"\[[^\[\]]*\]\([^()\s]*\)")
QUOTATION = re.compile(r'(?<![\w"])"[^"]*"(?!\w)|“[^“”]*”')
LABEL = re.compile(r"\*\*[^*]+\*\*")
END = re.compile(r"(?<!\.\.)[.!?][)\]\"”*_]* (?=\S)")
ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|vs|cf|al|approx|pp?|Figs?|Eqs?|Secs?|Dr|St)\. $")
NUMBER_SIGN = re.compile(r"\bNo\. $")


def _masked(text: str) -> str:
    """``text`` with what holds no sentence end written over with ``x``, at the same length;
    the end of a quotation or of parentheses stays, since a sentence may end there."""

    def cover(match: re.Match[str]) -> str:
        return "x" * len(match[0])

    def cover_quotation(match: re.Match[str]) -> str:
        words = match[0]
        ended = words[-2] in ".!?"
        return "x" * (len(words) - 2) + words[-2:] if ended else "x" * len(words)

    text = LINK.sub(cover, CODE.sub(cover, text))
    text = QUOTATION.sub(cover_quotation, text)
    opened: list[int] = []
    letters = list(text)
    for place, letter in enumerate(text):
        if letter == "(":
            opened.append(place)
        elif letter == ")" and opened:
            start = opened.pop()
            keep = place - 1 if text[place - 1] in ".!?" else place
            letters[start:keep] = "x" * (keep - start)
    return "".join(letters)


def sentences(text: str) -> list[str]:
    """The sentences of one paragraph written on one line; joined by spaces they are ``text``."""
    masked = _masked(text)
    label = LABEL.match(text)
    found: list[str] = []
    start = 0
    for match in END.finditer(masked):
        end = match.end()
        before, after = masked[start:end], text[end:]
        closed_inside = match[0][1:2] in (")", '"', "”")
        if (
            (label and end <= label.end() + 1)
            or ABBREVIATION.search(before)
            or (NUMBER_SIGN.search(before) and after[0].isdigit())
            or (closed_inside and after[0].islower())
            or BLOCK.match(after)
        ):
            continue
        found.append(text[start : end - 1])
        start = end
    return [*found, text[start:]]


def _parts(line: str) -> tuple[str, str, str]:
    """A line's quotation marks, its indent with its list marker, and its text."""
    match = PREFIX.match(line)
    assert match is not None  # every part of PREFIX may be empty
    return match[1], match[2], line[match.end() :]


def _is_text(line: str) -> bool:
    """Whether ``line``, outside a code block, holds a sentence that may be split or joined."""
    text = _parts(line)[2]
    return bool(text) and not NOT_TEXT.match(text)


def join(text: str) -> str:
    """``text`` with each paragraph, list item and quotation's paragraph on one line."""
    lines: list[str] = []
    in_code = False
    open_paragraph = False
    for line in text.split("\n"):
        if FENCE.match(line):
            in_code = not in_code
            open_paragraph = False
            lines.append(line)
            continue
        quote, marker, words = _parts(line)
        is_text = not in_code and _is_text(line)
        if is_text and open_paragraph and not marker.strip() and quote == _parts(lines[-1])[0]:
            lines[-1] += " " + words
        else:
            lines.append(line)
        open_paragraph = is_text
    return "\n".join(lines)


def reflow(text: str) -> str:
    """``text`` with one sentence per line, each under the first one's text."""
    lines: list[str] = []
    in_code = False
    for line in join(text).split("\n"):
        if FENCE.match(line):
            in_code = not in_code
        elif not in_code and _is_text(line):
            quote, marker, words = _parts(line)
            first, *others = sentences(words)
            lines.append(quote + marker + first)
            lines.extend(quote + " " * len(marker) + other for other in others)
            continue
        lines.append(line)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Write Markdown files one sentence per line.")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--join", action="store_true", help="one paragraph per line instead")
    options = parser.parse_args()
    for path in options.files:
        text = path.read_text(encoding="utf-8")
        path.write_text(join(text) if options.join else reflow(text), encoding="utf-8")


if __name__ == "__main__":
    main()
