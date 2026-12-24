"""Folders nested deeper than Python 3.12's ``shutil.rmtree`` can remove (review of #721)."""

import sys
from pathlib import Path

__all__ = ["DEEP", "deep_folder"]

#: More levels than Python takes calls; as one-letter names, still within a path's 4,096 bytes.
DEEP = sys.getrecursionlimit() + 200


def deep_folder(top: Path, levels: int) -> Path:
    """Makes ``top`` with ``levels`` folders inside each other; the deepest one."""
    top.mkdir(parents=True)
    deepest = top
    for _ in range(levels):  # ``mkdir(parents=True)`` calls itself once a level
        deepest = deepest / "d"
        deepest.mkdir()
    return deepest
