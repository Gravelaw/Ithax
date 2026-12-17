"""Property: no ``replications`` table and no summary make the ``convergence`` table's route
answer 500 (#269, judge decision on #548, acceptance check 7).

The route computes the table from the run folder's ``replications.parquet`` at the summary's
``confidence``. Here the folder holds a table with any of the columns, of any type, with
values that may be NaN, infinite, null or text, and a summary with any confidence. Reading
it gives a table or a 404 (``ServiceError``), nothing else.
"""

import json
import tempfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.service.errors import ServiceError
from ithax.service.run_service import _read_table
from properties.profiles import examples

COLUMNS = ("scenario", "replication", "metric", "value", "unit")
CELLS = st.one_of(
    st.none(),
    st.integers(-3, 3),
    st.floats(allow_nan=True, allow_infinity=True),
    st.sampled_from(["base", "m", "s", ""]),
)
CONFIDENCES = st.one_of(
    st.none(),
    st.floats(allow_nan=True, allow_infinity=True),
    st.integers(-1, 2),
    st.text(max_size=3),
)


@st.composite
def tables(draw: st.DrawFn) -> pa.Table:
    """A table with some of the columns, each of one drawn kind of value."""
    rows = draw(st.integers(0, 6))
    chosen = draw(st.lists(st.sampled_from(COLUMNS), unique=True, max_size=len(COLUMNS)))
    columns = {}
    for name in chosen:
        kind = draw(st.sampled_from(["int", "float", "text", "mixed"]))
        if kind == "int":
            values: list[object] = draw(st.lists(st.integers(-2, 50), min_size=rows, max_size=rows))
        elif kind == "float":
            values = draw(st.lists(st.floats(allow_nan=True), min_size=rows, max_size=rows))
        elif kind == "text":
            values = draw(st.lists(st.sampled_from(["a", "b", ""]), min_size=rows, max_size=rows))
        else:
            values = [str(draw(CELLS)) for _ in range(rows)]
        columns[name] = values
    return pa.table(columns) if columns else pa.table({"other": [1] * rows})


@settings(max_examples=examples(60), deadline=None)
@given(table=tables(), confidence=CONFIDENCES)
def test_any_replications_table_gives_a_table_or_a_404(table: pa.Table, confidence: object) -> None:
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        (folder / "tables").mkdir()
        pq.write_table(table, folder / "tables" / "replications.parquet")
        (folder / "summary.json").write_text(json.dumps({"confidence": confidence}))
        try:
            found = _read_table(folder, "r1", "convergence")
        except ServiceError as error:
            assert error.status == 404
        else:
            assert isinstance(found, pa.Table)
