"""Every distribution setting takes its dimension from the catalogue (reviews of PR #402:
an attribute's distribution takes plain numbers, but the data-column check and the canvas
assumed a time). This walks the catalogue, so a distribution setting added later is
covered: a column of plain numbers fits it iff it is dimensionless, a column with a time
unit iff it takes a time. The interface's field choice has its own test over the same
catalogue (``ui/src/canvas/SettingFields.test.tsx``)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES, SettingKind, SettingSpec
from ithax.model.data import DataColumn, DataFile, DataIndex, file_sha256
from ithax.model.loading import load_document
from ithax.model.model import DataRef, Distribution
from ithax.model.units import Dimension
from ithax.model.validation._common import _Use
from ithax.model.validation.values import _column_issues

ROOT = Path(__file__).resolve().parents[2]


def distribution_settings() -> Iterator[tuple[str, str, Dimension]]:
    """Each distribution setting of each type: its type, its path and its dimension."""

    def walk(spec: SettingSpec, path: str) -> Iterator[tuple[str, Dimension]]:
        if spec.kind is SettingKind.DISTRIBUTION:
            assert spec.dimension is not None, path
            yield path, spec.dimension
        for field in spec.fields:
            yield from walk(field, f"{path}/{field.name}")
        if spec.values is not None:
            yield from walk(spec.values, f"{path}/<{spec.values.name}>")

    for block in PROCESS_TYPES.values():
        for spec in block.settings:
            for path, dimension in walk(spec, spec.name):
                yield block.name, path, dimension


SETTINGS = list(distribution_settings())


def test_the_walk_finds_times_and_an_attribute() -> None:
    assert ("server", "service", Dimension.TIME) in SETTINGS
    assert ("failure", "preventive/duration", Dimension.TIME) in SETTINGS
    assert ("source", "attributes/<attribute>", Dimension.DIMENSIONLESS) in SETTINGS
    assert {dimension for _, _, dimension in SETTINGS} == {Dimension.TIME, Dimension.DIMENSIONLESS}


@pytest.mark.parametrize(("kind", "path", "dimension"), SETTINGS)
@pytest.mark.parametrize("unit", [None, "min"])
def test_a_column_fits_a_setting_of_its_dimension(
    kind: str, path: str, dimension: Dimension, unit: str | None
) -> None:
    distribution = Distribution("empirical", {}, None, DataRef("times.csv", "values"))
    use = _Use(("components", 0, "params", *path.split("/")), "it", kind, distribution, dimension)
    column = DataColumn("values", unit, "number", 2.0)
    fits = (unit is None) == (dimension is Dimension.DIMENSIONLESS)
    found = _column_issues(use, use.at, "values", column)
    assert (found == []) is fits
    assert all(issue.code == "E162" for issue in found)


def routed(column: str) -> dict[str, Any]:
    path = ROOT / "benchmarks" / "attribute_routing" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    kind = {"dist": "empirical", "data": {"file": "kinds.csv", "column": column}}
    document["components"][0]["params"]["attributes"]["kind"] = kind
    assert isinstance(document, dict)
    return document


@pytest.mark.parametrize(("column", "fits"), [("kind", True), ("minutes", False)])
def test_an_attribute_takes_a_column_of_plain_numbers(
    tmp_path: Path, column: str, fits: bool
) -> None:
    """Codex's case on PR #402: a plain-number column was E162 for an attribute, and a
    time column was accepted."""
    columns = (DataColumn("kind", None, "number", 2.0), DataColumn("minutes", "min", "number", 2.0))
    (tmp_path / "kinds.csv").write_bytes(b"kind,minutes\n1,2\n2,1\n")
    digest = file_sha256(tmp_path / "kinds.csv")
    index = DataIndex(tmp_path, {"kinds.csv": DataFile("kinds.csv", columns, digest)})
    found = [issue.code for issue in load_document(routed(column), data=index).issues]
    assert (found == []) is fits
    assert found in ([], ["E162"])
