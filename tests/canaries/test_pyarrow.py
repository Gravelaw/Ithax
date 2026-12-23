"""The canary for pyarrow (#572): what it raises on a file it cannot read, and its types.

``ithax.model.data_files`` and ``ithax.service.run_service`` tell a broken file from a full
memory by these classes. A failure here after an upgrade says which of them changed.
"""

import io

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


def parquet() -> bytes:
    out = io.BytesIO()
    pq.write_table(pa.table({"x": [1, 2, 3], "s": ["a", "b", "a"]}), out)
    return out.getvalue()


def test_a_file_that_is_not_parquet_is_arrow_invalid() -> None:
    for raw in (b"", b"not parquet at all", parquet()[:-6]):
        with pytest.raises(pa.ArrowInvalid):
            pq.ParquetFile(io.BytesIO(raw))


def test_a_damaged_page_is_an_os_error_as_it_is_read() -> None:
    """The footer is whole, so the file opens; ``ArrowException`` does not cover the read."""
    whole = parquet()
    file = pq.ParquetFile(io.BytesIO(whole[:4] + bytes(60) + whole[64:]))
    with pytest.raises(OSError, match="deserialize"):
        file.read()


def test_the_classes_the_readers_catch_keep_their_parents() -> None:
    assert issubclass(pa.ArrowInvalid, pa.ArrowException) and issubclass(
        pa.ArrowInvalid, ValueError
    )
    assert issubclass(pa.ArrowMemoryError, MemoryError)
    assert not issubclass(OSError, pa.ArrowException)
