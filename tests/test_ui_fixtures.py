"""The interface's component tests read the service's component types from a fixture.

``ui/src/test/component-types.json`` must equal what ``GET /v1/schema`` serves under
``x-component-types`` (spec 3 "Endpoints"), so that the Canvas's tests (AKS-136) build its
forms from the same descriptions as the real service. Regenerate it with::

    python -c "import json; from ithax.engines.registry import installed_adapters; \\
    from ithax.service.engines import composed_schema; \\
    print(json.dumps(composed_schema(installed_adapters())['x-component-types'], indent=2))" \\
    > ui/src/test/component-types.json

``ui/src/test/domains.json`` holds ``x-domains`` in the same way (#604).

``ui/src/test/worded-issues.json`` holds broken models and the issues the service finds in
each: ``set`` and ``remove`` say, by JSON pointer, how a case differs from its base model.
The interface writes a sentence of its own for each (#596; ``ui/src/issues/issueWords.test.ts``),
and reads parts of the service's message for it, so a message that changes here must be looked
at there. ``ITHAX_WRITE_FIXTURES=1`` writes the issues afresh.
"""

import copy
import json
import os
from pathlib import Path
from typing import Any

from ithax.engines.registry import installed_adapters, installed_engines
from ithax.files import atomic_write
from ithax.model.loading import load_document
from ithax.service.engines import COMPONENT_TYPES_KEY, DOMAINS_KEY, composed_schema

DOMAINS = Path(__file__).resolve().parents[1] / "ui" / "src" / "test" / "domains.json"
FIXTURE = Path(__file__).resolve().parents[1] / "ui" / "src" / "test" / "component-types.json"
WORDED = Path(__file__).resolve().parents[1] / "ui" / "src" / "test" / "worded-issues.json"


def _at(document: Any, pointer: str) -> tuple[Any, Any]:
    """What holds the place at ``pointer``, and its key there."""
    *parents, last = pointer.split("/")[1:]
    held = document
    for key in parents:
        held = held[int(key)] if isinstance(held, list) else held.setdefault(key, {})
    return held, int(last) if isinstance(held, list) else last


def _broken(base: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    document = copy.deepcopy(base)
    for pointer, value in case["set"].items():
        held, key = _at(document, pointer)
        if isinstance(held, list) and key == len(held):
            held.append(copy.deepcopy(value))
        else:
            held[key] = copy.deepcopy(value)
    for pointer in case["remove"]:
        held, key = _at(document, pointer)
        del held[key]
    return document


def _issues(document: dict[str, Any]) -> list[dict[str, str | None]]:
    loaded = load_document(document, engines=installed_engines())
    found = [*loaded.issues]
    if loaded.model is not None and not any(issue.severity == "error" for issue in found):
        domain = loaded.model.domain
        adapters = installed_adapters().values()
        adapter = next(one for one in adapters if domain in one.capabilities().domains)
        found += adapter.validate(loaded.model)
    return [issue.as_dict() for issue in found]


def test_the_interface_words_the_issues_the_service_finds() -> None:
    kept = json.loads(WORDED.read_text(encoding="utf-8"))
    found = [
        {**case, "issues": _issues(_broken(kept["bases"][case["base"]], case))}
        for case in kept["cases"]
    ]
    if os.environ.get("ITHAX_WRITE_FIXTURES") == "1":
        text = json.dumps({**kept, "cases": found}, indent=1, ensure_ascii=False)
        atomic_write(WORDED, (text + "\n").encode())
    assert found == json.loads(WORDED.read_text(encoding="utf-8"))["cases"]
    assert all(case["issues"] for case in found)


def test_the_interface_fixture_equals_the_services_component_types() -> None:
    served = composed_schema(installed_adapters())[COMPONENT_TYPES_KEY]
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == served


def test_the_interface_fixture_equals_the_services_domains() -> None:
    served = composed_schema(installed_adapters())[DOMAINS_KEY]
    assert json.loads(DOMAINS.read_text(encoding="utf-8")) == served
