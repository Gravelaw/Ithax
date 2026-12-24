"""Property: whatever the package's licence list holds, ``GET /v1/licences`` lists every
installed package with text for each field and never raises (P6; review of PR #203, where
an empty distribution name raised ``ValueError``).

What is installed does not change between examples, so they share one read of each package's
metadata (#667): ``listing`` reads it once a call (#670), and it is most of what 2,000 examples
would take."""

import functools
import json
import os
import sys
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
from ithax.service.licences import listing
from properties.documents import check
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


_look_up = licences._installed


@functools.cache
def _installed_once(name: str) -> metadata.Distribution | None:
    """The product's own look-up of ``name``, kept for the next example that asks for it."""
    return _look_up(name)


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


#: The files of an installed package that the listing reads, with any bytes and with lines of
#: the fields it asks for.
_LINES = st.lists(
    st.builds(
        lambda field, value: field + b": " + value,
        st.sampled_from([b"Name", b"Version", b"Author", b"Author-email", b"Requires-Dist"]),
        st.one_of(
            st.binary(max_size=20),
            st.sampled_from([b"", b"numpy; python_version ~= 'x'", b"x[y]; extra == 'z'", b"@"]),
            st.sampled_from([b"(" * 1500 + b")" * 1500, b"a:" * 1500]),  # nested addresses
        ),
    ),
    max_size=5,
).map(b"\n".join)
_RECORD_LINES = st.lists(
    st.sampled_from([b"broken-1.0.dist-info/LICENSE,,", b"a\0b,,", b"x,,1x", b'"', b"\xff"]),
    max_size=3,
).map(b"\n".join)


@settings(max_examples=examples(60, at_most=2000), deadline=None)
@given(
    st.fixed_dictionaries(
        {},
        optional={
            "METADATA": st.one_of(_LINES, st.binary(max_size=200)),
            "RECORD": st.one_of(_RECORD_LINES, st.binary(max_size=200)),
            "requires.txt": st.binary(max_size=200),
            "LICENSE": st.binary(max_size=200),
        },
    )
)
def test_any_installed_package_is_listed(files: dict[str, bytes]) -> None:
    """#743: a package with no name, or whose metadata is not UTF-8, ended the listing."""
    with tempfile.TemporaryDirectory() as site, mock.patch.object(sys, "path", [site, *sys.path]):
        folder = Path(site) / "broken-1.0.dist-info"
        folder.mkdir()
        for name, content in files.items():
            (folder / name).write_bytes(content)
        found = licences._installed("broken")
        assert found is not None
        with mock.patch.object(
            licences,
            "_installed",
            lambda name: found if licences.normalise(name) == "broken" else _installed_once(name),
        ):
            body = listing(STATE, {"distributions": {"broken": {}}})
    assert _texts(body["packages"])
    assert {row["name"] for row in body["packages"]} >= {"numpy", "simpy"}
    json.dumps(body, allow_nan=False).encode()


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
    check("licences.json", raw)
