"""``POST /v1/projects/import``: open a project from its zip (spec 3 "Endpoints", the import
note; #825).

The zip is sent as a form, in the part ``file``, with what a copy is opened as in the part
``as``. It is spooled to a temporary file, never held whole in memory, checked and unpacked by
``ithax.service.project_zip`` into a new folder under the data folder, and registered as
``POST /v1/projects/open`` registers a folder.
"""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from ithax.model.issues import Issue
from ithax.service.data import MAX_FORM_BYTES, form_parts, read_form
from ithax.service.errors import MALFORMED, ServiceError, malformed
from ithax.service.project_zip import MAX_ZIP_BYTES, packed, unpack, zip_refused
from ithax.service.projects import CopyWay, may_open, opened
from ithax.service.projects_store import COPY_WAYS
from ithax.service.state import ServiceState, service_state

__all__ = ["router"]

router = APIRouter(prefix="/v1/projects")

State = Annotated[ServiceState, Depends(service_state)]

_PARTS = ("file", "as")


def _too_large() -> ServiceError:
    return zip_refused(
        f"The zip is larger than {MAX_ZIP_BYTES // 2**30} GiB, the most a project's zip may be.",
        "Unpack it yourself and open the folder, or export it again without its past runs.",
    )


def _way(given: str | None) -> CopyWay | None:
    if given is None or given in COPY_WAYS:
        return cast(CopyWay | None, given)
    raise malformed(
        [
            Issue(
                code=MALFORMED,
                component=None,
                path="/as",
                message="The form part 'as' is not 'copy' or 'replace'.",
                hint="Send 'copy' for a separate copy, 'replace' for the place of the project "
                "it is a copy of, or no such part.",
            )
        ]
    )


@router.post("/import")
async def import_project(request: Request, state: State) -> dict[str, Any]:
    """Open the project in an uploaded zip."""
    form = await read_form(request, _PARTS, MAX_ZIP_BYTES + MAX_FORM_BYTES, _too_large)
    try:
        upload, texts = form_parts(form, _PARTS)
        way = _way(texts.get("as"))

        def take() -> dict[str, Any]:
            # Unpacked before the project's write hold is taken: it can last minutes.
            with packed(upload.file) as zipped, state.projects.arriving() as folder:
                record = zipped.record
                state.projects.not_a_copy(record, way)
                may_open(state, record.id, way)
                unpack(zipped, folder)
                return opened(
                    state, record.id, way, lambda: state.projects.take(record, folder, way)
                )

        return await run_in_threadpool(take)
    finally:
        await form.close()
