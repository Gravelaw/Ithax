"""#464: a test that polls for a stub adapter's record and then reads it must never see a
partial record. A slow write shows the hazard with a plain write and its absence with
``ithax.files.atomic_write_with``, which the stubs use (``tests/test_conventions.py``
checks that they do)."""

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ithax.files import atomic_write_with, open_read

RECORD = json.dumps({"pid": 4711, "workers": 2}).encode("utf-8")


def slow(path: Path) -> None:
    """Writes the record in two halves, 0.3 s apart: a reader in between sees half."""
    with path.open("wb") as stream:
        stream.write(RECORD[: len(RECORD) // 2])
        stream.flush()
        time.sleep(0.3)  # sleep: the gap a reader must not see into, not a wait
        stream.write(RECORD[len(RECORD) // 2 :])


def first_read_after_it_appears(path: Path, write: Callable[[Path], None]) -> bytes:
    """Starts ``write`` and reads ``path`` as soon as it exists, as the tests' polls do."""
    writer = threading.Thread(target=write, args=(path,))
    writer.start()
    deadline = time.monotonic() + 10
    while not path.exists():  # bound: the 10 s deadline below
        assert time.monotonic() < deadline, "the record never appeared"
        time.sleep(0.005)  # sleep: polling for the file, with a deadline
    with open_read(path) as stream:  # Windows refuses a file just being moved into place
        data = stream.read()
    writer.join(10)
    return data


def test_a_plain_write_can_be_read_half_done(tmp_path: Path) -> None:
    assert first_read_after_it_appears(tmp_path / "record.json", slow) != RECORD


def test_an_atomic_write_is_never_read_half_done(tmp_path: Path) -> None:
    def atomic(path: Path) -> None:
        atomic_write_with(path, slow)

    assert first_read_after_it_appears(tmp_path / "record.json", atomic) == RECORD
