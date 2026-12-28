"""The data endpoints (spec 3 "Endpoints", the data rows and notes; AKS-113):

- ``POST /v1/projects/{pid}/data``: ``multipart/form-data`` with the part ``file`` (the
  file; its file name is its name in ``data/``) and optionally ``units`` (a JSON object of
  column names and Phase 1 time units or ``null``), ``encoding`` and ``delimiter`` (how a
  CSV is read; #260) and ``sheet`` (a workbook's worksheet by name); the file as listed,
  with ``sheets`` (a workbook's worksheets, ``null`` for a CSV or a Parquet file) and
  ``preview``;
- ``GET /v1/projects/{pid}/data``: the imported files and their columns;
- ``PATCH /v1/projects/{pid}/data/{file}``: ``{units}``, the declared units of named columns
  changed without importing again (#261); the file as listed;
- ``DELETE /v1/projects/{pid}/data/{file}``: removes the file and its index entry; the
  files that remain;
- ``GET /v1/projects/{pid}/data/{file}/preview``: ``{file, preview}``, the first records again
  (#888);
- ``POST /v1/projects/{pid}/data/{file}/fit``: ``{column}``; the candidate distributions.

The work is ``ithax.service.data_store``'s; this module is the HTTP side, including the
upload's limits: the request may be at most ``MAX_REQUEST_BYTES``, refused from its
``Content-Length`` or as soon as more is read (E189), before Starlette's multipart parser
(``python-multipart``) spools it, and the form may hold only those parts (E184); the file
name and every text part pass ``ithax.service.form_text`` first (#480).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable, Sequence
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ithax.model import data_files
from ithax.model.issues import Issue, pointer
from ithax.service.auth import request_client
from ithax.service.data_store import (
    UNUSABLE,
    ReadOptions,
    checked_units,
    parse_options,
    parse_units,
)
from ithax.service.errors import MALFORMED, ServiceError, malformed
from ithax.service.form_text import form_text
from ithax.service.state import ServiceState, service_state
from ithax.strict_json import is_unicode, unicode_text

__all__ = [
    "MAX_FORM_BYTES",
    "MAX_REQUEST_BYTES",
    "UPLOAD_PARTS",
    "FitRequest",
    "UnitsChange",
    "Uploaded",
    "form_parts",
    "read_form",
    "read_upload",
    "router",
]

router = APIRouter(prefix="/v1/projects")

State = Annotated[ServiceState, Depends(service_state)]

#: What the form may add to the file: its boundaries, headers and the ``units`` part.
MAX_FORM_BYTES = 64 * 2**10
#: The largest upload request (spec 3: 64 MiB plus 64 KiB for the form).
MAX_REQUEST_BYTES = data_files.MAX_FILE_BYTES + MAX_FORM_BYTES

#: What an import may send: the file, and text parts.
UPLOAD_PARTS = ("file", "units", "encoding", "delimiter", "sheet")
#: Every control character (Unicode category Cc: U+0000 to U+001F and U+007F to U+009F).
_EVERY_CONTROL = "".join(chr(code) for code in (*range(0x20), *range(0x7F, 0xA0)))
#: The control characters each text part may hold: `units` is JSON, a tab delimits, and a
#: `sheet` is compared with the workbook's titles only, which can hold any of them, so it
#: takes every one (review of PR #489; `tests/properties/test_listed_sheets_are_choosable.py`).
_CONTROLS = {"units": "\t\n\r", "encoding": "", "delimiter": "\t", "sheet": _EVERY_CONTROL}
#: The longest part name a refusal repeats.
_SHOWN_PART = 200


def _bad(path: str, message: str, hint: str) -> ServiceError:
    return malformed([Issue(code=MALFORMED, component=None, path=path, message=message, hint=hint)])


def _too_large() -> ServiceError:
    message = "The upload is larger than 64 MiB, the most a data file may be."
    hint = "Import a smaller file, such as only the rows and columns the model needs."
    issue = Issue(code=UNUSABLE, component=None, path="/file", message=message, hint=hint)
    return ServiceError(400, UNUSABLE, message, [issue])


def _not_a_form() -> ServiceError:
    return _bad(
        "",
        "The request is not a multipart form holding one file.",
        "Send multipart/form-data with the file in the part 'file'.",
    )


async def _capped(
    request: Request, limit: int, refused: Callable[[], ServiceError]
) -> AsyncGenerator[bytes, None]:
    """The request body, ``refused`` as soon as it is larger than ``limit``."""
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > limit:
            raise refused()
        yield chunk


async def read_form(
    request: Request, takes: Sequence[str], limit: int, refused: Callable[[], ServiceError]
) -> FormData:
    """The form of a request that has the parts it ``takes``, ``file`` among them, for the
    caller to close; E184 when it is none, and ``refused`` over ``limit`` bytes."""
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        raise _not_a_form()
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > limit:
        raise refused()
    parser = MultiPartParser(
        request.headers,
        _capped(request, limit, refused),
        max_files=1,
        max_fields=len(takes) - 1,
        max_part_size=MAX_FORM_BYTES,
    )
    try:
        return await parser.parse()
    except MultiPartException:
        raise _not_a_form() from None


def form_parts(form: FormData, takes: Sequence[str]) -> tuple[UploadFile, dict[str, str]]:
    """The upload's file part and its text parts by name; E184 without a file, and for
    a part sent twice, of the wrong kind, or not one of those the request ``takes``."""
    upload: UploadFile | None = None
    texts: dict[str, str] = {}
    for key, value in form.multi_items():
        if key == "file" and isinstance(value, UploadFile):
            upload = value
        elif key in takes and key != "file" and isinstance(value, str):
            if key in texts:  # one each: a second is not taken in place of the first
                raise _bad(
                    pointer(key),
                    f"The form has the part '{key}' twice.",
                    f"Send the part '{key}' once.",
                )
            texts[key] = value
        elif key in takes:
            raise _bad(
                pointer(key),
                f"The part '{key}' is not " + ("a file." if key == "file" else "text."),
                "Send the file in the part 'file' and the other parts as text.",
            )
        else:  # the name is the client's: shown only when it is short, valid text
            shown = is_unicode(key) and len(key) <= _SHOWN_PART
            raise _bad(
                pointer(key) if shown else "",
                f"The form part '{key}' is not one this request takes."
                if shown
                else "The form has a part this request does not take.",
                "Send only the parts "
                + ", ".join(f"'{part}'" for part in takes[:-1])
                + f" and '{takes[-1]}'.",
            )
    if upload is None:
        raise _bad(
            "/file",
            "The form has no part 'file' holding the file.",
            "Send the file in the part 'file'.",
        )
    return upload, texts


@dataclass(frozen=True)
class Uploaded:
    """A file sent as a form: its name, its bytes, and how the other parts say to read it."""

    name: str
    raw: bytes
    units: dict[str, str | None]
    options: ReadOptions


async def read_upload(request: Request, takes: Sequence[str] = UPLOAD_PARTS) -> Uploaded:
    """The file of a request, which may have the parts it ``takes``, ``file`` among them."""
    form = await read_form(request, takes, MAX_REQUEST_BYTES, _too_large)
    try:
        upload, texts = form_parts(form, takes)
        raw = await upload.read()
        # Each text part through ``form_text`` first (#480); only the form's own cap for the
        # name, whose limits are ``file_name_problem``'s, judged after NFC.
        checked = {
            key: form_text(key, value, max_length=MAX_FORM_BYTES, controls=_CONTROLS[key])
            for key, value in texts.items()
        }
        declared = parse_units(checked.get("units"))
        options = parse_options(
            checked.get("encoding"), checked.get("delimiter"), checked.get("sheet")
        )
        name = form_text("file", upload.filename or "", max_length=MAX_FORM_BYTES)
        return Uploaded(name, raw, declared, options)
    finally:
        await form.close()


@router.post("/{pid}/data")
async def import_data(pid: str, request: Request, state: State) -> dict[str, Any]:
    """Import an uploaded CSV, Excel or Parquet file."""
    await run_in_threadpool(state.data.check_project, pid)
    sent = await read_upload(request)
    who = request_client(request)
    return await run_in_threadpool(
        state.data.upload, pid, sent.name, sent.raw, sent.units, sent.options, who
    )


@router.get("/{pid}/data")
def list_data(pid: str, state: State) -> list[dict[str, Any]]:
    """The imported files and their columns."""
    return state.data.files(pid)


@router.get("/{pid}/data/{file}/preview")
def preview_data(pid: str, file: str, state: State) -> dict[str, Any]:
    """The first records of an imported file, as its import gave them."""
    return state.data.preview(pid, file)


@router.delete("/{pid}/data/{file}")
def delete_data(pid: str, file: str, request: Request, state: State) -> list[dict[str, Any]]:
    """Remove an imported file and its index entry."""
    return state.data.delete(pid, file, request_client(request))


class FitRequest(BaseModel):
    """The body of ``POST .../data/{file}/fit``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    column: str

    _writable = field_validator("column")(lambda value: unicode_text(value))


def _unicode_units(units: dict[str, str | None]) -> dict[str, str | None]:
    """``units`` when every column name and unit is valid Unicode (E184 otherwise)."""
    for column, unit in units.items():
        unicode_text(column)
        unicode_text(unit)
    return units


class UnitsChange(BaseModel):
    """The body of ``PATCH .../data/{file}`` (#261): the columns whose unit changes, each
    to a Phase 1 time unit or ``null``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    units: dict[str, str | None]

    _writable = field_validator("units")(lambda value: _unicode_units(value))


@router.patch("/{pid}/data/{file}")
def change_units(
    pid: str, file: str, body: UnitsChange, request: Request, state: State
) -> dict[str, Any]:
    """Change the declared units of a file's columns without importing it again."""
    units = checked_units(body.units)
    return state.data.change_units(pid, file, units, request_client(request))


@router.post("/{pid}/data/{file}/fit")
def fit_data(pid: str, file: str, body: FitRequest, state: State) -> dict[str, Any]:
    """Fit the spec 1 distributions to a column."""
    return state.data.fit(pid, file, body.column)
