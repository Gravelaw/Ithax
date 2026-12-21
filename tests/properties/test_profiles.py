"""The Hypothesis profiles set no deadline, so a slow or loaded machine does not fail a
property on time alone (``profiles.py``; M21 stabilisation, where a local run of
``scripts/check.sh`` under load once failed on the default 200 ms deadline)."""

import pytest
from hypothesis import settings

from properties.profiles import LONG_PROFILES, PROFILE


@pytest.mark.parametrize("name", ["ci", "local", *LONG_PROFILES])
def test_no_profile_sets_a_deadline(name: str) -> None:
    assert settings.get_profile(name).deadline is None


def test_the_loaded_profile_sets_no_deadline() -> None:
    if PROFILE not in {"ci", "local", *LONG_PROFILES}:
        pytest.skip(f"HYPOTHESIS_PROFILE names {PROFILE}, a profile profiles.py does not set")
    assert settings.default is not None
    assert settings.default.deadline is None
