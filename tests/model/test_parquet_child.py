"""Reading a Parquet file in a bounded child process (third review of PR #539).

Nothing in a Parquet file the user supplies is trusted in the service's process: pyarrow's
C++ aborts on some damaged footers, and a footer that understates its sizes leads it to
decode gigabytes before any count. The service reads the file in a child process with a
memory and a time limit, and any end of the child but its answer is E189. Each test here
that reads through the child runs it as a real, fresh process.
"""

import io
import subprocess
import sys

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ithax.model import data_files, parquet_child
from ithax.model.data_files import UnreadableData, read_parquet_bounded, read_table


def parquet(table: pa.Table, **options: object) -> bytes:
    out = io.BytesIO()
    pq.write_table(table, out, **options)
    return out.getvalue()


def aborting() -> bytes:
    """A 725-byte file whose damaged footer aborts pyarrow's C++ (SIGABRT, not an exception)."""
    raw = bytearray(
        parquet(
            pa.table({"s": ["a", "bb", "a", None, "ccc"] * 3, "n": [1.5, 2, 3, None, 4] * 3}),
            compression="none",
            data_page_version="1.0",
        )
    )
    raw[220] = 0
    return bytes(raw)


def varint(value: int) -> bytes:
    out = bytearray()
    while True:  # bound: seven bits a turn, so at most ten turns for a 64-bit value.
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def understating(raw: bytes) -> bytes:
    """``raw`` with every column chunk's ``total_uncompressed_size`` in its footer rewritten
    as the smallest value of the same encoded length, as a hostile writer could."""
    metadata = pq.ParquetFile(io.BytesIO(raw)).metadata
    length = int.from_bytes(raw[-8:-4], "little")
    start = len(raw) - 8 - length
    footer = bytearray(raw[start:-8])
    for group in range(metadata.num_row_groups):
        for index in range(metadata.num_columns):
            size = metadata.row_group(group).column(index).total_uncompressed_size
            encoded = varint(size * 2)  # zigzag of a positive i64
            smallest = b"\x80" * (len(encoded) - 1) + b"\x01"
            at = footer.find(encoded)
            assert at >= 0
            footer[at : at + len(encoded)] = smallest
    return raw[:start] + bytes(footer) + raw[-8:]


def test_a_footer_that_aborts_pyarrow_is_e189_and_the_service_goes_on() -> None:
    raw = aborting()
    # Read in this process, it ends the process: run alone, it aborts.
    alone = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; from ithax.model.data_files import "
            "read_parquet_here; read_parquet_here(sys.stdin.buffer.read())",
        ],
        input=raw,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert alone.returncode != 0
    with pytest.raises(UnreadableData) as caught:
        read_table(raw, "parquet")
    assert caught.value.message == "The file cannot be read as Parquet."


def test_a_footer_that_understates_its_sizes_is_counted_after_all() -> None:
    honest = parquet(pa.table({"note": pa.array(["x" * 2**20] * 8)}), compression="zstd")
    raw = understating(honest)
    stored = pq.ParquetFile(io.BytesIO(raw)).metadata.row_group(0).column(0)
    assert stored.total_uncompressed_size <= 2**20 < 8 * 2**20
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(raw, decoded_bytes=2 * 2**20)
    assert caught.value.message == "The file decodes to more than 512 MiB."
    assert read_parquet_bounded(raw).records == 8


def test_the_child_s_memory_limit_holds_and_its_end_is_e189() -> None:
    raw = parquet(pa.table({"x": pa.array([1.0, 2.0])}))
    assert read_parquet_bounded(raw).records == 2
    # 64 MiB of address space is too little to load pyarrow: the child ends, the read is E189.
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(raw, memory_bytes=64 * 2**20)
    assert caught.value.message == "The file cannot be read as Parquet."


def test_the_child_s_time_limit_holds() -> None:
    raw = parquet(pa.table({"x": pa.array([1.0])}))
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(raw, seconds=0.001)
    assert caught.value.message == "The file took more than 0.001 s to read."


def test_a_child_that_cannot_start_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError("no such file")

    monkeypatch.setattr(subprocess, "run", refuse)
    with pytest.raises(UnreadableData):
        read_parquet_bounded(b"PAR1")


@pytest.mark.parametrize(
    "answer",
    [
        b"",
        b"nonsense\n",
        b'{"records": -1, "columns": [], "preview": []}\n',
        b'{"records": 1,'
        b' "columns": [{"name": "x", "type": "number", "numbers": 2}], "preview": []}\n'
        + b"\0"
        * 8,
    ],
)
def test_an_answer_outside_the_protocol_is_e189(answer: bytes) -> None:
    with pytest.raises(UnreadableData):
        data_files._child_table(answer)


def run_child(raw: bytes, *argv: str) -> bytes:
    """``parquet_child.main`` in this process, its memory limit recorded, not applied."""
    limits: list[int] = []
    sink = io.BytesIO()
    options = ["--memory", "123", "--decoded", str(2**29), *argv]
    assert parquet_child.main(options, io.BytesIO(raw), sink, limits.append) == 0
    assert limits == [123]
    return sink.getvalue()


def test_the_child_writes_a_table_or_a_refusal_the_service_reads_back() -> None:
    table = pa.table({"x": pa.array([1.5, None, 3.0]), "day": pa.array(["Mon", "Tue", None])})
    read = data_files._child_table(run_child(parquet(table)))
    assert read == data_files.read_parquet_here(parquet(table))
    assert [list(column.values) for column in read.columns] == [[1.5, 3.0], []]
    with pytest.raises(UnreadableData) as caught:
        data_files._child_table(run_child(b"not parquet"))
    assert caught.value.message == "The file cannot be read as Parquet."


def test_the_child_answers_running_out_of_memory_as_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    def exhausted(_raw: bytes, _decoded: int | None = None) -> None:
        raise MemoryError

    monkeypatch.setattr(parquet_child, "read_parquet_here", exhausted)
    with pytest.raises(UnreadableData) as caught:
        data_files._child_table(run_child(b"PAR1"))
    assert "more memory" in caught.value.message


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(st.tuples(st.integers(0, 10_000), st.integers(0, 255)), min_size=1, max_size=4))
def test_any_bytes_changed_in_a_valid_file_read_as_a_table_or_e189(
    changes: list[tuple[int, int]],
) -> None:
    # Each read is a fresh child process: an abort or a runaway decode ends only it.
    raw = bytearray(
        parquet(
            pa.table(
                {
                    "s": pa.array(["a", "bb", None, "ccc"] * 4),
                    "n": pa.array([1.5, None, 3.0, 4.0] * 4),
                    "d": pa.array(["x", "y", "x", "x"] * 4).dictionary_encode(),
                }
            ),
            compression="none",
        )
    )
    for at, value in changes:
        raw[at % len(raw)] = value
    try:
        read_table(bytes(raw), "parquet")
    except UnreadableData as unreadable:
        assert unreadable.message and unreadable.hint


def test_the_child_limits_its_address_space(monkeypatch: pytest.MonkeyPatch) -> None:
    import resource

    calls: list[tuple[int, tuple[int, int]]] = []
    monkeypatch.setattr(resource, "setrlimit", lambda kind, limits: calls.append((kind, limits)))
    parquet_child.limit_memory(2**31)
    assert calls == [(resource.RLIMIT_AS, (2**31, 2**31))]
