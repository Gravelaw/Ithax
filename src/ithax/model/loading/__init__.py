"""Load a model file into the typed model of ``ithax.model.model``.

Order of work:

1. ``load_text`` reads the file's bytes as UTF-8 JSON. Text that is not JSON, ``NaN`` or
   ``Infinity``, a number with more digits than Python reads, nesting deeper than the JSON
   reader allows, and a key written twice in one object are E100 issues: the file does not
   match the schema (spec 1 "Validation issues").
2. ``load_document`` runs the schema pass (``ithax.model.schema.schema_pass``, E100 and
   E101). A file with a schema issue is not built.
3. It then builds the typed ``Model``: every quantity converted to SI (spec 1 "Units"),
   every ``{"$param": "id"}`` kept as a ``ParamRef``, every distribution checked against
   spec 1 "Distributions", every component's ``params`` against the ``process`` catalogue,
   and every experiment default of spec 1 "Experiments" filled in.
4. On a model that builds, it runs the meaning pass (``ithax.model.validation``), with
   the project's data index (``ithax.model.data``) for ``empirical`` ``data`` references.
   ``build_document`` stops after step 3.

Building reports, with its spec 1 code, every problem that stops a value from being
converted: E102 (no single engine for the ``domain``, checked first with
``ithax.model.validation.engine_issues`` against the installed engines), E120 (unknown
type), E121 (unknown setting), E122 (required setting missing), E123 (a value of the wrong
kind), E130 (a connection end that is not ``<id>.<port>``), E140 and E141 (quantities),
E150 (a scenario setting an unknown parameter, whose value cannot be typed without it) and
E160 (a distribution that is not one of spec 1's). Checks across the model are the
meaning pass's: identifiers, settings that name components, and the connection graph
(AKS-89); parameters, ranges, consistency of distribution fields, data references,
experiments and metric names (AKS-90); warnings follow (AKS-91).

The installed engines for E102 are the ``engines`` argument of each function. When it is
``None`` (the default), they are ``ithax.engines.registry.installed_engines()``: the
discovered adapters (the model layer's stand-in for ``optimization`` is gone since
AKS-108, when that domain got its adapter). The
registry is imported when first needed, not at module level, because ``ithax.engines``
imports the model layer; ``ithax.model`` therefore imports without ``ithax.engines``.

A file with any error issue gives no model. Building lists its issues in document order;
the meaning pass's follow, grouped by rule.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from ithax.model.data import EMPTY_DATA_INDEX, DataIndex
from ithax.model.issues import Issue
from ithax.model.loading._common import (
    _DEFAULT_FIDELITY,
    _DEFAULT_TARGET,
    SEED_LIMIT,
    LoadResult,
    SeedSource,
    _Partial,
)
from ithax.model.loading.building import (
    _Builder,
)
from ithax.model.loading.chain import load_chain
from ithax.model.loading.reading import (
    _duplicate_key_issues,
    _parse_int,
    _reject_constant,
    _too_deep,
    _Unreadable,
    _unreadable,
)
from ithax.model.model import Model, RunSettings
from ithax.model.schema import schema_pass
from ithax.model.validation import InstalledEngine, meaning_pass, value_issues
from ithax.strict_json import too_deep

__all__ = [
    "SEED_LIMIT",
    "LoadResult",
    "ModelLoadError",
    "SeedSource",
    "build_document",
    "load_document",
    "load_model",
    "load_text",
]


class ModelLoadError(Exception):
    """Raised by ``load_model`` when the file has error issues; ``issues`` lists them all."""

    def __init__(self, issues: Sequence[Issue]) -> None:
        self.issues = tuple(issues)
        summary = "; ".join(f"{issue.code} at '{issue.path}': {issue.message}" for issue in issues)
        super().__init__(f"the model file has {len(self.issues)} issue(s): {summary}")


def load_model(
    path: str | Path,
    *,
    seed_source: SeedSource | None = None,
    data: DataIndex = EMPTY_DATA_INDEX,
    engines: Sequence[InstalledEngine] | None = None,
) -> Model:
    """Load the model file at ``path``.

    Raises ``ModelLoadError`` carrying every issue when any issue is an error. A file that
    cannot be opened raises ``OSError``, as from ``open``: the caller chose the path.
    ``seed_source`` gives the seed of an experiment that has none (default: a random
    integer from 0 to ``SEED_LIMIT`` - 1 from the operating system's generator). ``data``
    is the project's data index (default: nothing imported; the import endpoint builds
    one at M6). ``engines`` are the installed engines (default: the discovered ones).
    """
    result = load_text(Path(path).read_bytes(), seed_source=seed_source, data=data, engines=engines)
    if result.model is None:
        raise ModelLoadError(result.issues)
    return result.model


def load_text(
    text: str | bytes,
    *,
    seed_source: SeedSource | None = None,
    data: DataIndex = EMPTY_DATA_INDEX,
    engines: Sequence[InstalledEngine] | None = None,
) -> LoadResult:
    """Load a model from JSON text; bytes are read as UTF-8, with or without a BOM."""
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8-sig")
        except UnicodeDecodeError:
            return _unreadable(
                "The file is not UTF-8 text, so it cannot be read as a model file.",
                "Save the file as UTF-8.",
            )
    # id of an object -> (the object, its keys written more than once). The object is held
    # so that its id cannot be reused by another object while the file is parsed (a value
    # replaced by a later duplicate key would otherwise be freed).
    duplicates: dict[int, tuple[dict[str, Any], list[str]]] = {}

    def make_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        made = dict(pairs)
        if len(made) != len(pairs):
            seen: set[str] = set()
            repeated: list[str] = []
            for key, _ in pairs:
                if key in seen and key not in repeated:
                    repeated.append(key)
                seen.add(key)
            duplicates[id(made)] = (made, repeated)
        return made

    try:
        # The model file's own strict reader: duplicate keys, digit limits and constants each
        # become a coded issue that names their place, which read_json cannot give (#99, P5).
        document = json.loads(  # noqa: TID251
            text,
            object_pairs_hook=make_object,
            parse_constant=_reject_constant,
            parse_int=_parse_int,
        )
    except _Unreadable as problem:
        return _unreadable(problem.message, problem.hint)
    except json.JSONDecodeError as error:
        return _unreadable(
            f"The file is not valid JSON: reading stops at line {error.lineno}, "
            f"column {error.colno}.",
            "Correct the JSON at that place; a JSON validator shows what is wrong.",
        )
    except RecursionError:
        return _too_deep()
    # An object replaced by a later duplicate key has gone, but the object holding that
    # duplicate key is in the document, so a duplicate always yields an issue here.
    if duplicates and (issues := _duplicate_key_issues(document, duplicates)):
        return LoadResult(None, tuple(issues))
    return load_document(document, seed_source=seed_source, data=data, engines=engines)


def load_document(
    document: object,
    *,
    seed_source: SeedSource | None = None,
    data: DataIndex = EMPTY_DATA_INDEX,
    engines: Sequence[InstalledEngine] | None = None,
) -> LoadResult:
    """Load a model from a parsed JSON document: the schema pass, building, then the
    meaning pass (``ithax.model.validation``) on a model that builds, with ``data`` as
    the project's data index (default: nothing imported).

    ``document`` is not changed. The model may share the JSON values of a component's
    ``ui`` and of ``run.target`` and ``run.fidelity`` with it.
    """
    if too_deep(document):
        return _too_deep()
    if isinstance(document, dict) and document.get("domain") == "chain":
        return _chain(document, seed_source, data, engines)
    built, partial = _build(document, seed_source, engines)
    if built.model is None:
        if partial is None:
            return built
        # Every error at once (#92): a block that cannot be built does not hide the value
        # checks of the blocks that can; checks across the model wait for one that builds.
        return LoadResult(None, (*built.issues, *_in_the_file(partial)))
    issues = (*built.issues, *meaning_pass(built.model, data))
    if any(issue.severity == "error" for issue in issues):
        return LoadResult(None, issues)
    return LoadResult(built.model, issues)


def _chain(
    document: dict[str, Any],
    seed_source: SeedSource | None,
    data: DataIndex,
    engines: Sequence[InstalledEngine] | None,
) -> LoadResult:
    """A ``chain`` file (spec 5; #443): the schema pass, then each member loaded as a model
    file of its own (``ithax.model.loading.chain``)."""
    schema_issues = schema_pass(document)
    if schema_issues:
        return LoadResult(None, tuple(schema_issues))
    raw = document.get("run")
    run = (
        RunSettings(target=raw["target"], fidelity=raw["fidelity"], engine=raw.get("engine"))
        if raw is not None
        else RunSettings(target=_DEFAULT_TARGET, fidelity=_DEFAULT_FIDELITY, engine=None)
    )
    return load_chain(
        document,
        lambda member: load_document(member, seed_source=seed_source, data=data, engines=engines),
        run,
    )


def build_document(
    document: object,
    *,
    seed_source: SeedSource | None = None,
    engines: Sequence[InstalledEngine] | None = None,
) -> LoadResult:
    """The schema pass and building only, without the meaning pass.

    The model it returns has every value converted but is not checked across the model
    (identifiers, references, connections): use ``load_document`` for a model to run.
    This step exists on its own so that building can be tested on fragments of a model.
    """
    return _build(document, seed_source, engines)[0]


def _in_the_file(partial: _Partial) -> tuple[Issue, ...]:
    """The value checks of a partly built model (``value_issues``), each at its place in
    the file: ``/<list>/<i>`` of the partial model is the ``kept[list][i]``-th entry of
    that list in the file (review of PR #198: experiments as well as components)."""
    found = []
    for issue in value_issues(partial.model):
        parts = issue.path.split("/", 3)
        kept = partial.kept.get(parts[1]) if len(parts) >= 3 else None
        if kept is not None and parts[2].isdigit():
            parts[2] = str(kept[int(parts[2])])
            issue = replace(issue, path="/".join(parts))
        found.append(issue)
    return tuple(found)


def _build(
    document: object,
    seed_source: SeedSource | None,
    engines: Sequence[InstalledEngine] | None,
) -> tuple[LoadResult, _Partial | None]:
    schema_issues = schema_pass(document)
    if schema_issues:
        return LoadResult(None, tuple(schema_issues)), None
    assert isinstance(document, dict)  # the schema requires an object
    builder = _Builder(
        document,
        seed_source or _random_seed,
        _installed_engines() if engines is None else engines,
    )
    model = builder.build()
    issues = tuple(builder.issues)
    if model is None or any(issue.severity == "error" for issue in issues):
        return LoadResult(None, issues), builder.partial
    return LoadResult(model, issues), None


def _installed_engines() -> tuple[InstalledEngine, ...]:
    # Imported here, not at module level: ithax.engines imports the model layer (see the
    # module docstring and docs/DECISIONS.md, AKS-97).
    from ithax.engines.registry import installed_engines

    return installed_engines()


def _random_seed() -> int:
    # The operating system's generator, not Python's global random generator: a seed the
    # file leaves out is the root of the spec 1 stream scheme, not a draw from it.
    return secrets.randbelow(SEED_LIMIT)
