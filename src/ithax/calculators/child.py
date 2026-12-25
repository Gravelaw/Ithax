"""The child process that works out a calculator that wraps an engine (#780).

``python -I -m ithax.calculators.child --memory N --cpu S`` limits itself first
(``bounded_child.limit_self``), reads the JSON object ``{"kind", "inputs"}`` on standard input and
writes ``{"answer", "issues"}``. Any other end is ``bounded.calculate_in_child``'s refusal.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import BinaryIO

from ithax.calculators import CALCULATORS
from ithax.model.bounded_child import limit_self
from ithax.strict_json import json_text, read_json

__all__ = ["main"]

#: What of an issue the parent makes it from again.
_PARTS = ("code", "component", "path", "message", "hint")


def main(
    argv: Sequence[str],
    source: BinaryIO,
    sink: BinaryIO,
    limit: Callable[[int, int], None] = limit_self,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m ithax.calculators.child")
    parser.add_argument("--memory", type=int, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    options = parser.parse_args(argv)
    limit(options.memory, options.cpu)
    asked = read_json(source.read())
    assert isinstance(asked, dict)
    done = CALCULATORS[asked["kind"]].calculate_here(asked["inputs"])
    told = {
        "answer": None if done.answer is None else asdict(done.answer),
        "issues": [{part: getattr(issue, part) for part in _PARTS} for issue in done.issues],
    }
    sink.write(json_text(told, ascii_only=True, compact=True).encode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
