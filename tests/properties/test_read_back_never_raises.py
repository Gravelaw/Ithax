"""Property: a file the product reads back gives defaults, issues or ``None``, never an
exception, whatever it holds (P6; #99). Covers ``settings.json`` (read by the service for
``GET /v1/settings``) and a run's ``manifest.json``, through the shared harness (#568)."""

import json

from hypothesis import given
from hypothesis import strategies as st

from properties.documents import check
from properties.strategies import JSON_VALUES


def _contents() -> st.SearchStrategy[bytes]:
    """Any bytes, any JSON value (NaN included), or an object with hostile values."""
    as_json = JSON_VALUES.map(lambda value: json.dumps(value).encode("utf-8"))
    objects = st.dictionaries(st.text(max_size=12), JSON_VALUES, max_size=6).map(
        lambda value: json.dumps(value).encode("utf-8")
    )
    return st.one_of(st.binary(max_size=200), as_json, objects)


@given(_contents())
def test_any_settings_file_reads_as_settings(raw: bytes) -> None:
    check("settings.json", raw)


@given(_contents())
def test_any_manifest_reads_as_a_run_or_none(raw: bytes) -> None:
    check("manifest.json", raw)
