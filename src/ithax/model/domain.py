"""``Domain``: everything Ithax needs to know of one kind of model, in one object (#604).

A domain is a Python entry point in group ``ithax.domains`` that names a ``Domain``, found as
engines are (``ithax.model.extensions``; spec 1 "Domains"). The product's own are in
``ithax.model.domains``, one module each; another package adds one the same way, beside the
engine that runs it. The loader, the checks, the edits, the run summary and the service ask
the object, and none compares a model's ``domain`` with a name.

``domains`` gives the installed ones. What a model file of a domain may hold is derived from
the object too (``schema_branch``), so its JSON Schema is never written twice.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from importlib import resources
from importlib.metadata import entry_points
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from ithax import strict_json
from ithax.model.catalogue import (
    AGENT_TYPES,
    PROCESS_TYPES,
    ROUTING_TYPES,
    SYSTEM_DYNAMICS_TYPES,
    BlockType,
    SettingKind,
    SettingSpec,
)
from ithax.model.extensions import Found, Refused, find
from ithax.model.issues import Issue
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model import Model
from ithax.model.shapes import misshapen

__all__ = [
    "ENTRY_POINT_GROUP",
    "PRODUCT_DOMAINS",
    "TOP_LEVEL_KEYS",
    "Check",
    "Domain",
    "Experiments",
    "component_types",
    "discover",
    "domains",
    "installed",
    "schema_branch",
    "schema_with",
    "solved_once",
]

ENTRY_POINT_GROUP = "ithax.domains"
#: The product's own domains, in the order the interface and the messages list them. An
#: extension takes none of these names, nor ``chain``, a file of several models.
PRODUCT_DOMAINS: tuple[str, ...] = (
    "process",
    "optimization",
    "system_dynamics",
    "agent",
    "routing",
)
_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")

#: The keys of a model file beside the ones every domain has, each allowed in some domains.
TOP_LEVEL_KEYS: tuple[str, ...] = (
    "parameters",
    "components",
    "connections",
    "experiments",
    "objectives",
    "constraints",
    "variables",
    "objective",
    "sets",
    "tables",
    "trade_off",
    "solver",
    "scenarios",
    "time_unit",
    "models",
    "links",
)

#: The keys that only a product's domain may have: how they load and what checks them is
#: written for blocks with ports and for programs.
PRODUCT_KEYS = frozenset(TOP_LEVEL_KEYS) - {
    "parameters",
    "components",
    "experiments",
    "objectives",
    "constraints",
    "time_unit",
}
_MINOR = re.compile(r"[0-9]+")
_LATEST = int(FORMAT_VERSION.partition(".")[2])
#: The kinds of setting whose values have a dimension.
_MEASURED = (SettingKind.QUANTITY, SettingKind.DISTRIBUTION)

#: One group of checks of the meaning pass (``ithax.model.validation.passes``).
Check = Callable[[Model], list[Issue]]


def _frozen(value: Mapping[str, Any]) -> Mapping[str, Any]:
    return MappingProxyType(dict(value))


@dataclass(frozen=True)
class Experiments:
    """How a domain's experiments run."""

    #: What a new experiment starts with, beside its ``id`` (spec 3 `set_experiment`).
    new: Mapping[str, Any]
    #: Whether it advances in fixed steps of ``time_step`` (spec 5 "Experiments").
    stepped: bool = False
    #: Whether every run gives the same numbers: one replication, numbered 0, no warm-up.
    deterministic: bool = False
    #: Whether an experiment may hold a ``search`` (spec 2 "Search").
    search: bool = False
    #: Whether a measure still drifting after the warm-up is a warning in the summary.
    settles: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "new", _frozen(self.new))


@dataclass(frozen=True)
class Domain:
    """One kind of model."""

    #: The model file's ``domain``.
    name: str
    #: The domain in words, as in "a system dynamics model".
    words: str
    #: The engine that runs it when a model names none (spec 1 "Top-level keys").
    default_engine: str
    #: Its component types, by name; empty for a domain without components. What a setting
    #: may refer to is its ``refers_to``.
    component_types: Mapping[str, BlockType]
    #: The keys of ``TOP_LEVEL_KEYS`` its model file must have, and those it may have too.
    required: tuple[str, ...]
    allowed: tuple[str, ...]
    #: How its experiments run; ``None`` when a model is solved once, without any.
    experiments: Experiments | None
    #: The top-level keys a new model starts with, beside those every model has.
    new_model: Mapping[str, Any]
    #: Whether it is written as a program of variables and limits (spec 2 "Optimization").
    program: bool = False
    #: Whether every group of checks runs, those for process blocks and programs too; a
    #: domain without it runs the groups marked ``APPLIED`` and its own.
    every_check: bool = False
    #: Its own checks: errors, and warnings after every error of the model.
    checks: tuple[Check, ...] = ()
    warnings: tuple[Check, ...] = ()
    #: Ids no component may have, each with the reason in words.
    reserved: Mapping[str, str] = field(default_factory=dict)
    #: The measures of the whole model, named ``model.<measure>``.
    model_measures: tuple[str, ...] = ()
    #: The top-level keys that ``set_path`` and ``remove_path`` reach in it (spec 3).
    editable: tuple[str, ...] = ()
    #: The format minor that added it, as a setting's ``since``.
    since: str | None = None

    def __post_init__(self) -> None:
        for name in ("component_types", "new_model", "reserved"):
            object.__setattr__(self, name, _frozen(getattr(self, name)))

    @property
    def stepped(self) -> bool:
        """Whether its experiments advance in fixed steps of ``time_step``."""
        return self.experiments is not None and self.experiments.stepped

    @property
    def deterministic(self) -> bool:
        """Whether every run of an experiment gives the same numbers."""
        return self.experiments is not None and self.experiments.deterministic

    @property
    def takes_distributions(self) -> bool:
        """Whether a setting of a component type is a distribution (spec 1)."""
        return any(
            spec.kind is SettingKind.DISTRIBUTION
            for block in self.component_types.values()
            for spec in _specs(block.settings)
        )


def _specs(settings: Iterable[SettingSpec]) -> Iterator[SettingSpec]:
    """Each of ``settings``, and those inside it."""
    for spec in settings:
        yield spec
        yield from _specs(spec.fields if spec.values is None else (*spec.fields, spec.values))


def solved_once(model: Model) -> bool:
    """Whether ``model`` is of a domain without experiments, so that a run of it names none and
    gives one answer (``Results.solution``). A chain names its members' experiments."""
    domain = domains().get(model.domain)
    return domain is not None and domain.experiments is None


def schema_branch(domain: Domain) -> dict[str, Any]:
    """What the model file's JSON Schema asks of a file of ``domain``: the keys it must have
    and those of another domain, which it may not (``{"not": {}}``)."""
    keys = (*domain.required, *domain.allowed)
    properties: dict[str, Any] = {key: {"not": {}} for key in TOP_LEVEL_KEYS if key not in keys}
    if "constraints" in keys:
        limit = "linear_constraint" if domain.program else "metric_constraint"
        properties["constraints"] = {"items": {"$ref": f"#/$defs/{limit}"}}
    if domain.experiments is not None:
        properties["experiments"] = {"items": _experiment_branch(domain.experiments)}
    return {
        "if": {"required": ["domain"], "properties": {"domain": {"const": domain.name}}},
        "then": {"required": list(domain.required), "properties": properties},
    }


def schema_with(given: Iterable[Domain]) -> dict[str, Any]:
    """The model file's JSON Schema: ``schema.json``, and what it asks of each of ``given``."""
    raw = resources.files("ithax.model").joinpath("schema.json").read_bytes()
    loaded = strict_json.read_json(raw)
    assert isinstance(loaded, dict), "schema.json holds a JSON object"
    return {**loaded, "allOf": [*(schema_branch(domain) for domain in given), *loaded["allOf"]]}


def _experiment_branch(kind: Experiments) -> dict[str, Any]:
    forbidden = {
        "time_step": not kind.stepped,
        "replications": kind.deterministic,
        "warmup": kind.deterministic,
        "search": not kind.search,
    }
    rules: dict[str, Any] = {key: {"not": {}} for key, out in forbidden.items() if out}
    required = {"required": ["time_step"]} if kind.stepped else {}
    return {**required, "properties": rules}


def _domain(taken: dict[str, str], name: str, given: object) -> Domain:
    """The ``Domain`` that the entry point ``name`` names, or ``Refused``. ``taken`` holds the
    domain of each component type so far: a type's name alone finds its description."""
    if not isinstance(given, Domain):
        raise Refused("it does not name a Domain")
    if name not in PRODUCT_DOMAINS:
        wrong = misshapen(given)
        if wrong is not None:
            raise Refused(f"its {wrong!r} is not of the type that Domain gives it")
    if given.name != name:
        raise Refused(f"its domain is named {given.name!r}")
    if _NAME.fullmatch(name) is None or name == "chain":
        raise Refused(f"a domain cannot be named {name!r}")
    keys = [*given.required, *given.allowed]
    unknown = [key for key in keys if key not in TOP_LEVEL_KEYS]
    if unknown:
        raise Refused(f"a model file has no key {unknown[0]!r}")
    if ("experiments" in given.required) != (given.experiments is not None):
        raise Refused("it requires 'experiments' and says how they run, or neither")
    for type_name, block in given.component_types.items():
        if not isinstance(block, BlockType) or block.name != type_name:
            raise Refused(f"its component type {type_name!r} is not described as one")
        if taken.get(type_name, name) != name:
            raise Refused(f"the domain {taken[type_name]!r} has a component type {type_name!r}")
    if name not in PRODUCT_DOMAINS:
        _check_extension(given)
    taken.update(dict.fromkeys(given.component_types, name))
    return given


def _check_extension(given: Domain) -> None:
    """Raises ``Refused`` for what would fail, of a domain from another package, only where a
    model of it is made, checked or described."""
    if not given.words.strip():
        raise Refused("it has no words for its models")
    keys = {*given.required, *given.allowed}
    if given.program or given.every_check or keys & PRODUCT_KEYS:
        named = "".join(f" {key!r}" for key in sorted(keys & PRODUCT_KEYS)[:1])
        raise Refused(f"only a domain of Ithax's own can be a program or have{named or ' ports'}")
    for block in given.component_types.values():
        for spec in _specs(block.settings):
            if spec.dimension is None and spec.kind in _MEASURED:
                raise Refused(f"its setting {spec.name!r} of {block.name!r} has no 'dimension'")
        minors = (given.since, block.since, *(spec.since for spec in _specs(block.settings)))
        if any(minor is not None and not _is_minor(minor) for minor in minors):
            raise Refused(f"a 'since' is not a minor of the format up to '{_LATEST}'")
    _check_starts(given)


def _is_minor(minor: str) -> bool:
    return _MINOR.fullmatch(minor) is not None and int(minor) <= _LATEST


def _check_starts(given: Domain) -> None:
    """Raises ``Refused`` for a new model, or a new experiment, that the schema refuses: it could
    not be edited."""
    common = {"format_version": FORMAT_VERSION, "meta": {"name": "New"}, "domain": given.name}
    own = sorted(common.keys() & given.new_model.keys())
    if own:
        raise Refused(f"what a new model starts with sets {own[0]!r}, which is not its to set")
    made = {"a new model": {**common, **given.new_model}}
    if given.experiments is not None:
        added = {"id": "added", **given.experiments.new}
        made["a new experiment"] = {**made["a new model"], "experiments": [added]}
    try:
        strict_json.encode_json(made)
    except (TypeError, ValueError, RecursionError) as error:
        raise Refused(f"what a new model starts with is not JSON ({error})") from None
    validator = Draft202012Validator(schema_with([given]))
    for what, document in made.items():
        wrong = best_match(validator.iter_errors(document))
        if wrong is not None:
            place = "/".join(str(step) for step in wrong.absolute_path) or "its keys"
            raise Refused(f"{what} does not fit the model file at {place!r}: {wrong.message[:200]}")


def discover() -> Found[Domain]:
    """Every installed domain that can be used, and why each other one is left out. Reads the
    entry points afresh on each call."""
    points = entry_points(group=ENTRY_POINT_GROUP)
    own = {
        "process": PROCESS_TYPES,
        "system_dynamics": SYSTEM_DYNAMICS_TYPES,
        "agent": AGENT_TYPES,
        "routing": ROUTING_TYPES,
    }
    taken = {name: domain for domain, types in own.items() for name in types}
    found = find(points, "domain", PRODUCT_DOMAINS, functools.partial(_domain, taken))
    order = {name: place for place, name in enumerate(PRODUCT_DOMAINS)}
    names = sorted(found.items, key=lambda name: (order.get(name, len(order)), name))
    return Found(MappingProxyType({name: found.items[name] for name in names}), found.issues)


@functools.cache
def installed() -> Found[Domain]:
    """What discovery found on the first call, kept for the process."""
    return discover()


def domains() -> Mapping[str, Domain]:
    """The installed domains by name: the product's own in their order, then the others."""
    return installed().items


@functools.cache
def component_types() -> Mapping[str, tuple[str, BlockType]]:
    """Every component type by name, with its domain."""
    return MappingProxyType(
        {
            name: (domain.name, block)
            for domain in domains().values()
            for name, block in domain.component_types.items()
        }
    )
