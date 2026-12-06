"""The columns a run copies for ``empirical`` ``data`` (spec 1 "Distributions" and "Run folder
and results"; AKS-113).

When a run is created, ``read_columns(model, data)`` reads every ``data`` reference of the
model from the bytes of its file in the project's ``data/`` folder. Each file is read once:
its SHA-256 is taken from the very bytes the column is read from, so a file replaced after
validation is never copied under the hash it had before; a file that is missing, or whose
hash is not the one the column index recorded, is E162 at the reference, and so is a column
that is not numbers. ``with_columns(model, columns)`` gives the model whose ``data``
distributions also hold their values in seconds (the distribution sampler and the engine
input sample those), and ``write_snapshots(folder, columns)`` writes each column to
``<run>/data/<component id>.<setting>.parquet``: ``value`` (float64, the values as the file
holds them, empty cells left out) and ``unit`` (the declared unit, ``1`` for none).
``ColumnSnapshot.record()`` is the reference's ``data_files`` entry of the manifest.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy
import pyarrow as pa
import pyarrow.parquet as pq

from ithax.model.data import DataFile, DataIndex, fits_in_seconds
from ithax.model.data_files import UnreadableData
from ithax.model.issues import Issue, pointer
from ithax.model.model import Model
from ithax.model.units import Dimension, parse_quantity
from ithax.model.validation import data_references

__all__ = [
    "DATA_FOLDER",
    "ColumnSnapshot",
    "read_columns",
    "read_snapshot",
    "snapshot_name",
    "with_columns",
    "write_snapshots",
]

#: The run folder's folder of copied columns.
DATA_FOLDER = "data"

#: The unit column's word for a column of plain numbers (as in the results tables).
_NO_UNIT = "1"

Values = numpy.ndarray[Any, numpy.dtype[numpy.float64]]


def snapshot_name(component: str, setting: str) -> str:
    """The file name of the snapshot of a component's setting: ``<component>.<setting>.parquet``."""
    return f"{component}.{setting}.parquet"


@dataclass(frozen=True)
class ColumnSnapshot:
    """One ``data`` reference as a run read it: where it is in the model, the file and
    column it names, the hash of the bytes read, the column's declared unit and its values
    as the file holds them."""

    component: str
    setting: str
    file: str
    column: str
    sha256: str
    unit: str | None
    values: Values = field(compare=False)
    # The setting's dimension from the catalogue (#358): validation lets a unit through only
    # for a time, so a column of plain numbers is kept as it is.
    dimension: Dimension = Dimension.TIME
    # What the file was read with (#260): a CSV's encoding and delimiter, ``None`` for an
    # Excel file; the manifest records them, so one SHA-256 stands for one reading.
    encoding: str | None = None
    delimiter: str | None = None

    def seconds(self) -> Values:
        """The values in SI units: times in seconds, plain numbers as they are."""
        if self.unit is None or self.dimension is Dimension.DIMENSIONLESS:
            return self.values
        return self.values * parse_quantity(f"1 {self.unit}", self.dimension).magnitude

    def record(self) -> dict[str, str | None]:
        """The manifest's ``data_files`` entry of this reference."""
        return {
            "component": self.component,
            "setting": self.setting,
            "file": self.file,
            "column": self.column,
            "sha256": self.sha256,
            "encoding": self.encoding,
            "delimiter": self.delimiter,
        }


def read_columns(
    model: Model, data: DataIndex
) -> tuple[tuple[ColumnSnapshot, ...], tuple[Issue, ...]]:
    """The columns of every ``data`` reference of ``model``, read from the files of
    ``data`` (the project's column index), and the E162 issues of those that cannot be
    read; the model has been validated against the same index."""
    columns: list[ColumnSnapshot] = []
    issues: list[Issue] = []
    files: dict[str, tuple[bytes, str] | None] = {}
    for found in data_references(model):
        reference = found.distribution.data
        assert reference is not None
        at = ("components", found.index, "params", *found.setting, "data")
        where, component_id = found.where, found.component
        setting = ".".join(str(part) for part in found.setting)
        entry = data.file(reference.file)
        if reference.file not in files:
            files[reference.file] = _read_file(data, reference.file)
        read = files[reference.file]
        if entry is None or read is None or read[1] != entry.sha256:
            problem = (
                "is missing from the project's data/ folder"
                if read is None
                else "has changed since it was imported"
            )
            issues.append(
                _issue(
                    component_id,
                    (*at, "file"),
                    f"In {where}, the data file '{reference.file}' {problem}, so the run "
                    "cannot copy its column.",
                    "Import the file again, then start the run again.",
                )
            )
            continue
        column = entry.column(reference.column)
        assert column is not None and column.type == "number"  # validated against `data`
        unlisted = entry.unlisted()
        if unlisted is not None:  # an encoding or delimiter the index misnames (#260)
            issues.append(
                Issue(
                    code=unlisted.code,
                    component=component_id,
                    path=pointer(*at, "column"),
                    message=f"In {where}, {unlisted.message}",
                    hint=unlisted.hint,
                )
            )
            continue
        values = _column_values(read[0], entry, reference.column)
        if values is None:  # the bytes hashed as imported, so they read as imported
            issues.append(
                _issue(
                    component_id,
                    (*at, "column"),
                    f"In {where}, the column '{reference.column}' of '{reference.file}' "
                    "cannot be read as numbers.",
                    "Import the file again, then start the run again.",
                )
            )
            continue
        largest = float(numpy.max(numpy.abs(values)))
        if column.unit is not None and not fits_in_seconds(largest, column.unit):
            # Checked on the values copied, whatever the index says (Codex on PR #37).
            issues.append(
                _issue(
                    component_id,
                    (*at, "column"),
                    f"In {where}, the column '{reference.column}' of '{reference.file}' holds "
                    f"a value too large to be a time in seconds ({largest!r} {column.unit}).",
                    "Declare a smaller unit when importing the file, or remove the value.",
                )
            )
            continue
        columns.append(
            ColumnSnapshot(
                component_id,
                setting,
                reference.file,
                reference.column,
                read[1],
                column.unit,
                values,
                found.dimension,
                *entry.read_with(),
            )
        )
    return tuple(columns), tuple(issues)


def _read_file(data: DataIndex, name: str) -> tuple[bytes, str] | None:
    """The bytes of ``data/<name>`` and their SHA-256, or ``None`` when it cannot be read."""
    path = data.path(name)  # the stored name, whatever the spelling (review of PR #480)
    if path is None:
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    return raw, hashlib.sha256(raw).hexdigest()


def _column_values(raw: bytes, entry: DataFile, name: str) -> Values | None:
    """The values of the column ``name`` of ``raw`` read as ``entry`` records it (its
    encoding and delimiter), or ``None`` when it is not a column of numbers."""
    try:
        table = entry.read(raw)
    except UnreadableData:
        return None
    column = next((item for item in table.columns if item.name == name), None)
    if column is None or column.type != "number":
        return None
    return column.values


def _issue(component: str, at: Sequence[str | int], message: str, hint: str) -> Issue:
    return Issue(code="E162", component=component, path=pointer(*at), message=message, hint=hint)


def with_columns(model: Model, columns: Sequence[ColumnSnapshot]) -> Model:
    """``model`` with each read column's values, in seconds, in its distribution's
    ``values``, beside its ``data`` reference."""
    if not columns:
        return model
    by_place: Mapping[tuple[str, str], ColumnSnapshot] = {
        (column.component, column.setting): column for column in columns
    }
    components = list(model.components)
    for found in data_references(model):
        column = by_place.get((found.component, ".".join(str(part) for part in found.setting)))
        if column is None:
            continue
        values = tuple(float(number) for number in column.seconds())
        component = components[found.index]
        settings = _replaced(
            component.settings,
            found.setting,
            dataclasses.replace(found.distribution, values=values),
        )
        assert isinstance(settings, Mapping)
        components[found.index] = dataclasses.replace(component, settings=settings)
    return dataclasses.replace(model, components=tuple(components))


def _replaced(holder: object, path: Sequence[str | int], value: object) -> object:
    """``holder`` (a mapping or a tuple of settings) with the item at ``path`` replaced,
    nested ones included (a failure's ``preventive`` ``duration``; review of PR #388)."""
    head, rest = path[0], path[1:]
    if isinstance(holder, tuple):
        assert isinstance(head, int)
        item = value if not rest else _replaced(holder[head], rest, value)
        return (*holder[:head], item, *holder[head + 1 :])
    assert isinstance(holder, Mapping) and isinstance(head, str)
    item = value if not rest else _replaced(holder[head], rest, value)
    return {**holder, head: item}


def write_snapshots(folder: Path, columns: Sequence[ColumnSnapshot]) -> None:
    """Writes each column to ``folder/data/<component>.<setting>.parquet``; nothing, and
    no ``data/``, when there are none."""
    if not columns:
        return
    target = folder / DATA_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    for column in columns:
        unit = column.unit if column.unit is not None else _NO_UNIT
        table = pa.table(
            {
                "value": pa.array(column.values, type=pa.float64()),
                "unit": pa.array([unit] * len(column.values), type=pa.string()),
            }
        )
        pq.write_table(table, target / snapshot_name(column.component, column.setting))


def read_snapshot(path: Path) -> tuple[Values, str | None]:
    """The values and the declared unit (``None`` for plain numbers) of a snapshot."""
    table = pq.read_table(path)
    values = numpy.asarray(table.column("value").to_numpy(), dtype=numpy.float64)
    units = set(table.column("unit").to_pylist())
    unit = units.pop() if units else _NO_UNIT
    return values, None if unit == _NO_UNIT else str(unit)
