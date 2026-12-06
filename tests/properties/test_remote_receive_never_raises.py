"""Property: whatever bytes reach the remote helper's ``run`` on its standard input, receiving
them ends in a run that can start (``None``) or a refusal (status 2), never an exception,
and a refused run leaves no folder (the review of #453: three findings of hostile archives
that ended in a traceback). The bytes are a valid framed run with bytes flipped, cut off or
inserted."""

import io
import tarfile
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.runs import remote_host
from properties.profiles import examples


def valid_run() -> bytes:
    """A framed archive of a run the helper would start: ``manifest.json`` and ``engine/``."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:", format=tarfile.PAX_FORMAT) as archive:
        for name, content in (("manifest.json", b"{}"), ("engine/input.json", b"[1, 2]")):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    data = buffer.getvalue()
    return str(len(data)).encode("ascii") + b"\n" + data


VALID = valid_run()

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
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch) / "host" / "RUN" / "1"
        problem = remote_host._receive(io.BytesIO(changed(changes)), folder)
        if problem is None:
            assert remote_host.layout_problem(folder) is None
        else:
            assert isinstance(problem, str) and problem
            assert not folder.exists()


def test_the_valid_run_is_received() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch) / "run"
        assert remote_host._receive(io.BytesIO(VALID), folder) is None
        assert (folder / "engine" / "input.json").read_bytes() == b"[1, 2]"
