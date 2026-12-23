"""PySD's requirements as installed (#436; ``docs/decisions/2026-12-06-pysd-dependency.md``).
What PySD and Mesa do on their own is in ``tests/canaries/`` (#572)."""

import importlib.util

import pytest


@pytest.mark.parametrize("name", ["odfpy", "python_calamine", "pyxlsb", "xlrd", "xlsxwriter"])
def test_pandas_excel_readers_are_not_installed(name: str) -> None:
    """PySD declares ``pandas[excel]``; ``pyproject.toml`` takes pandas without the extra."""
    assert importlib.util.find_spec(name) is None


def test_chardet_is_a_0bsd_release() -> None:
    from importlib.metadata import version

    assert int(version("chardet").split(".")[0]) >= 7
