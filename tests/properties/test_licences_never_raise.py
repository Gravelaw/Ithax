"""Property: whatever the package's licence list holds, ``GET /v1/licences`` lists every
installed package with text for each field and never raises (P6; review of PR #203, where
an empty distribution name raised ``ValueError``).

What is installed does not change between examples, so they share one read of each package's
metadata (#667): ``listing`` parses it about seven times per package and call, and 2,000
examples of that passed the nightly run's 10-minute limit for one test."""

import functools
import json
import os
import tempfile
from collections import Counter
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.service import licences
from ithax.service.licences import licence_record, listing
from properties.profiles import examples
from properties.strategies import HOSTILE_STRINGS, JSON_VALUES

#: Lists shaped like the real one, with hostile names and values in every place.
RECORDS = st.fixed_dictionaries(
    {},
    optional={
        "distributions": st.one_of(
            JSON_VALUES, st.dictionaries(HOSTILE_STRINGS, JSON_VALUES, max_size=5)
        ),
        "python": JSON_VALUES,
        "crates": JSON_VALUES,
    },
)
#: The state ``listing`` reads: no adapters.
STATE: Any = SimpleNamespace(adapters={})


class _ReadOnce(metadata.Distribution):
    """An installed distribution whose metadata is parsed once."""

    def __init__(self, installed: metadata.Distribution) -> None:
        self._installed = installed
        self._metadata = installed.metadata

    @property
    def metadata(self) -> metadata.PackageMetadata:
        return self._metadata

    def read_text(self, filename: str) -> str | None:
        return self._installed.read_text(filename)

    def locate_file(self, path: str | os.PathLike[str]) -> Any:
        return self._installed.locate_file(path)


_look_up = licences._installed


@functools.cache
def _installed_once(name: str) -> metadata.Distribution | None:
    """The product's own look-up of ``name``, kept for the next example that asks for it."""
    found = _look_up(name)
    return None if found is None else _ReadOnce(found)


def _listing(record: dict[str, Any]) -> dict[str, Any]:
    """``listing`` for ``record``, with the installed packages' metadata read once."""
    with mock.patch.object(licences, "_installed", _installed_once):
        return listing(STATE, record)


def _texts(rows: list[dict[str, Any]]) -> bool:
    return all(isinstance(value, str) for row in rows for value in row.values())


# Each example builds the whole listing, so at most 2,000 at night (#340).
@settings(max_examples=examples(60, at_most=2000), deadline=None)
@given(RECORDS)
def test_any_licence_list_gives_a_listing(record: dict[str, Any]) -> None:
    body = _listing(record)
    assert {row["name"] for row in body["packages"]} >= {"numpy", "simpy"}
    assert _texts(body["packages"]) and _texts(body["crates"]) and _texts(body["python"]["bundled"])


def test_examples_share_one_read_of_each_packages_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The nightly run's cost does not grow with examples times packages (#667)."""
    expected = listing(STATE, {})
    reads: Counter[str] = Counter()
    read_text = metadata.PathDistribution.read_text

    def counted(self: metadata.PathDistribution, filename: str | os.PathLike[str]) -> str | None:
        if filename == "METADATA":
            reads[str(self._path)] += 1
        return read_text(self, filename)

    monkeypatch.setattr(metadata.PathDistribution, "read_text", counted)
    _installed_once.cache_clear()
    records: list[dict[str, Any]] = [{}, *({"distributions": {name: {}}} for name in ("", "numpy"))]
    for record in records:
        assert _listing(record)["packages"] == expected["packages"]
    assert len(reads) >= len(expected["packages"])
    assert set(reads.values()) == {1}, reads.most_common(3)


@settings(max_examples=examples(60), deadline=None)
@given(st.one_of(st.binary(max_size=200), JSON_VALUES.map(lambda v: json.dumps(v).encode())))
def test_any_licence_file_reads_as_an_object(raw: bytes) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "licences.json"
        path.write_bytes(raw)
        assert isinstance(licence_record(path), dict)
