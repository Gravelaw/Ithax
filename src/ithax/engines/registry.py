"""Engine discovery and selection (spec 1 "Engine contract" and "Top-level keys").

Adapters are Python entry points in group ``ithax.engines``, each naming a class that
implements ``EngineAdapter``; the product's own adapters are registered the same way in
its ``pyproject.toml`` (confirmed by ``docs/research/spec-1-plugin-mechanisms.md``).

``discover`` loads each through ``ithax.model.extensions.find``, which leaves out, never
fatal, what does not load or shares a name, with an E103 issue (#816). ``_adapter`` refuses:

- a class that cannot be created with no arguments, whose object does not provide the
  ``EngineAdapter`` members (with ``name`` and ``version`` as text), whose ``capabilities()``
  fails or does not return ``Capabilities``, or whose ``name`` differs from its entry point's;
- one that gives a domain or a component type that no installed domain (``ithax.model.domain``)
  has, or describes a type otherwise than its domain does: a model of it would fail while it
  loads, and ``GET /v1/schema`` describes the types by name alone (#580).

A product adapter imports its engine where it runs, so loading one costs the service no
engine (#658): an engine that is not installed is found here, by its missing metadata, and
one that is installed but does not import fails its run (E190); ``ithax.install_check``
imports each.

``installed`` runs discovery once per process, and ``installed_adapters`` gives its adapters.
``installed_engines`` turns adapters into the model layer's ``InstalledEngine`` records. A
domain no installed adapter handles is E102.
``select_adapter`` picks the adapter for a model's ``domain`` and ``run.engine`` by the
spec 1 "Top-level keys" rule, with E102 at ``/domain`` or ``/run/engine``.
"""

from __future__ import annotations

import functools
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points

from ithax.engines.adapter import Capabilities, EngineAdapter
from ithax.model.catalogue import BlockType
from ithax.model.domain import domains
from ithax.model.extensions import Refused, find
from ithax.model.issues import Issue
from ithax.model.validation import InstalledEngine, engine_issues

__all__ = [
    "ENTRY_POINT_GROUP",
    "PRODUCT_ENGINES",
    "Discovery",
    "Selection",
    "discover",
    "installed",
    "installed_adapters",
    "installed_engines",
    "load_adapters",
    "select_adapter",
]

# Spec 1 "Engine contract": renamed with the placeholder package before the first release.
ENTRY_POINT_GROUP = "ithax.engines"

#: The names of the product's own engines, which no extension may take (#816).
PRODUCT_ENGINES = frozenset({"highs", "mesa", "pysd", "pyvrp", "scip", "simpy"})


@dataclass(frozen=True)
class Discovery:
    """The adapters found, by entry-point name in name order, and an E103 for each left out."""

    adapters: Mapping[str, EngineAdapter]
    issues: tuple[Issue, ...]


def discover() -> Discovery:
    """Every installed adapter that loads, and why each other one is left out.

    Reads the entry points afresh on each call; ``installed`` keeps the first result for the
    process.
    """
    found = find(entry_points(group=ENTRY_POINT_GROUP), "engine", PRODUCT_ENGINES, _adapter)
    return Discovery(found.items, found.issues)


def load_adapters() -> dict[str, EngineAdapter]:
    """Every installed adapter that loads, by entry-point name, in name order."""
    return dict(discover().adapters)


def _adapter(name: str, kind: object) -> EngineAdapter:
    """The adapter that the entry point ``name`` gives as the class ``kind``."""
    if not callable(kind):
        raise Refused("it does not name a class")
    adapter = kind()
    if not (
        isinstance(adapter, EngineAdapter)
        and isinstance(adapter.name, str)
        and isinstance(adapter.version, str)
    ):
        raise Refused("its object does not provide the EngineAdapter members")
    if adapter.name != name:
        raise Refused(f"its adapter is named {adapter.name!r}")
    capabilities = adapter.capabilities()
    if not isinstance(capabilities, Capabilities):
        raise Refused("its capabilities() does not return Capabilities")
    unknown = _unknown(capabilities)
    if unknown is not None:
        raise Refused(unknown)
    return adapter


def _unknown(capabilities: Capabilities) -> str | None:
    """What ``capabilities`` gives that no installed domain has, or ``None``."""
    if not capabilities.domains:
        return "it gives no domain"
    known: dict[str, BlockType] = {}
    for name in capabilities.domains:
        if name not in domains():
            return f"Ithax has no domain {name!r}"
        known.update(domains()[name].component_types)
    for name, block in capabilities.component_types.items():
        if name not in known:
            return f"its domains have no component type {name!r}"
        if block != known[name]:
            return f"it describes the component type {name!r} otherwise than its domain does"
    return None


@functools.cache
def installed() -> Discovery:
    """What discovery found on the first call, kept for the process.

    An engine installed later is found after a restart (spec 1 "Engine contract").
    """
    return discover()


def installed_adapters() -> Mapping[str, EngineAdapter]:
    """The installed adapters (``installed``)."""
    return installed().adapters


def installed_engines(
    adapters: Mapping[str, EngineAdapter] | None = None,
) -> tuple[InstalledEngine, ...]:
    """The engines that engine selection sees: one per adapter, by name.

    ``adapters`` defaults to ``installed_adapters()``.
    """
    if adapters is None:
        adapters = installed_adapters()
    return tuple(
        InstalledEngine(name, adapters[name].capabilities().domains) for name in sorted(adapters)
    )


@dataclass(frozen=True)
class Selection:
    """The adapter chosen for a model, or the issues that stop the choice.

    ``adapter`` is ``None`` exactly when ``issues`` holds the E102 issue: no single engine
    handles the domain.
    """

    adapter: EngineAdapter | None
    issues: tuple[Issue, ...]


def select_adapter(
    domain: str,
    engine: str | None,
    adapters: Mapping[str, EngineAdapter] | None = None,
) -> Selection:
    """The adapter for a model of ``domain`` whose ``run.engine`` is ``engine`` (``None``
    when the file has none), by spec 1 "Top-level keys".

    ``adapters`` defaults to ``installed_adapters()``.
    """
    if adapters is None:
        adapters = installed_adapters()
    issues = engine_issues(domain, engine, installed_engines(adapters))
    if issues:
        return Selection(None, tuple(issues))
    chosen = {
        name: adapter
        for name, adapter in adapters.items()
        if domain in adapter.capabilities().domains and engine in (None, name)
    }
    # engine_issues found exactly one engine, or several and the domain's default.
    adapter = (
        next(iter(chosen.values()))
        if len(chosen) == 1
        else chosen[domains()[domain].default_engine]
    )
    return Selection(adapter, ())
