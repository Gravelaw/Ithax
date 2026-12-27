"""``ithax.strict_json``: the one strict reader for the JSON files the product reads from
disk, and the encoder of the files it writes (review of PR #36). A document is read only
when it would be written back exactly: no ``NaN`` or infinity (also ``1e999``, which
Python reads as an infinity) and no text that is not valid Unicode."""

import json
import math
import tracemalloc
from pathlib import Path

import pytest

from ithax import strict_json
from ithax.strict_json import (
    MAX_JSON_DEPTH,
    MAX_PLACES,
    RepeatedKeys,
    TooMuchJSON,
    UnreadableJSON,
    encode_json,
    parse_json,
    read_json,
    read_json_file,
)

#: Texts that ``json.loads`` accepts but the product cannot write back or send.
POISONED = [
    '{"a": 1e999}',
    '{"a": -1e999}',
    '{"a": NaN}',
    '{"a": Infinity}',
    '{"a": -Infinity}',
    '{"a": "\\ud800"}',
    '{"\\udfff": 1}',
    '[1, [2, {"b": 1e400}]]',
]


@pytest.mark.parametrize("text", POISONED)
def test_a_document_that_cannot_be_written_back_is_unreadable(text: str) -> None:
    assert json.loads(text) is not None  # the standard reader takes it
    with pytest.raises(UnreadableJSON):
        read_json(text.encode())


@pytest.mark.parametrize("raw", [b"{", b"", b"\xff\xfe", b"[" * 100_000])
def test_bytes_that_are_not_json_in_utf8_are_unreadable(raw: bytes) -> None:
    with pytest.raises(UnreadableJSON):
        read_json(raw)


def test_a_good_document_is_read_as_json_reads_it() -> None:
    raw = '{"a": [1, 2.5, "café", null, true], "b": {}}'.encode()
    assert read_json(raw) == json.loads(raw)
    assert read_json(b'\xef\xbb\xbf{"bom": 1}') == {"bom": 1}
    assert isinstance(UnreadableJSON("x"), ValueError)


def test_read_json_file_reads_or_raises(tmp_path: Path) -> None:
    path = tmp_path / "f.json"
    path.write_text('{"a": 1}')
    assert read_json_file(path) == {"a": 1}
    path.write_text('{"a": 1e999}')
    with pytest.raises(UnreadableJSON):
        read_json_file(path)
    with pytest.raises(OSError):
        read_json_file(tmp_path / "missing.json")


def test_read_json_file_reads_no_more_than_its_limit(tmp_path: Path) -> None:
    path = tmp_path / "a.json"
    path.write_bytes(b'"abcd"')
    assert read_json_file(path, 6) == "abcd"
    with pytest.raises(UnreadableJSON, match="more than 5 bytes"):
        read_json_file(path, 5)


def test_a_deep_document_is_read_without_the_memory_of_its_indented_text() -> None:
    """Review of #825: 1 MiB of it took 600 MB."""
    depth = strict_json.MAX_JSON_DEPTH - 4
    block = b"[" * depth + b"1" + b",1" * 4000 + b"]" * depth
    raw = '{"x":["\N{GRINNING FACE}",'.encode() + b",".join([block] * 128) + b"]}"
    tracemalloc.start()
    try:
        read_json(raw)
        assert tracemalloc.get_traced_memory()[1] < 40 * 2**20
    finally:
        tracemalloc.stop()


def test_read_json_file_reads_no_more_values_than_its_limit_allows(tmp_path: Path) -> None:
    """Review of #825: 36 MiB of empty lists took 1.7 GB."""
    path = tmp_path / "a.json"
    path.write_bytes(b"[" + b"[]," * 49 + b"[]]")  # 100 commas and brackets
    assert read_json_file(path, 1600) == [[]] * 50
    with pytest.raises(UnreadableJSON, match="more than 99 values"):
        read_json_file(path, 1599)


def test_encode_json_round_trips_what_read_json_reads() -> None:
    value = {"a": [1, 2.5, "café"]}
    assert read_json(encode_json(value)) == value


# --- Typed, bounded fields (review of PR #36, third finding on numbers read from disk) ---

from ithax.strict_json import MAX_WHOLE, real_in, whole_in  # noqa: E402

HUGE = 10**400
BAD_KINDS: list[object] = [True, False, None, "3", [3], {"a": 3}]


def test_whole_in_takes_only_whole_numbers_in_range() -> None:
    assert whole_in(3, 1, 64) == 3
    assert whole_in(1, 1, 64) == 1
    assert whole_in(64, 1, 64) == 64
    assert whole_in(MAX_WHOLE, 0, MAX_WHOLE) == MAX_WHOLE
    for value in [0, -1, 65, HUGE, -HUGE, 3.0, 2.5, float("inf"), float("nan"), *BAD_KINDS]:
        assert whole_in(value, 1, 64) is None, value


def test_real_in_takes_finite_numbers_in_range_without_raising() -> None:
    assert real_in(1.5, 0.0, 10.0) == 1.5
    assert real_in(2, 0.0, 10.0) == 2.0
    assert isinstance(real_in(2, 0.0, 10.0), float)
    assert real_in(0, 0.0, 1.0) == 0.0
    assert real_in(0, 0.0, 1.0, above_minimum=True) is None
    assert real_in(1.0, 0.0, 1.0) == 1.0
    for value in [HUGE, -HUGE, 10.5, -0.1, float("inf"), float("-inf"), float("nan"), *BAD_KINDS]:
        assert real_in(value, 0.0, 10.0) is None, value


def test_json_text_is_one_line_and_refuses_what_json_cannot_hold() -> None:
    """The one maker of JSON text that is not a file (#99, P5)."""
    value = {"a": [1, 2.5], "b": "café"}
    assert strict_json.json_text(value) == '{"a": [1, 2.5], "b": "café"}'
    assert strict_json.json_text(value, ascii_only=True) == '{"a": [1, 2.5], "b": "caf\\u00e9"}'
    assert strict_json.json_text(value, compact=True) == '{"a":[1,2.5],"b":"café"}'
    for bad in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            strict_json.json_text({"x": bad})
    with pytest.raises(TypeError):
        strict_json.json_text({"x": object()})


def test_read_json_object_file_admits_only_an_object(tmp_path: Path) -> None:
    path = tmp_path / "file.json"
    path.write_bytes(strict_json.encode_json({"a": 1}))
    assert strict_json.read_json_object_file(path) == {"a": 1}
    for text in (b"[1]\n", b'"text"\n', b"NaN\n", b"{"):
        path.write_bytes(text)
        with pytest.raises(strict_json.UnreadableJSON):
            strict_json.read_json_object_file(path)
    with pytest.raises(OSError):
        strict_json.read_json_object_file(tmp_path / "missing.json")


def test_is_whole_is_number_and_is_finite_real() -> None:
    """The one "JSON number, not a bool" test (#99, P5; tests/test_conventions.py)."""
    huge = 10**309  # beyond float range; must not be converted
    for value, whole, number, finite in [
        (3, True, True, True),
        (huge, True, True, True),
        (2.5, False, True, True),
        (math.nan, False, True, False),
        (math.inf, False, True, False),
        (True, False, False, False),
        (False, False, False, False),
        ("3", False, False, False),
        (None, False, False, False),
    ]:
        assert strict_json.is_whole(value) is whole, value
        assert strict_json.is_number(value) is number, value
        assert strict_json.is_finite_real(value) is finite, value


def nested(levels: int) -> object:
    """``levels`` nested objects and arrays, alternating, with a scalar at the bottom."""
    value: object = 0
    for level in range(levels):
        value = [value] if level % 2 else {"n": value}
    return value


def test_nesting_depth_counts_each_object_or_array_as_one_level() -> None:
    assert strict_json.nesting_depth(0) == 0
    assert strict_json.nesting_depth("text") == 0
    assert strict_json.nesting_depth({}) == 1
    assert strict_json.nesting_depth([1, {"a": [2]}]) == 3
    assert strict_json.nesting_depth(nested(64)) == 64


def test_nesting_depth_stops_past_its_limit_without_recursing() -> None:
    deep = nested(100_000)
    assert strict_json.nesting_depth(deep) == strict_json.MAX_DEPTH + 1
    assert strict_json.nesting_depth(deep, limit=10) == 11


def test_a_model_is_held_to_64_levels_and_a_message_to_72() -> None:
    """Models: 64 levels (#290). A message may wrap a 64-level model in up to 8 more levels
    (a response envelope, an engine input), so reading and writing allow 72 (review of PR
    #302)."""
    assert strict_json.MAX_DEPTH == 64
    assert strict_json.MAX_JSON_DEPTH == 72
    assert strict_json.too_deep(nested(65)) and not strict_json.too_deep(nested(64))
    assert strict_json.too_deep(nested(73), strict_json.MAX_JSON_DEPTH)
    envelope = {"model": nested(64), "revision": 1}
    assert strict_json.read_json(strict_json.encode_json(envelope)) == envelope
    fine = strict_json.encode_json(nested(72))
    assert strict_json.read_json(fine) == nested(72)
    with pytest.raises(ValueError, match="more than 72 levels"):
        strict_json.encode_json(nested(73))
    with pytest.raises(strict_json.UnreadableJSON):
        strict_json.read_json(json.dumps(nested(73)).encode("utf-8"))


# --- floats_exactly (#259) ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "exact"),
    [
        (0, True),
        (2**53, True),
        (2**53 + 1, False),
        (-(2**53) - 1, False),
        (2**60, True),  # a power of two is held exactly
        (2**60 + 1, False),
        (10**400, False),  # beyond the largest float
        (1.5, True),
        (1e308, True),
    ],
)
def test_floats_exactly(value: int | float, exact: bool) -> None:
    assert strict_json.floats_exactly(value) is exact


# --- a key written twice (#570) ----------------------------------------------------------


def test_read_json_keeps_the_last_value_of_a_repeated_key_unless_asked() -> None:
    raw = b'{"a": 1, "a": 2}'
    assert read_json(raw) == {"a": 2}
    with pytest.raises(UnreadableJSON):
        read_json(raw, unique_keys=True)
    assert read_json(b'{"a": {"b": 1}, "b": [{"a": 1}, {"a": 1}]}', unique_keys=True) == {
        "a": {"b": 1},
        "b": [{"a": 1}, {"a": 1}],
    }


@pytest.mark.parametrize(
    ("text", "places"),
    [
        ('{"a": 1, "a": 2}', [("a",)]),
        ('{"a": 1, "b": 0, "b": 0, "a": 2, "a": 3}', [("b",), ("a",)]),
        ('[0, {"x": {"k": 1, "k": 2}}, [], {"k": 1, "k": 2}]', [(1, "x", "k"), (3, "k")]),
        ('{"m": {"k": 1, "k": 2}, "n": 1, "n": 2}', [("n",), ("m", "k")]),
        ('{"x": {"k": 1, "k": 2}, "x": 5}', [("x",)]),
        ("[" * MAX_JSON_DEPTH + '{"k": 1, "k": 2}' + "]" * MAX_JSON_DEPTH, []),
    ],
    ids=["one", "in the order repeated", "in arrays", "outer first", "replaced", "too deep"],
)
def test_parse_json_names_each_place_of_a_repeated_key(
    text: str, places: list[tuple[str | int, ...]]
) -> None:
    with pytest.raises(RepeatedKeys) as caught:
        parse_json(text, unique_keys=True)
    assert list(caught.value.places) == places
    assert caught.value.count == len(places)
    parse_json(text)  # without the option, as the standard reader


def test_only_the_first_places_are_kept_and_every_repeated_key_is_counted() -> None:
    """A place holds a reference a level, so all of them took 72 times the keys' number."""
    count = MAX_PLACES + 50
    text = '{"in": {' + ",".join(f'"a{n}": 0, "a{n}": 0' for n in range(count)) + "}}"
    with pytest.raises(RepeatedKeys) as caught:
        parse_json(text, unique_keys=True)
    assert caught.value.places == tuple(("in", f"a{n}") for n in range(MAX_PLACES))
    assert caught.value.count == count


def test_finding_repeated_keys_looks_each_key_up_a_bounded_number_of_times() -> None:
    """Each repeated key was compared with every one before it: 40,000 took 7.9 s."""
    compared = 0

    class Key(str):
        __hash__ = str.__hash__

        def __eq__(self, other: object) -> bool:
            nonlocal compared
            compared += 1
            return str.__eq__(self, other)

    pairs: list[tuple[str, object]] = [(Key(n // 2), 0) for n in range(4000)]
    assert len(strict_json._repeated_keys(pairs)) == 2000
    assert compared < 4 * len(pairs)


def test_the_places_take_memory_by_the_depth_and_not_by_the_width() -> None:
    """The walk kept the path of every value it had yet to visit."""
    text = '{"a": 1, "a": 2, "b": ' + "[" * 60 + ",".join("0" * 100_000) + "]" * 60 + "}"
    document = parse_json(text)
    tracemalloc.start()
    try:
        assert list(strict_json._places(document, {})) == []
        assert tracemalloc.get_traced_memory()[1] < 100_000
    finally:
        tracemalloc.stop()


def test_encode_json_stops_at_its_limit_without_making_the_whole_text() -> None:
    """#1104: a model of under 2 MiB took gigabytes when it was written back."""
    document: object = [0] * 20_000
    for _ in range(MAX_JSON_DEPTH - 4):
        document = [document]
    document = [document] * 40  # over 100 MiB indented
    tracemalloc.start()
    try:
        with pytest.raises(TooMuchJSON, match="more than 1,048,576 bytes"):
            encode_json(document, 2**20)
        assert tracemalloc.get_traced_memory()[1] < 40 * 2**20
    finally:
        tracemalloc.stop()


def test_encode_json_counts_bytes_not_characters() -> None:
    assert encode_json("éé", 7) == '"éé"\n'.encode()
    with pytest.raises(TooMuchJSON):
        encode_json("éé", 6)
