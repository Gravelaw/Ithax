"""``/v1/projects``: list, create and open projects (spec 3 "Endpoints").

The project folder and the registry are ``ithax.service.projects_store``; this module is
the HTTP side. ``POST /v1/projects`` takes ``{name, template?, domain?, path?}``: without
``template`` the project holds the default model of ``domain`` (``process`` by default);
with one it holds the template's model, named after the project, with ``meta.template``
the template's id (AKS-122): an unknown template is 404 with E185, and a ``domain`` that
differs from the template model's is 400 with E184 at ``/domain``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from ithax.model.domain import domains
from ithax.model.issues import Issue
from ithax.service.errors import NOT_ALLOWED, ServiceError, malformed
from ithax.service.paths import fully_qualified
from ithax.service.state import ServiceState, service_state
from ithax.service.templates import find_template
from ithax.strict_json import MAX_WHOLE, unicode_text

__all__ = [
    "ChangeProject",
    "CopyWay",
    "CreateProject",
    "OpenProject",
    "ProjectEntry",
    "may_open",
    "opened",
    "router",
]

router = APIRouter(prefix="/v1/projects")

State = Annotated[ServiceState, Depends(service_state)]


def _domain_names() -> str:
    """The domains a new project may have, as a message lists them."""
    return ", ".join(f"'{name}'" for name in domains()) + " or 'chain'"


class CreateProject(BaseModel):
    """The body of ``POST /v1/projects``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1)
    template: str | None = None
    domain: str | None = None
    path: str | None = None

    _writable = field_validator("name", "template", "path")(lambda value: unicode_text(value))

    @field_validator("domain")
    @classmethod
    def _known(cls, value: str | None) -> str | None:
        """An installed domain (``ithax.model.domain``), or ``chain``."""
        if value is None or value in (*domains(), "chain"):
            return value
        raise PydanticCustomError("literal_error", "unknown domain", {"expected": _domain_names()})


#: What a copy of a registered project is opened as (``projects_store.COPY_WAYS``; #825).
CopyWay = Literal["copy", "replace"]


class OpenProject(BaseModel):
    """The body of ``POST /v1/projects/open``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    path: str
    way: CopyWay | None = Field(default=None, alias="as")

    _writable = field_validator("path")(lambda value: unicode_text(value))


class ChangeProject(BaseModel):
    """The body of ``PATCH /v1/projects/{pid}`` (#97): any of a new ``name``, ``opened``
    ``true`` (opened now), and ``lesson_step`` (a whole number from 0, ``null`` for none)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None = Field(default=None, min_length=1)
    opened: Literal[True] | None = None
    lesson_step: int | None = Field(default=None, ge=0, le=MAX_WHOLE)

    _writable = field_validator("name")(lambda value: unicode_text(value))


class ProjectEntry(BaseModel):
    """A project as ``GET /v1/projects`` lists it (``ProjectRegistry.view``): its record's
    fields, each ``null`` when the project cannot be read (``available`` ``false``), the
    interface's notes, each ``null`` when unknown (#97), and when its model was last saved,
    ``edited`` (#265), and what is wrong with its folder, ``problem`` (#1028). The route's
    ``response_model`` (#250)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str | None
    created: str | None
    layout_version: int | None
    model_revision: int | None
    path: str
    available: bool
    opened: str | None
    template: str | None
    lesson_step: int | None
    edited: str | None
    problem: Literal["silent", "missing", "damaged", "read_only", "newer"] | None


def _absolute(state: ServiceState, path: str) -> Path:
    """``path`` as its canonical path; 400 with E184 when it is not fully qualified."""
    if not fully_qualified(path):
        raise malformed(
            [
                Issue(
                    code="E184",
                    component=None,
                    path="/path",
                    message=f"The request field 'path' is '{path}', which is not a full path.",
                    hint="Give the folder's full path, with its drive on Windows (C:\\...) "
                    "or its share (\\\\server\\share\\...).",
                )
            ]
        )
    return state.projects.named(Path(path))


@router.get("", response_model=list[ProjectEntry])
def list_projects(state: State) -> list[dict[str, Any]]:
    """The registered projects, in the order registered."""
    return state.projects.entries()


def _template_model(state: ServiceState, body: CreateProject) -> dict[str, Any]:
    """The model of a project made from ``body.template``: the template's model with
    ``meta.name`` the project's name and ``meta.template`` the template's id."""
    assert body.template is not None
    package = find_template(state, body.template)
    model = copy.deepcopy(dict(package.model))
    if body.domain is not None and body.domain != model["domain"]:
        raise malformed(
            [
                Issue(
                    code="E184",
                    component=None,
                    path="/domain",
                    message=f"The request field 'domain' is '{body.domain}', but the template "
                    f"'{package.id}' is a '{model['domain']}' model.",
                    hint="Leave 'domain' out when starting from a template, or give the "
                    "template's own.",
                )
            ]
        )
    model["meta"] = {**model["meta"], "name": body.name, "template": package.id}
    return model


@router.post("")
def create_project(body: CreateProject, state: State) -> dict[str, Any]:
    """Create a project, from nothing or from a template, and register it."""
    if body.domain is None and "domain" in body.model_fields_set:
        # Optional only so that a template's model can set it; null is not a domain.
        raise malformed(
            [
                Issue(
                    code="E184",
                    component=None,
                    path="/domain",
                    message="The request field 'domain' is null, which is not a domain.",
                    hint=f"Give {_domain_names()}, or leave 'domain' out.",
                )
            ]
        )
    folder = None if body.path is None else _absolute(state, body.path)
    if body.template is None:
        return state.projects.create(body.name, body.domain or "process", folder)
    model = _template_model(state, body)
    return state.projects.create(body.name, model["domain"], folder, model)


@router.patch("/{pid}")
def change_project(pid: str, body: ChangeProject, state: State) -> dict[str, Any]:
    """Rename a project, note that it was opened, or keep its lesson's step (#97)."""
    given = body.model_fields_set
    # 'name' and 'opened' have no null; 'lesson_step' null clears the step.
    nulls = [key for key in ("name", "opened") if key in given and getattr(body, key) is None]
    if not given or nulls:
        raise malformed(
            [
                Issue(
                    code="E184",
                    component=None,
                    path="",
                    message="The request changes nothing: give 'name', 'opened' or 'lesson_step'.",
                    hint="Send a new 'name', 'opened': true, or 'lesson_step' (a whole number "
                    "from 0, or null).",
                )
            ]
        )
    state.projects.folder(pid)  # 404 with E185 for an unknown project, before any change
    if body.name is not None:
        state.models.rename(pid, body.name)
    fields: tuple[str, ...] = ("opened", "lesson_step")
    notes: dict[str, Any] = {key: getattr(body, key) for key in fields if key in given}
    if notes:
        state.projects.note(pid, notes)
    return state.projects.entry(pid)


@router.post("/{pid}/remove")
def remove_project(pid: str, state: State) -> dict[str, Any]:
    """Take a project off the list; its folder is kept (#97). A ``POST`` to its own path, as
    ``/open`` is, not ``DELETE /v1/projects/{pid}``: a client that folds dot segments turns
    ``DELETE .../data/..`` into that, which would take the project off the list."""
    # In the project's write hold, which starting a run takes too, so no run can start
    # between the check and the removal (review of PR #200).
    with state.models.locked(pid):
        _needs_no_run(state, pid, "it is not taken off the list", "remove the project")
        return state.projects.remove(pid)


def _needs_no_run(state: ServiceState, pid: str, refused: str, then: str) -> None:
    """409 with E188 while project ``pid`` has a run that has not ended."""
    unfinished = state.runs.unfinished(pid)
    if unfinished:
        raise ServiceError(
            409,
            NOT_ALLOWED,
            f"The project '{pid}' has a run that is queued or running "
            f"({', '.join(unfinished)}), so {refused}: its run status "
            f"and cancel need it. Cancel the run or let it end, then {then}.",
        )


def may_open(state: ServiceState, pid: str, way: CopyWay | None) -> None:
    """409 with E188 when a copy cannot take the place of project ``pid`` yet."""
    if way == "replace":
        _needs_no_run(state, pid, "it is not replaced", "open the copy")


def opened(
    state: ServiceState, pid: str, way: CopyWay | None, step: Callable[[], dict[str, Any]]
) -> dict[str, Any]:
    """``step``, which registers a folder of project ``pid``. In the place of another one it
    is made in the project's write hold, as a removal is, once no run needs that one (#825)."""
    if way != "replace":
        return step()
    with state.models.locked(pid):
        may_open(state, pid, way)
        return step()


@router.post("/open")
def open_project(body: OpenProject, state: State) -> dict[str, Any]:
    """Register an existing project folder."""
    path = _absolute(state, body.path)
    pid = state.projects.record_at(path).id
    return opened(state, pid, body.way, lambda: state.projects.open(path, body.way))
