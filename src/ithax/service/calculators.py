"""``/v1/calculators``: formulas answered without a project (spec 3 "Endpoints"; spec 5
"Service and MCP", Calculators; #430, #779).

``GET /v1/calculators`` lists the kinds, each with the JSON Schema of its inputs, its citation
and the inputs of its worked example. ``POST /v1/calculators/{kind}`` takes ``{inputs}`` and
gives ``Calculated``: inputs it cannot answer are 200 with ``answer`` ``null`` and the issues,
since they are the answer to a calculation, not a malformed request. A kind that does not exist
is 404 with E185. ``POST /v1/calculators/columns`` reads a CSV, Excel or Parquet file into columns,
which the interface fills a calculator's lists from (#951). Nothing is stored.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, field_validator
from starlette.concurrency import run_in_threadpool

from ithax.calculators import CALCULATORS
from ithax.model.issues import quoted
from ithax.service.data import read_upload
from ithax.service.data_store import read_columns
from ithax.service.errors import NOT_FOUND, ServiceError
from ithax.strict_json import all_unicode

__all__ = ["Calculated", "Inputs", "router"]

router = APIRouter(prefix="/v1/calculators")


class Inputs(BaseModel):
    """The body of ``POST /v1/calculators/{kind}``; the calculator checks ``inputs`` itself,
    since it can say more than a type error would. Text that is not valid Unicode is E184, as in
    every request: an issue would repeat it, and no strict reader takes the answer."""

    model_config = ConfigDict(extra="forbid", strict=True)

    inputs: Any

    @field_validator("inputs")
    @classmethod
    def _writable(cls, value: Any) -> Any:  # noqa: ANN401
        if not all_unicode(value):
            raise ValueError("not valid Unicode")
        return value


class CalculatorCitation(BaseModel):
    """Where a calculator's formula is published, and the worked example it is tested against."""

    formula: str
    example: str
    url: str | None


class CalculatedValue(BaseModel):
    """One number or word of an answer; ``unit`` as in a results table, ``null`` for a word."""

    name: str
    title: str
    value: float | str | None
    unit: str | None


class CalculatedColumn(BaseModel):
    name: str
    title: str
    unit: str | None


class CalculatedTable(BaseModel):
    """Rows of an answer, each with a cell for every column."""

    name: str
    title: str
    columns: list[CalculatedColumn]
    rows: list[list[float | str | None]]
    #: ``control``: a point a row, with its ``value``, ``lower``, ``centre``, ``upper``, ``signal``.
    chart: Literal["control"] | None


class CalculatedAnswer(BaseModel):
    """An answer, and in ``not_shown`` sentences that say what it does not show."""

    values: list[CalculatedValue]
    tables: list[CalculatedTable]
    not_shown: list[str]


class CalculatorIssue(BaseModel):
    """A spec 1 issue object; ``path`` points into the request's body."""

    code: str
    severity: Literal["error", "warning"]
    component: str | None
    path: str
    message: str
    hint: str


class Calculated(BaseModel):
    """The body of ``POST /v1/calculators/{kind}``; ``answer`` is ``null`` with an error."""

    kind: str
    answer: CalculatedAnswer | None
    citation: CalculatorCitation
    issues: list[CalculatorIssue]


@router.get("")
def list_calculators() -> list[dict[str, Any]]:
    """Every calculator, with its inputs, its citation and its worked example."""
    return [calculator.entry() for calculator in CALCULATORS.values()]


class FileColumn(BaseModel):
    """A column of a file read: its cells in the records' order, ``null`` where one is empty."""

    name: str
    type: Literal["number", "text", "empty"]
    values: list[float | str | None]
    #: Text of it may be cut, with a last character "…": it names no groups.
    cut: bool


class FileColumns(BaseModel):
    """The body of ``POST /v1/calculators/columns``; ``sheet`` and ``sheets`` are a workbook's, and
    ``rows`` numbers the records as the file does, from ``first``, the row after the header: a
    number passed over is a row all empty."""

    name: str
    sheet: str | None
    sheets: list[str]
    records: int
    first: int
    rows: list[int]
    columns: list[FileColumn]


@router.post("/columns", response_model=FileColumns)  # before the kinds: none is named so
async def file_columns(request: Request) -> dict[str, Any]:
    """The columns of an uploaded file, which is not kept."""
    sent = await read_upload(request, ("file", "encoding", "delimiter", "sheet"))
    return await run_in_threadpool(read_columns, sent.name, sent.raw, sent.options)


@router.post("/{kind}", response_model=Calculated)
def calculate(kind: str, body: Inputs) -> dict[str, Any]:
    """The calculator's answer to ``inputs``."""
    calculator = CALCULATORS.get(kind)
    if calculator is None:
        raise ServiceError(404, NOT_FOUND, f"There is no calculator {quoted(kind)}.")
    done = calculator.calculate(body.inputs)
    return {
        "kind": kind,
        "answer": None if done.answer is None else asdict(done.answer),
        "citation": asdict(calculator.citation),
        "issues": [issue.as_dict() for issue in done.issues],
    }
