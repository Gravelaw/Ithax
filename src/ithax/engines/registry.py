"""Engine discovery and selection (spec 1 "Engine contract" and "Top-level keys").

Adapters are Python entry points in group ``ithax.engines``, each naming a class that
implements ``EngineAdapter``; the product's own adapters are registered the same way in
its ``pyproject.toml`` (confirmed by ``docs/research/spec-1-plugin-mechanisms.md``).

``discover`` lists the entry points without importing them, then loads each inside a guard.
Left out, never fatal, each with an E103 issue that names its package and a line in the log
(#816):

- an extension (an entry point of another package) that takes the name of one of the
  product's engines, without importing it;
- every entry point whose name is shared with another, without importing either;
- one that fails to import, whose object cannot be created with no arguments, whose
  object does not provide the ``EngineAdapter`` members (with ``name`` and ``version`` as
  text), whose ``capabilities()`` fails or does not return ``Capabilities`` or
  gives its domains as one text, or whose ``name`` differs from its entry-point name;
- one that gives a domain or a component type that Ithax does not have, or describes a type
  otherwise than the catalogue does: a model of it would fail while it loads, and
  ``GET /v1/schema`` describes the types by name alone (#580).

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
import logging
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import EntryPoint, entry_points
from types import MappingProxyType

from ithax.engines.adapter import Capabilities, EngineAdapter
from ithax.model.catalogue import ALL_TYPES, COMPONENT_TYPES, DOMAINS
from ithax.model.issues import Issue
from ithax.model.validation import InstalledEngine, engine_issues
from ithax.model.validation.engines import DEFAULT_ENGINES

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

_log = logging.getLogger(__name__)


#: The names of the product's own engines, which no extension may take (#816).
PRODUCT_ENGINES = frozenset({"highs", "mesa", "pysd", "scip", "simpy"})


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
    adapters: dict[str, EngineAdapter] = {}
    issues: list[Issue] = []
    named: list[EntryPoint] = []
    for point in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda point: point.name):
        if point.name in PRODUCT_ENGINES and not _is_product(point):
            issues.append(_left_out([point], "Ithax's own engine has this name"))
        else:
            named.append(point)
    counts = Counter(point.name for point in named)
    for name in counts:
        points = [point for point in named if point.name == name]
        if len(points) > 1:
            issues.append(_left_out(points, "they share one name"))
            continue
        found = _load(points[0])
        if isinstance(found, Issue):
            issues.append(found)
        else:
            adapters[name] = found
    return Discovery(MappingProxyType(adapters), tuple(issues))


def load_adapters() -> dict[str, EngineAdapter]:
    """Every installed adapter that loads, by entry-point name, in name order."""
    return dict(discover().adapters)


def _is_product(point: EntryPoint) -> bool:
    """Whether the entry point is of the product's own package, whatever class it names. One
    made without a package (a test's) goes by its class."""
    package = getattr(point, "dist", None)
    return point.value.startswith("ithax.") if package is None else package.name == "ithax"


def _source(point: EntryPoint) -> str:
    """The package an entry point comes from, with its version, and the class it names."""
    package = getattr(point, "dist", None)
    if package is None:
        return point.value
    # A package whose metadata names neither gives None for each.
    return f"{package.name or 'a package without a name'} {package.version or ''}".strip() + (
        f", {point.value}"
    )


def _left_out(points: Sequence[EntryPoint], why: str, *, error: bool = False) -> Issue:
    """E103 for the entry points of one name that are left out, after logging it; with
    ``error``, the log holds the exception being handled too."""
    sources = "; ".join(_source(point) for point in points)
    own = all(_is_product(point) for point in points)
    kind = "Ithax's own engine" if own else "The engine extension"
    message = f"{kind} {points[0].name!r} ({sources}) is left out: {why}."
    _log.warning("%s", message, exc_info=error)
    return Issue(
        "E103",
        None,
        "",
        message,
        ("Install Ithax again" if own else "Update or uninstall the package")
        + ", then start Ithax again. The other engines work.",
    )


def _load(point: EntryPoint) -> EngineAdapter | Issue:
    """The adapter an entry point names, or why it is left out."""
    try:
        adapter = point.load()()
        problem = _problem(point, adapter)
        if problem is None:
            assert isinstance(adapter, EngineAdapter)  # _problem checked it
            return adapter
    except KeyboardInterrupt:  # the user's
        raise
    except BaseException as error:  # sys.exit() in a module, a panic in a Rust one
        return _left_out([point], f"it failed to load ({_said(error)})", error=True)
    return _left_out([point], problem)


def _said(error: BaseException) -> str:
    """An extension's error in words, cut at 500 characters; its own ``__str__`` may fail too."""
    try:
        said = f"{type(error).__name__}: {error}"
        return said if len(said) <= 500 else f"{said[:500]}..."
    except Exception:
        return type(error).__name__


def _problem(point: EntryPoint, adapter: object) -> str | None:
    """Why ``adapter``, made from ``point``, cannot be used, or ``None``."""
    if not (
        isinstance(adapter, EngineAdapter)
        and isinstance(adapter.name, str)
        and isinstance(adapter.version, str)
    ):
        return "its object does not provide the EngineAdapter members"
    if adapter.name != point.name:
        return f"its adapter is named {adapter.name!r}"
    capabilities = adapter.capabilities()
    if not isinstance(capabilities, Capabilities):
        return "its capabilities() does not return Capabilities"
    return _unknown(capabilities)


def _unknown(capabilities: Capabilities) -> str | None:
    """What ``capabilities`` gives that Ithax does not have, or ``None``."""
    if not capabilities.domains:
        return "it gives no domain"
    known = [name for domain in capabilities.domains for name in COMPONENT_TYPES.get(domain, {})]
    for domain in capabilities.domains:
        if domain not in DOMAINS:
            return f"Ithax has no domain {domain!r}"
    for name, block in capabilities.component_types.items():
        if name not in known:
            return f"its domains have no component type {name!r}"
        if block != ALL_TYPES[name]:
            return f"it describes the component type {name!r} otherwise than Ithax does"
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
    adapter = next(iter(chosen.values())) if len(chosen) == 1 else chosen[DEFAULT_ENGINES[domain]]
    return Selection(adapter, ())
