"""The panes' limits are the design tokens' (#714; ``docs/design/tokens.json``)."""

from pathlib import Path

from ithax.service.pane_settings import MAX_HEIGHT_REM, PANE_LIMITS
from ithax.strict_json import read_json_object_file

TOKENS = Path(__file__).resolve().parents[2] / "docs" / "design" / "tokens.json"


def test_the_limits_are_the_tokens() -> None:
    panes = read_json_object_file(TOKENS)["panes"]
    assert set(panes) == set(PANE_LIMITS)
    for name, token in panes.items():
        limits = PANE_LIMITS[name]
        assert f"{limits.smallest:g}rem" == token["min"]
        # The problems list's largest is a share of its column, which the service cannot see.
        largest = f"{limits.largest:g}rem" if name != "problems" else token["max"]
        assert largest == token["max"]
    assert panes["problems"]["max"] == "50%"
    assert PANE_LIMITS["problems"].largest == MAX_HEIGHT_REM
