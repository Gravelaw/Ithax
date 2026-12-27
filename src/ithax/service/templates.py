"""``/v1/templates``: the template gallery (spec 3 "Endpoints"; spec 4 "Template package").

The service serves the packages of ``ServiceConfig.templates_dir``, read at each request
(AKS-122, owner to confirm). A package with any issue (E195, or its model's own) is not
served, and its issues are logged. ``GET /v1/templates`` is the served packages'
``template.json`` objects in ``id`` order; ``GET /v1/templates/{tid}`` is
``{template, lesson, expected, model}``; an id that is not a served package is 404 with E185, with
the package's issues when its folder exists. ``find_template`` is shared with
``POST /v1/projects``, which copies a template's model.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from ithax.model.validation import IDENTIFIER_PATTERN
from ithax.service.errors import NOT_FOUND, ServiceError
from ithax.service.state import ServiceState, service_state
from ithax.templates import TemplatePackage, load_package, package_folders

__all__ = ["find_template", "router", "served_templates"]

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/templates")

State = Annotated[ServiceState, Depends(service_state)]


def _load(state: ServiceState, folder: Path) -> TemplatePackage | ServiceError:
    result = load_package(folder, adapters=state.adapters)
    if result.package is not None:
        return result.package
    _log.warning(
        "The template '%s' cannot be served: %s",
        folder.name,
        "; ".join(f"{issue.code} at '{issue.path}': {issue.message}" for issue in result.issues),
    )
    return ServiceError(
        404,
        NOT_FOUND,
        f"The template '{folder.name}' cannot be used; its issues are listed.",
        result.issues,
    )


def served_templates(state: ServiceState) -> list[TemplatePackage]:
    """The packages the service serves, in ``id`` order."""
    root = state.config.templates_dir
    if root is None:
        return []
    loaded = [_load(state, folder) for folder in package_folders(root)]
    return [package for package in loaded if isinstance(package, TemplatePackage)]


def find_template(state: ServiceState, tid: str) -> TemplatePackage:
    """The served package ``tid``; 404 with E185 otherwise (with the package's issues
    when its folder exists). An id that is not an identifier names no folder, so nothing
    outside the templates folder is ever read."""
    root = state.config.templates_dir
    if root is None or IDENTIFIER_PATTERN.fullmatch(tid) is None or not (root / tid).is_dir():
        raise ServiceError(404, NOT_FOUND, f"There is no template '{tid}'.")
    loaded = _load(state, root / tid)
    if isinstance(loaded, ServiceError):
        raise loaded
    return loaded


def template_entry(package: TemplatePackage) -> dict[str, Any]:
    """``template.json`` as written, with the ``domain`` of the package's model, so a client
    can tell which templates it can open (#537)."""
    return {**package.template, "domain": package.model["domain"]}


@router.get("")
def list_templates(state: State) -> list[dict[str, Any]]:
    """Every served template's ``template.json`` with its model's ``domain``, in ``id``
    order."""
    return [template_entry(package) for package in served_templates(state)]


@router.get("/{tid}")
def get_template(tid: str, state: State) -> dict[str, Any]:
    """One template's ``template.json``, ``lesson.md`` text, ``expected.json`` and
    ``model.json``, which tells the learner's own version from the lesson's (#598)."""
    package = find_template(state, tid)
    return {
        "template": template_entry(package),
        "lesson": package.lesson_text,
        "expected": list(package.expected_document),
        "model": package.model,
    }
