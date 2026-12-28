"""Which build of Ithax made a run (#1137)."""

from __future__ import annotations

import pytest

from ithax import __version__
from ithax.code_digest import code_sha256
from ithax.service.made_by import made_by


def test_a_run_of_this_build_says_so() -> None:
    manifest = {"product_version": __version__, "code_sha256": code_sha256()}
    assert made_by(manifest) == {**manifest, "this_build": True}


@pytest.mark.parametrize(
    ("manifest", "version", "digest"),
    [
        # The same version between two releases, and other code.
        ({"product_version": __version__, "code_sha256": "0" * 64}, __version__, "0" * 64),
        ({"product_version": "0.2.0a2"}, "0.2.0a2", None),
        ({"product_version": 3, "code_sha256": ["x"]}, None, None),
        ({"product_version": "", "code_sha256": ""}, None, None),
        ({}, None, None),
    ],
)
def test_a_run_of_another_build_or_of_none_recorded_is_not_this_builds(
    manifest: dict[str, object], version: str | None, digest: str | None
) -> None:
    assert made_by(manifest) == {
        "product_version": version,
        "code_sha256": digest,
        "this_build": False,
    }
