"""Property: no content makes a reader raise, for every kind of document the product reads
(#568; P6). The kinds, and what counts as an answer for each, are ``documents.KINDS``."""

import dataclasses
import json
import re
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from properties.documents import KINDS, MAY_LACK, DocumentKind, as_json
from properties.hostile_files import Packing
from properties.last_input import keep
from properties.profiles import examples
from properties.strategies import (
    JSON_VALUES,
    all_paths,
    each_change_beside_an_empty_list,
    each_single_change,
    with_changes,
)

NAMES = sorted(KINDS)


def _changed_documents(documents: list[Any]) -> st.SearchStrategy[bytes]:
    """A valid document with one to three of its places replaced (each place removed, and set to
    each fixed value, is ``test_no_single_change_makes_a_reader_raise``)."""
    places = [(at, path) for at, document in enumerate(documents) for path in all_paths(document)]

    def of(at: int) -> st.SearchStrategy[bytes]:
        here = st.sampled_from([path for number, path in places if number == at] or [()])
        changes = st.lists(st.tuples(here, JSON_VALUES), min_size=1, max_size=3)
        return changes.map(lambda made: as_json(with_changes(documents[at], made)))

    return st.integers(0, len(documents) - 1).flatmap(of)


#: One change to the bytes: flip one byte, cut the end off, insert a byte, repeat a part, or
#: write another number for the next one written in digits.
_CHANGE = ("flip", "cut", "insert", "repeat", "number")
_BYTE_CHANGES = st.lists(
    st.tuples(st.sampled_from(_CHANGE), st.floats(0, 1, exclude_max=True), st.integers(1, 255)),
    min_size=1,
    max_size=4,
)
_NUMBERS = (b"0", b"-1", b"1048577", b"2147483648", b"9" * 20, b"9" * 5000, b"1e999", b"")


def _with_byte_changes(raw: bytes, changes: list[tuple[str, float, int]]) -> bytes:
    data = bytearray(raw)
    for change, where, value in changes:
        place = int(where * len(data))
        if change == "flip" and data:
            data[place] ^= value
        elif change == "cut":
            del data[place:]
        elif change == "insert":
            data[place:place] = bytes([value])
        elif change == "repeat":
            data[place:place] = data[place : place + value]
        elif change == "number" and (found := re.search(rb"[0-9]+", data[place:])):
            start, end = found.span()
            data[place + start : place + end] = _NUMBERS[value % len(_NUMBERS)]
    return bytes(data)


def _with_changes_inside(
    packing: Packing, raw: bytes, which: int, changes: list[tuple[str, float, int]]
) -> bytes:
    """``raw`` with one of its parts changed, closed again so that a reader looks at it."""
    parts = packing.opened(raw)
    name = list(parts)[which % len(parts)]
    return packing.closed({**parts, name: _with_byte_changes(parts[name], changes)})


def _json_documents(valid: tuple[bytes, ...]) -> list[Any]:
    """``valid`` decoded; empty for a kind that is not JSON."""
    try:
        return [json.loads(raw) for raw in valid]
    except ValueError:
        return []


def contents(kind: DocumentKind) -> st.SearchStrategy[bytes]:
    """Any bytes, any JSON, and each valid document of ``kind`` with hostile values or changed
    bytes; for a container, most often with changed bytes inside one of its parts."""
    valid = kind.valid()
    kinds = [
        st.binary(max_size=200),
        JSON_VALUES.map(as_json),
        st.builds(_with_byte_changes, st.sampled_from(valid), _BYTE_CHANGES),
    ]
    if kind.packing is not None:
        inside = st.builds(
            _with_changes_inside,
            st.just(kind.packing),
            st.sampled_from(valid),
            st.integers(0, 255),
            _BYTE_CHANGES,
        )
        return st.one_of(*kinds, inside, inside, inside, inside)
    documents = _json_documents(valid)
    if not documents:
        return st.one_of(kinds)
    changed = _changed_documents(documents)
    return st.one_of(*kinds, changed, changed)


@pytest.mark.parametrize("name", NAMES)
def test_a_valid_document_is_accepted(name: str) -> None:
    """Else the property below would try only refusals."""
    kind = KINDS[name]
    assert [kind.read(raw) for raw in kind.valid()] == [True] * len(kind.valid())


@pytest.mark.parametrize("name", NAMES)
def test_no_content_makes_a_reader_raise(name: str) -> None:
    kind = KINDS[name]

    @settings(max_examples=examples(kind.examples, at_most=kind.at_most), deadline=None)
    @given(contents(kind))
    def reads(raw: bytes) -> None:
        keep(raw)
        assert kind.read(raw) in (True, False)

    reads()


JSON_KINDS = [name for name in NAMES if _json_documents(KINDS[name].valid())]


@pytest.mark.parametrize("name", JSON_KINDS)
def test_no_single_change_makes_a_reader_raise(name: str) -> None:
    """Every place of every valid document removed, and set to each fixed value: a loader that
    takes one key for granted fails here on every run, not by chance (review of PR #689)."""
    kind = KINDS[name]
    for document in _json_documents(kind.valid()):
        for change, changed in each_single_change(document):
            raw = as_json(changed)
            keep(raw)
            try:
                assert kind.read(raw) in (True, False)
            except Exception as error:
                error.add_note(f"{name}: {change}")
                raise


@pytest.mark.parametrize("name", ["agent model", "indexed model"])
def test_no_change_beside_an_empty_list_makes_the_loader_raise(name: str) -> None:
    """The kinds whose messages list what the file itself lists: a population's states, a
    set's members (#495, #500, #742). Two changes at once are too many for every kind."""
    kind = KINDS[name]
    for document in _json_documents(kind.valid()):
        for change, changed in each_change_beside_an_empty_list(document):
            raw = as_json(changed)
            keep(raw)
            try:
                assert kind.read(raw) in (True, False)
            except Exception as error:
                error.add_note(f"{name}: {change}")
                raise


class _Asked(dict[str, Any]):
    """An object of a valid document that notes each key it is asked for and does not have."""

    lacking: set[str]
    place: str

    def _note(self, key: object) -> None:
        if not super().__contains__(key):
            self.lacking.add(f"{self.place}{key}")

    def get(self, key: str, default: object = None) -> Any:
        self._note(key)
        return super().get(key, default)

    def __getitem__(self, key: str) -> Any:
        self._note(key)
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self._note(key)
        return super().__contains__(key)


def _noting(value: object, lacking: set[str], place: str = "") -> object:
    if isinstance(value, list):
        return [_noting(item, lacking, f"{place}*.") for item in value]
    if not isinstance(value, dict):
        return value
    noting = _Asked({key: _noting(item, lacking, f"{place}{key}.") for key, item in value.items()})
    noting.lacking, noting.place = lacking, place
    return noting


def _fields(value: object, place: str = "") -> Iterator[str]:
    items = value.items() if isinstance(value, dict) else []
    items = [("*", item) for item in value] if isinstance(value, list) else items
    for key, item in items:
        yield f"{place}{key}"
        yield from _fields(item, f"{place}{key}.")


def fields_no_document_has(name: str, monkeypatch: pytest.MonkeyPatch) -> set[str]:
    """The fields the readers of ``name`` ask ``read_json``'s document for, and that none of
    the kind's valid documents has. A key taken in another way (``items``, a set of the keys)
    is not seen, nor is a reader that decodes with ``json`` itself."""
    documents = _json_documents(KINDS[name].valid())
    lacking: set[str] = set()

    def loads(text: str, **options: Any) -> object:
        found = json.loads(text, **options)
        return _noting(found, lacking) if found in documents else found

    fake = SimpleNamespace(loads=loads, dumps=json.dumps, JSONEncoder=json.JSONEncoder)
    monkeypatch.setattr("ithax.strict_json.json", fake)
    for raw in KINDS[name].valid():
        KINDS[name].read(raw)
    return lacking - {field for document in documents for field in _fields(document)}


@pytest.mark.parametrize("name", JSON_KINDS)
def test_the_valid_documents_have_every_field_that_is_read(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    may = MAY_LACK.get(name, {})
    lacking = fields_no_document_has(name, monkeypatch)
    if "*" not in may:
        assert lacking == set(may), "add the field to the kind's valid documents"


def test_a_field_no_valid_document_has_is_found(monkeypatch: pytest.MonkeyPatch) -> None:
    """The host's check as it was: ``cpu_count`` where the reader asks for ``cores``."""
    kind = KINDS["remote host's check"]
    (answer,) = _json_documents(kind.valid())
    answer["cpu_count"] = answer.pop("cores")
    old = dataclasses.replace(kind, valid=lambda: (as_json(answer),))
    monkeypatch.setitem(KINDS, "remote host's check", old)
    assert fields_no_document_has("remote host's check", monkeypatch) == {"cores"}
