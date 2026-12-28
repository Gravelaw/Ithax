"""Which build of Ithax made a run, for Results to say (spec 3 "Endpoints", ``GET .../summary``;
#1137)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ithax.code_digest import code_sha256

__all__ = ["made_by"]


def made_by(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """``{product_version, code_sha256, this_build}`` of the run whose ``manifest`` this is: the
    version and the digest of the code as it recorded them, ``None`` where it recorded none (one
    made before #1019 has no digest), and whether that code is this build's. Two builds between
    two releases have one version, so the digest decides."""
    version, digest = (_text(manifest.get(key)) for key in ("product_version", "code_sha256"))
    return {
        "product_version": version,
        "code_sha256": digest,
        "this_build": digest == code_sha256(),
    }


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
