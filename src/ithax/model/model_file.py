"""The size limit of a ``model.json`` (spec 3 "Service rules", "What an input may cost";
#564): the one bounded reader of such a file, and the one check of a model about to be
written, for the service and for ``ithax.runs``.

A file is judged by its own size, whoever wrote it; a model to be written by the size of
the bytes to be written (``encode_json``, indented), so no file is written that would not
be read. The two differ: a compact file under the limit can be over it once
indented, and it still loads (review of PR #657). A chain's member comes from such a file
and is written by the product, so it is written compact when only that fits
(``member_file``).
"""

from __future__ import annotations

from pathlib import Path

from ithax.files import open_read
from ithax.model.issues import Issue
from ithax.strict_json import TooMuchJSON, encode_json, json_text

__all__ = [
    "MAX_MODEL_BYTES",
    "ModelFileTooLarge",
    "member_file",
    "model_bytes",
    "read_model_file",
    "too_large_to_write",
]

#: The most a ``model.json`` may hold (proposed).
MAX_MODEL_BYTES = 8 * 2**20


class ModelFileTooLarge(ValueError):
    """The ``model.json`` holds more than ``MAX_MODEL_BYTES``."""


def read_model_file(path: Path) -> bytes:
    """The bytes of the ``model.json`` at ``path``, read no further than one byte past the
    limit; ``ModelFileTooLarge`` past it, ``OSError`` when it cannot be read."""
    with open_read(path) as file:
        raw = file.read(MAX_MODEL_BYTES + 1)
    if len(raw) > MAX_MODEL_BYTES:
        raise ModelFileTooLarge
    return raw


def too_large_to_write(data: bytes) -> Issue | None:
    """The E100 issue of ``data``, a model as it would be written, when it is over
    the limit."""
    return None if len(data) <= MAX_MODEL_BYTES else too_large()


def model_bytes(document: object) -> bytes | Issue:
    """The ``model.json`` of ``document``, indented, or the E100 issue when it would be over
    the limit, found without making the whole of it (#1104)."""
    try:
        return encode_json(document, MAX_MODEL_BYTES)
    except TooMuchJSON:
        return too_large()


def too_large() -> Issue:
    """The E100 issue of a model over the limit."""
    return Issue(
        code="E100",
        component=None,
        path="",
        message="The model cannot be stored: as model.json it would hold more than "
        f"{MAX_MODEL_BYTES // 2**20} MiB.",
        hint="Make the model smaller, such as by moving a large table into a data file, or, for "
        "routing, by giving only the ways between neighbours.",
    )


def member_file(document: object) -> bytes | Issue:
    """The ``model.json`` of a chain's member: indented as every other, or without spaces
    when only that is within the limit; the E100 issue when neither is."""
    data = model_bytes(document)
    if isinstance(data, bytes):
        return data
    line = (json_text(document, compact=True) + "\n").encode("utf-8")
    return too_large_to_write(line) or line
