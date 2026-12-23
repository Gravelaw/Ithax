"""Property: no content makes a reader raise, for every kind of document the product reads
(#568; P6). The kinds, and what counts as an answer for each, are ``documents.KINDS``."""

import json
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from properties.documents import KINDS, as_json
from properties.last_input import keep
from properties.profiles import examples
from properties.strategies import JSON_VALUES, all_paths, with_changes

NAMES = sorted(KINDS)


def _changed_documents(documents: list[Any]) -> st.SearchStrategy[bytes]:
    """A valid document with one to three of its places replaced or removed."""
    places = [(at, path) for at, document in enumerate(documents) for path in all_paths(document)]

    def of(at: int) -> st.SearchStrategy[bytes]:
        here = st.sampled_from([path for number, path in places if number == at] or [()])
        changes = st.lists(st.tuples(here, JSON_VALUES), min_size=1, max_size=3)
        return changes.map(lambda made: as_json(with_changes(documents[at], made)))

    return st.integers(0, len(documents) - 1).flatmap(of)


#: One change to the bytes: flip one byte, cut the end off, insert a byte, or repeat a part.
_BYTE_CHANGES = st.lists(
    st.tuples(
        st.sampled_from(["flip", "cut", "insert", "repeat"]),
        st.floats(0, 1, exclude_max=True),
        st.integers(1, 255),
    ),
    min_size=1,
    max_size=4,
)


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
    return bytes(data)


def contents(valid: tuple[bytes, ...]) -> st.SearchStrategy[bytes]:
    """Any bytes, any JSON, and each of ``valid`` with hostile values or changed bytes."""
    kinds = [
        st.binary(max_size=200),
        JSON_VALUES.map(as_json),
        st.builds(_with_byte_changes, st.sampled_from(valid), _BYTE_CHANGES),
    ]
    try:
        documents = [json.loads(raw) for raw in valid]
    except ValueError:
        return st.one_of(kinds)  # not a JSON document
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
    @given(contents(kind.valid()))
    def reads(raw: bytes) -> None:
        keep(raw)
        assert kind.read(raw) in (True, False)

    reads()
