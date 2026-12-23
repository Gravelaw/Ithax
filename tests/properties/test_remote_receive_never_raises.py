"""Property: whatever bytes reach the remote helper's ``run`` on its standard input, receiving
them ends in a run that can start (``None``) or a refusal (status 2), never an exception,
and a refused run leaves no folder (the review of #453: three findings of hostile archives
that ended in a traceback). The bytes are a valid framed run with bytes flipped, cut off or
inserted."""

import io
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.runs import remote_host
from properties.documents import check, framed_run
from properties.profiles import examples

VALID = framed_run()

#: One change to the bytes: flip one byte, cut the end off, or insert bytes.
CHANGES = st.one_of(
    st.tuples(st.just("flip"), st.integers(0, len(VALID) - 1), st.integers(1, 255)),
    st.tuples(st.just("cut"), st.integers(0, len(VALID) - 1), st.just(0)),
    st.tuples(st.just("insert"), st.integers(0, len(VALID)), st.integers(0, 255)),
)


def changed(changes: list[tuple[str, int, int]]) -> bytes:
    data = bytearray(VALID)
    for kind, place, value in changes:
        place = min(place, len(data))
        if kind == "flip" and place < len(data):
            data[place] ^= value
        elif kind == "cut":
            del data[place:]
        elif kind == "insert":
            data[place:place] = bytes([value])
    return bytes(data)


@settings(max_examples=examples(150), deadline=None)
@given(st.lists(CHANGES, min_size=1, max_size=4))
def test_receiving_any_bytes_never_raises(changes: list[tuple[str, int, int]]) -> None:
    check("run sent to a host", changed(changes))


def test_the_valid_run_is_received() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch) / "run"
        assert remote_host._receive(io.BytesIO(VALID), folder) is None
        assert (folder / "engine" / "input.json").read_bytes() == b"[1, 2]"
