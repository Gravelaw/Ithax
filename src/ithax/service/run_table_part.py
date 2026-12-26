"""The part of a run's table that is asked for (``run_table.Part``; #606), in the child process
that reads it: ``chosen`` gives its rows as Arrow batches, so that a row that is not asked for
is never made a Python object. Whole row groups before the first row asked for are not decoded.

The rows ``points`` leaves out are chosen by their place in their series, never by their value:
of ``n`` rows, those at ``i (n - 1) // (points - 1)`` for ``i`` from 0 on. So replications with
the same sample times keep the same ones, and their average at a time is over all of them.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ithax.service.run_table import Part

__all__ = ["BATCH_ROWS", "chosen"]

#: Rows decoded at a time, so their size is counted before much is held.
BATCH_ROWS = 4096
#: What tells one series of a table from another.
_SERIES = ("scenario", "replication", "metric")


def chosen(parquet: pq.ParquetFile, part: Part) -> Iterator[pa.RecordBatch]:
    """The rows of ``parquet``, its texts read as dictionaries, that ``part`` asks for."""
    offset = part.offset
    wanted = {name: getattr(part, name) for name in _SERIES if getattr(part, name) is not None}
    groups = list(range(parquet.metadata.num_row_groups))
    if not wanted and part.points is None:
        while groups and offset >= (rows := parquet.metadata.row_group(groups[0]).num_rows):
            offset -= rows
            del groups[0]
    batches: Iterable[pa.RecordBatch] = parquet.iter_batches(
        batch_size=BATCH_ROWS, row_groups=groups
    )
    if wanted:
        batches = (batch.filter(_matches(batch, wanted)) for batch in batches)
    if part.points is not None:
        batches = _thinned(batches, part.points)
    return _page(batches, offset, part.limit)


def _matches(batch: pa.RecordBatch, wanted: dict[str, str | int]) -> pa.Array:
    found = None
    for name, value in wanted.items():
        column = batch.column(name)
        if pa.types.is_dictionary(column.type):
            same = pc.take(pc.equal(column.dictionary, value), column.indices)
        else:
            same = pc.equal(column, value)
        found = same if found is None else pc.and_(found, same)
    return pc.fill_null(found, False)


def _page(
    batches: Iterable[pa.RecordBatch], offset: int, limit: int | None
) -> Iterator[pa.RecordBatch]:
    for batch in batches:
        skipped = min(offset, batch.num_rows)
        offset -= skipped
        rows = batch.slice(skipped, limit)
        if limit is not None:
            limit -= rows.num_rows
        if rows.num_rows:
            yield rows
        if limit == 0:
            return


def _thinned(batches: Iterable[pa.RecordBatch], points: int) -> Iterator[pa.RecordBatch]:
    held = [batch for batch in batches if batch.num_rows]
    if not held:
        return
    table = pa.Table.from_batches(held).unify_dictionaries().combine_chunks()
    kept = np.flatnonzero(_kept(_series(table), points))
    yield from table.take(pa.array(kept)).combine_chunks().to_batches(max_chunksize=BATCH_ROWS)


def _series(table: pa.Table) -> np.ndarray:
    """Which series each row belongs to, as a whole number."""
    series = np.zeros(table.num_rows, np.int64)
    for name in _SERIES:
        [column] = table.column(name).chunks
        if pa.types.is_dictionary(column.type):
            column = column.indices
        values = np.asarray(pc.fill_null(column, -1))
        _, places = np.unique(values, return_inverse=True)
        # Below the square of the rows, and numbered from 0 again for the next column.
        _, series = np.unique(series * (int(places.max()) + 1) + places, return_inverse=True)
    return series


def _kept(series: np.ndarray, points: int) -> np.ndarray:
    """Whether each row is one of its series' ``points``."""
    order = np.argsort(series, kind="stable")
    counts = np.bincount(series)
    starts = np.cumsum(counts) - counts
    place = np.empty(len(series), np.int64)
    place[order] = np.arange(len(series)) - np.repeat(starts, counts)
    last = counts[series] - 1
    if points == 1:
        return np.asarray(place == last)
    # The first i whose place is this one or a later one, and whether it is this one.
    step = np.maximum(last, 1)
    i = -(-place * (points - 1) // step)
    return np.asarray((last < points) | (i * step // (points - 1) == place))
