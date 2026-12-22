"""The size limit of a ``model.json`` (spec 3 "Service rules", "What an input may cost";
#564): the one place the service reads such a file, and the one check of a model it is
about to write.

A file is judged by its own size, whoever wrote it; a model to be written by the size of
the bytes the service writes (``encode_json``, indented), so the service never writes a
file it would not read. The two differ: a compact file under the limit can be over it once
indented, and it still loads (review of PR #657).
"""

from __future__ import annotations

from pathlib import Path

from ithax.model.issues import Issue
from ithax.service.body_limit import MAX_MODEL_BYTES

__all__ = ["ModelFileTooLarge", "read_model_file", "too_large_to_write"]


class ModelFileTooLarge(ValueError):
    """The ``model.json`` holds more than ``MAX_MODEL_BYTES``."""


def read_model_file(path: Path) -> bytes:
    """The bytes of the ``model.json`` at ``path``, read no further than one byte past the
    limit; ``ModelFileTooLarge`` past it, ``OSError`` when it cannot be read."""
    with path.open("rb") as file:
        raw = file.read(MAX_MODEL_BYTES + 1)
    if len(raw) > MAX_MODEL_BYTES:
        raise ModelFileTooLarge
    return raw


def too_large_to_write(data: bytes) -> Issue | None:
    """The E100 issue of ``data``, a model as the service would write it, when it is over
    the limit."""
    if len(data) <= MAX_MODEL_BYTES:
        return None
    return Issue(
        code="E100",
        component=None,
        path="",
        message="The model cannot be stored: as model.json it would hold more than "
        f"{MAX_MODEL_BYTES // 2**20} MiB.",
        hint="Make the model smaller, such as by moving a large table into a data file.",
    )
