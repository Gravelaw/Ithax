"""The model file's JSON Schema and the schema pass (spec 1 "Validation", pass 1).

The schema (``schema.json`` beside this module, JSON Schema draft 2020-12, no ``format``
keyword) checks only structure: the top-level keys and the JSON type of each top-level
value, and that every component, connection, parameter and experiment entry is an object
with its required keys of the right JSON type. Unknown keys are an error everywhere except
inside a component's ``ui`` object. Which keys are required, and the shape of
``constraints``, depend on ``domain``; a key of the other domain is an error. Everything
about values (identifier patterns, quantities, numbers, settings, enumerated words) is left
to the meaning pass, so that it reports its specific codes.

``schema_pass`` reports:

- E101 when ``format_version`` is not a version this reader opens as it is (spec 1
  "Versioning"; the version rules and migrations are ``ithax.model.migration``). A file of
  another version may follow another schema, so nothing else is reported for it.
- E100 for each schema problem: a wrong JSON type, a missing required key, an unknown key,
  or a key that belongs to the other domain. Two rules sit beside the schema (AKS-123): an
  ``optimization`` constraint or objective needs ``linear`` or ``terms``, and a key that
  format 0.2 added (the indexed optimization keys) is an error in a file of an older minor.
  So is a rate unit in a ``process`` constraint's ``value``, which format 0.3 added (#77).

Messages are written here, in plain language, and name the key and the component; the
validator's own messages are never shown (research note ``spec-1-schema-and-units.md``).
``model_schema`` returns the schema, for ``GET /v1/schema`` (spec 3 "Endpoints").
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator, ValidationError

from ithax.model.domain import domains, schema_with
from ithax.model.issues import Issue, issue_limit, pointer, quoted
from ithax.model.migration import FORMAT_VERSION, minor_below, version_issue
from ithax.model.units import Dimension, QuantityError, parse_quantity, quantity_dimension
from ithax.strict_json import is_whole

__all__ = ["FORMAT_VERSION", "model_schema", "schema_pass"]

Segment = str | int

_INDEX = re.compile(r"[0-9]+")


@cache
def _schema() -> Mapping[str, Any]:
    return schema_with(domains().values())


@cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(_schema())


def model_schema() -> dict[str, Any]:
    """The model file's JSON Schema (draft 2020-12), as a fresh copy the caller may change."""
    return copy.deepcopy(dict(_schema()))


#: The words of spec 1 that the meaning pass checks (``ithax.model.loading``), here so that
#: the published schema names the same ones (#98).
PARAMETER_TYPES = ("integer", "number", "quantity")
SENSES = ("minimize", "maximize")
METRIC_OPS = ("<=", ">=")
LINEAR_OPS = ("<=", ">=", "==")
VARIABLE_TYPES = ("continuous", "integer", "binary")

# Per definition and property: what the meaning pass accepts there, for the published
# schema. The schema pass leaves these ``{}`` so the meaning pass reports its own codes.
_PUBLISHED: Mapping[tuple[str, str], Mapping[str, Any]] = {
    ("parameter", "type"): {"enum": list(PARAMETER_TYPES)},
    ("experiment", "replications"): {"type": "integer", "minimum": 2},
    ("search", "budget"): {"type": "integer", "minimum": 1},
    ("search", "replications"): {"type": "integer", "minimum": 2},
    ("metric_objective", "sense"): {"enum": list(SENSES)},
    ("metric_constraint", "op"): {"enum": list(METRIC_OPS)},
    ("variable", "type"): {"enum": list(VARIABLE_TYPES)},
    ("linear_objective", "sense"): {"enum": list(SENSES)},
    ("linear_constraint", "op"): {"enum": list(LINEAR_OPS)},
}


def published_schema() -> dict[str, Any]:
    """The schema ``GET /v1/schema`` serves: the model schema with the allowed words and
    bounds the meaning pass checks (Reviewer B finding 8, #98). It refuses nothing the
    product accepts; the schema pass keeps using ``model_schema``."""
    schema = model_schema()
    for (definition, key), rule in _PUBLISHED.items():
        properties = schema["$defs"][definition]["properties"]
        assert properties[key] == {}, (definition, key)
        properties[key] = dict(rule)
    return schema


@cache
def _domain_keys() -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    """From the schema: which domain owns each domain-only key, and each domain's keys.

    A domain branch of the schema forbids, with ``{"not": {}}``, the keys that belong to
    another domain; those keys are owned by the domains that do not forbid them.
    """
    schema = _schema()
    forbidden: dict[str, set[str]] = {}
    for branch in schema["allOf"]:
        domain = branch["if"]["properties"]["domain"]["const"]
        forbidden[domain] = {
            key for key, rule in branch["then"]["properties"].items() if rule == {"not": {}}
        }
    owner = {
        key: next(domain for domain in forbidden if key not in forbidden[domain])
        for keys in forbidden.values()
        for key in keys
    }
    allowed = {
        domain: tuple(key for key in schema["properties"] if key not in keys)
        for domain, keys in forbidden.items()
    }
    return owner, allowed


def schema_pass(document: object) -> list[Issue]:
    """Check a parsed model file against the schema; return its E100 and E101 issues.

    ``document`` is the file as parsed from JSON. An empty list means the file passed.
    Issues are sorted by ``path``, with array indexes in numeric order.
    """
    if isinstance(document, dict):
        version_issue = _version_issue(document)
        if version_issue is not None:
            return [version_issue]
    errors = list(_validator().iter_errors(_without_huge_integers(document)))
    found = _found(errors, document)
    # A dict keeps one of each: in linear time, and the first (a problem is hashable).
    places = _Places()
    in_order = sorted(dict.fromkeys(found), key=lambda problem: places.key(problem.at))
    with issue_limit() as listed:
        return list(listed(problem.issue() for problem in in_order))


def problem_count(document: Mapping[str, Any]) -> int:
    """How many problems ``document`` has, counted so that the count of a model is the sum
    over its places (``ithax.model.edit_parts``); 0 exactly when ``schema_pass`` finds none."""
    if _version_issue(document) is not None:
        return 1
    errors = _validator().iter_errors(_without_huge_integers(document))
    return sum(map(_weight, errors)) + len(_beside_the_schema(document))


def _weight(error: ValidationError) -> int:
    """The problems ``error`` stands for: of an ``anyOf`` (a set, a list or an object), those of
    the form that takes a value of its JSON type; 1 when none does."""
    if error.validator != "anyOf":
        return 1
    forms: dict[object, list[ValidationError]] = {}
    for inner in error.context or ():
        forms.setdefault(inner.schema_path[0], []).append(inner)
    fitting = [
        form
        for form in forms.values()
        if not any(inner.validator == "type" and not inner.path for inner in form)
    ]
    return sum(map(len, fitting)) or 1


@cache
def known_keys() -> frozenset[str]:
    """Every key the schema names, at any depth."""
    found: set[str] = set()
    stack: list[object] = [_schema()]
    while stack:  # bound: the values of the schema
        value = stack.pop()
        if isinstance(value, Mapping):
            found.update(value.get("properties", ()))
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return frozenset(found)


@dataclass(frozen=True)
class _Problem:
    """One E100 before it is an issue. A path can be as long as the file, so the problems are put
    in order first and made into issues after, up to ``issue_limit`` (#702)."""

    at: tuple[Segment, ...]
    message: str
    hint: str
    component: str | None

    def issue(self) -> Issue:
        return Issue.at("E100", self.at, self.message, self.hint, self.component)


def _found(errors: Sequence[ValidationError], document: object) -> Iterator[_Problem]:
    """The problems of the schema's ``errors``, then those of the rules beside the schema."""
    # A key of the other domain is reported once: no other error at that key (its type,
    # its missing keys) or inside it is reported, since the key is to be removed.
    misplaced = [list(error.absolute_path) for error in errors if error.validator == "not"]
    taken: set[tuple[str, ...]] = set()
    for error in errors:
        at = list(error.absolute_path)
        if error.validator != "not" and any(at[: len(key)] == key for key in misplaced):
            continue
        # jsonschema reports a `required` failure once per missing key, each naming all of them.
        for problem in _problems_from_error(error, document):
            taken.add(tuple(map(str, problem.at)))
            yield problem
    if isinstance(document, dict):
        for problem in _beside_the_schema(document):
            place = tuple(map(str, problem.at))
            if place not in taken and not any(
                place[: len(key)] == tuple(map(str, key)) for key in misplaced
            ):
                yield problem


# --- rules beside the schema (AKS-123) --------------------------------------------------------


def _beside_the_schema(document: Mapping[str, Any]) -> list[_Problem]:
    """What these rules find: each reads one entry of a list, or one object's keys, alone."""
    return [
        *_linear_or_terms(document),
        *_version_gates(document),
        *_search_objective(document),
    ]


# The minor version that added the indexed optimization keys (spec 1 "Versioning").
_INDEXED_MINOR = "2"
# The minor version that added rate units in a constraint's value (#77).
_RATE_MINOR = "3"
# The minor version that added set aliases, a term's index and bounds per member (#258).
_PER_MEMBER_MINOR = "4"
# The minor version that added nonlinear expressions (#348).
_EXPRESSION_MINOR = "5"
# The minor version that added a search's ``indifference_zone`` (#108).
_ZONE_MINOR = "6"
# The minor version that added the solver settings (#347).
_SOLVER_MINOR = "7"
# The minor version that added several objectives, ``trade_off`` (#349; the merge queue's
# number, 0.6 to 0.8 being other milestones').
_TRADE_OFF_MINOR = "9"
# The minor version that added a search's ``objectives`` (#350).
_OBJECTIVES_MINOR = "10"
# The minor version that added the ``system_dynamics`` and ``agent`` domains, with their
# ``time_unit`` and an experiment's ``time_step`` (spec 5; #437).
_SPEC_5_MINOR = "17"
#: A plan's parameters, products and scenarios (#835).
_VARIED_MINOR = "23"
#: Chain files (spec 5 "Combining engines"; #443).
_CHAIN_MINOR = "18"


def _newer_parameter_units(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for a parameter's ``unit`` in a file whose minor is older than 0.17 (#437)."""
    parameters = document.get("parameters")
    if not isinstance(parameters, dict) or not _older_than(document, _SPEC_5_MINOR):
        return []
    return [
        _issue(
            ["parameters", name, "unit"],
            document,
            f"The key 'unit' arrived in format version 0.{_SPEC_5_MINOR}, but this file is "
            f"format version {document['format_version']}, which has no parameter 'unit'.",
            f"Set 'format_version' to \"0.{_SPEC_5_MINOR}\", or remove 'unit'.",
        )
        for name, raw in parameters.items()
        if isinstance(raw, dict) and "unit" in raw
    ]


def _newer_domains(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 at ``domain`` for a domain, or a chain, in a file whose minor is older than the one
    that added it: a reader of that minor would not know the domain or its
    keys."""
    domain = document.get("domain")
    known = domains().get(domain) if isinstance(domain, str) else None
    minor = known.since if known is not None else _CHAIN_MINOR if domain == "chain" else None
    if minor is None or not _older_than(document, minor):
        return []
    return [
        _issue(
            ["domain"],
            document,
            f"The 'domain' '{domain}' arrived in format version 0.{minor}, but this file is "
            f"format version {document['format_version']}, which has no '{domain}' domain.",
            f"Set 'format_version' to \"0.{minor}\".",
        )
    ]


def _holders(document: Mapping[str, Any]) -> list[tuple[list[Segment], Mapping[str, Any]]]:
    """The objective and each constraint of an ``optimization`` model that are objects."""
    if document.get("domain") != "optimization":
        return []
    found: list[tuple[list[Segment], Mapping[str, Any]]] = []
    objective = document.get("objective")
    if isinstance(objective, dict):
        found.append((["objective"], objective))
    constraints = document.get("constraints")
    if isinstance(constraints, list):
        found += [
            (["constraints", index], item)
            for index, item in enumerate(constraints)
            if isinstance(item, dict)
        ]
    return found


def _goal_holders(document: Mapping[str, Any]) -> list[tuple[list[Segment], Mapping[str, Any]]]:
    """Each goal of an ``optimization`` model's ``trade_off`` that is an object."""
    trade_off = document.get("trade_off")
    goals = trade_off.get("objectives") if isinstance(trade_off, dict) else None
    if document.get("domain") != "optimization" or not isinstance(goals, list):
        return []
    return [
        (["trade_off", "objectives", index], item)
        for index, item in enumerate(goals)
        if isinstance(item, dict)
    ]


def _linear_or_terms(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for an ``optimization`` constraint or objective with neither ``linear`` nor
    ``terms`` (spec 1 "Top-level keys"): ``linear`` is reported missing, as before 0.2."""
    issues: list[_Problem] = []
    for at, holder in [*_holders(document), *_goal_holders(document)]:
        if "linear" in holder or "terms" in holder or "expression" in holder:
            continue
        where = _describe(at, document, capital=True)
        place = _describe(at, document, capital=False)
        issues.append(
            _issue(
                [*at, "linear"],
                document,
                f"{where} is missing the required key 'linear'.",
                f"Add 'linear' (or, in format 0.2, 'terms') to {place}.",
            )
        )
    return issues


def _older_than(document: Mapping[str, Any], minor: str) -> bool:
    """Whether the file's ``format_version`` is of major 0 with a minor below ``minor``."""
    return minor_below(document.get("format_version"), "0", minor)


def _version_gates(document: Mapping[str, Any]) -> list[_Problem]:
    """Every E100 for something a later minor added that the file's minor does not have:
    the one list of what each minor added (spec 1 "Versioning")."""
    return [
        *_newer_domains(document),
        *_newer_parameter_units(document),
        *_newer_keys(document),
        *_per_member_keys(document),
        *_newer_rates(document),
        *_newer_search_keys(document),
        *_newer_settings(document),
    ]


def newer_minor(document: Mapping[str, Any]) -> str | None:
    """The lowest minor, up to the reader's, whose additions cover everything ``document``
    uses, when its own minor does not; ``None`` when it does (or when no minor up to the
    reader's would). The version an edit raises a file to when it brings in a key of a
    later minor (spec 1 "Versioning"; review of PR #387): found from the version gates
    themselves, so every key they know is covered."""
    if not _version_gates(document):
        return None
    reader = int(FORMAT_VERSION.split(".")[1])
    for minor in range(1, reader + 1):
        if not minor_below(document.get("format_version"), "0", str(minor)):
            continue
        if not _version_gates({**document, "format_version": f"0.{minor}"}):
            return str(minor)
    return None


def _newer_settings(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for each component type and each component setting in a file whose minor is
    older than its ``since`` in the catalogue: a reader of that minor would not know it."""
    components, domain = document.get("components"), document.get("domain")
    if not isinstance(domain, str) or not isinstance(components, list):
        return []
    known = domains().get(domain)
    types = {} if known is None else known.component_types
    issues: list[_Problem] = []
    for index, component in enumerate(components):
        given = component.get("params") if isinstance(component, dict) else None
        kind = component.get("type") if isinstance(component, dict) else None
        if not isinstance(given, dict) or not isinstance(kind, str):
            continue
        block = types.get(kind)
        if block is None:
            continue
        added = block.since
        if added is not None and _older_than(document, added):
            issues.append(
                _issue(
                    ["components", index, "type"],
                    document,
                    f"The component type '{kind}' of {quoted(str(component.get('id')))} arrived in "
                    f"format version 0.{added}, but this file is format version "
                    f"{document['format_version']}, which has no '{kind}'.",
                    f"Set 'format_version' to \"0.{added}\", or use another type.",
                )
            )
            continue
        for key in given:
            setting = block.setting(key)
            minor = None if setting is None else setting.since
            if minor is None or not _older_than(document, minor):
                continue
            issues.append(
                _issue(
                    ["components", index, "params", key],
                    document,
                    f"The setting '{key}' of {quoted(str(component.get('id')))} arrived in format "
                    f"version 0.{minor}, but this file is format version "
                    f"{document['format_version']}, which has no '{key}'.",
                    f"Set 'format_version' to \"0.{minor}\", or remove '{key}'.",
                )
            )
    return issues


def _newer_rates(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for each ``process`` constraint ``value`` written with a rate unit in a file
    whose minor is below 0.3 (#77): a reader of that minor would not read it."""
    constraints = document.get("constraints")
    if (
        document.get("domain") == "optimization"
        or not isinstance(constraints, list)
        or not _older_than(document, _RATE_MINOR)
    ):
        return []
    issues: list[_Problem] = []
    for index, item in enumerate(constraints):
        value = item.get("value") if isinstance(item, dict) else None
        if not isinstance(value, str) or quantity_dimension(value) is not Dimension.RATE:
            continue
        try:
            per_second = parse_quantity(value, Dimension.RATE).magnitude
        except QuantityError:  # "1e400 1/s": E141 from the meaning pass, at any version
            continue
        issues.append(
            _issue(
                ["constraints", index, "value"],
                document,
                f"The rate '{value}' has a rate unit, which arrived in format version "
                f"0.{_RATE_MINOR}, but this file is format version "
                f"{document['format_version']}, which has none.",
                f"Set 'format_version' to \"0.{_RATE_MINOR}\", or write the rate as a plain "
                f"number of items per second: '{value}' is {per_second:.4g}.",
            )
        )
    return issues


def _newer_search_keys(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for a search's ``indifference_zone`` in a file whose minor is below 0.6 (#108):
    a reader of that minor would not know it."""
    experiments = document.get("experiments")
    if not isinstance(experiments, list) or not _older_than(document, _ZONE_MINOR):
        return []
    issues: list[_Problem] = []
    for index, item in enumerate(experiments):
        search = item.get("search") if isinstance(item, dict) else None
        if isinstance(search, dict) and "indifference_zone" in search:
            issues.append(
                _issue(
                    ["experiments", index, "search", "indifference_zone"],
                    document,
                    "The key 'indifference_zone' arrived in format version "
                    f"0.{_ZONE_MINOR}, but this file is format version "
                    f"{document['format_version']}, which has no 'indifference_zone'.",
                    f"Set 'format_version' to \"0.{_ZONE_MINOR}\", or remove 'indifference_zone'.",
                )
            )
    return issues


def _newer_keys(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for each key of format 0.2 in a file whose minor is older (spec 1
    "Versioning"): a reader of that minor would not know it."""
    version = document.get("format_version")
    if not _older_than(document, _INDEXED_MINOR):
        return []
    places: list[list[Segment]] = [[key] for key in ("sets", "tables") if key in document]
    for at, holder in _holders(document):
        places += [[*at, key] for key in ("for", "terms") if key in holder]
    variables = document.get("variables")
    if document.get("domain") == "optimization" and isinstance(variables, list):
        places += [
            ["variables", index, "over"]
            for index, item in enumerate(variables)
            if isinstance(item, dict) and "over" in item
        ]
    issues: list[_Problem] = []
    for at in places:
        key = str(at[-1])
        issues.append(
            _issue(
                at,
                document,
                f"The key '{key}' arrived in format version 0.{_INDEXED_MINOR}, but this file is "
                f"format version {version}, which has no '{key}'.",
                f"Set 'format_version' to \"0.{_INDEXED_MINOR}\", or remove '{key}'.",
            )
        )
    return issues


def _per_member_places(document: Mapping[str, Any]) -> list[tuple[list[Segment], str]]:
    """Where a file uses what format 0.4 added (#258, #347), each with what it is: the
    ``solver`` settings, an alias set, a term's ``index``, a table as a variable's bound."""
    places: list[tuple[list[Segment], str]] = []
    sets = document.get("sets")
    if isinstance(sets, dict):
        places += [
            (["sets", name], "An alias set")
            for name, v in sets.items()
            if isinstance(v, dict) and "members" not in v
        ]
    for at, holder in _holders(document):
        terms = holder.get("terms")
        if isinstance(terms, list):
            places += [
                ([*at, "terms", position, "index"], "A term's 'index'")
                for position, term in enumerate(terms)
                if isinstance(term, dict) and "index" in term
            ]
    variables = document.get("variables")
    if document.get("domain") == "optimization" and isinstance(variables, list):
        places += [
            (["variables", index, key], "A table as a bound")
            for index, item in enumerate(variables)
            if isinstance(item, dict)
            for key in ("lower", "upper")
            if isinstance(item.get(key), dict)
        ]
    return places


def _expression_places(document: Mapping[str, Any]) -> list[tuple[list[Segment], str]]:
    """Where a file uses a nonlinear ``expression``, which format 0.5 added (#348)."""
    return [
        ([*at, "expression"], "A nonlinear 'expression'")
        for at, holder in _holders(document)
        if "expression" in holder
    ]


def _searches(document: Mapping[str, Any]) -> list[tuple[list[Segment], Mapping[str, Any]]]:
    """Each experiment's ``search`` that is an object, with its path."""
    experiments = document.get("experiments")
    return [
        (["experiments", index, "search"], item["search"])
        for index, item in enumerate(experiments if isinstance(experiments, list) else [])
        if isinstance(item, dict) and isinstance(item.get("search"), dict)
    ]


def _objectives_places(document: Mapping[str, Any]) -> list[tuple[list[Segment], str]]:
    """Where a file uses a search's ``objectives``, which format 0.10 added (#350)."""
    return [
        ([*at, "objectives"], "A search's 'objectives'")
        for at, search in _searches(document)
        if "objectives" in search
    ]


def _search_objective(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for a search with neither ``objective`` nor ``objectives`` (#350): ``objective``
    is reported missing, as before 0.10."""
    return [
        _issue(
            [*at, "objective"],
            document,
            f"{_describe(at, document, capital=True)} is missing the required key 'objective'.",
            "Name the objective the search optimizes, or, in format 0.10, list two or more in "
            "'objectives'.",
        )
        for at, search in _searches(document)
        if "objective" not in search and "objectives" not in search
    ]


def _formula_places(document: Mapping[str, Any]) -> list[list[Segment]]:
    """Where an expression reads a parameter, a table or an ``index``, or sums over sets, or names
    a variable over sets for the members fixed there (#853)."""
    added = ({"$param"}, {"$table"}, {"sum_over"}, {"variable", "index"})
    variables = document.get("variables")
    indexed = [
        item.get("id")
        for item in (variables if isinstance(variables, list) else ())
        if isinstance(item, dict) and item.get("over")
    ]
    stack: list[tuple[list[Segment], object]] = [
        ([*at, "expression"], holder["expression"])
        for at, holder in [*_holders(document), *_goal_holders(document)]
        if "expression" in holder
    ]
    places: list[list[Segment]] = []
    while stack:  # bound: the values of a finite JSON document
        at, value = stack.pop()
        if isinstance(value, dict):
            if (
                set(value) in added
                or set(value) == {"variable", "index", "outside"}
                or (set(value) == {"variable"} and value["variable"] in indexed)
            ):
                places.append(at)
            else:
                stack += [([*at, key], item) for key, item in value.items()]
        elif isinstance(value, list):
            stack += [([*at, index], item) for index, item in enumerate(value)]
    return places


def _planning_places(document: Mapping[str, Any]) -> list[tuple[list[Segment], str]]:
    """Where a plan uses a planning word (#1158)."""
    sets, variables = document.get("sets"), document.get("variables")
    places: list[tuple[list[Segment], str]] = [
        (["sets", name], "A filter, a set of pairs,")
        for name, value in (sets.items() if isinstance(sets, dict) else ())
        if isinstance(value, dict) and "members" in value
    ]
    places += [
        (["variables", index, "or_zero"], "A variable's 'or_zero'")
        for index, item in enumerate(variables if isinstance(variables, list) else ())
        if isinstance(item, dict) and "or_zero" in item
    ]
    for at, holder in _holders(document):
        places += [
            ([*at, key], f"A constraint's '{key}'")
            for key in ("where", "soft", "when")
            if key in holder and at[0] == "constraints"
        ]
        terms = holder.get("terms")
        for position, term in enumerate(terms if isinstance(terms, list) else ()):
            if not isinstance(term, dict):
                continue
            places += [
                ([*at, "terms", position, key], f"A term's '{key}'")
                for key in ("where", "outside")
                if key in term
            ]
            index = term.get("index")
            places += [
                ([*at, "terms", position, "index", place], "A lag in an 'index'")
                for place, item in enumerate(index if isinstance(index, list) else ())
                if isinstance(item, dict)
            ]
    return places


def _varied_places(document: Mapping[str, Any]) -> list[tuple[list[Segment], str]]:
    """Where a plan uses what #835 added: scenarios, and a parameter or a product as a number;
    and where a chain uses what #1159 did."""
    if document.get("domain") != "optimization":
        return _once_places(document)
    places: list[tuple[list[Segment], str]] = (
        [(["scenarios"], "A plan's 'scenarios'")] if "scenarios" in document else []
    )
    places += [
        (at, "A parameter, a table or a sum over sets in an 'expression'")
        for at in _formula_places(document)
    ]
    places += [
        ([*at, "expression"], "The 'expression' of a goal of a 'trade_off'")
        for at, goal in _goal_holders(document)
        if "expression" in goal
    ]
    places += _planning_places(document)
    held = ("variables", "constraints", "objective", "tables", "trade_off")
    stack: list[tuple[list[Segment], object]] = [([key], document.get(key)) for key in held]
    while stack:  # bound: the values of a finite JSON document
        at, value = stack.pop()
        if isinstance(value, dict):
            # A decision or a member may be called "product", with a number or an object as its
            # value: only a list is the factors of a product.
            if len(value) == 1 and (
                isinstance(value.get("$param"), str) or isinstance(value.get("product"), list)
            ):
                places.append((at, "A parameter or a product as a plan's number"))
                continue
            stack += [([*at, key], item) for key, item in value.items() if key != "expression"]
        elif isinstance(value, list):
            stack += [([*at, index], item) for index, item in enumerate(value)]
    return places


def _once_places(document: Mapping[str, Any]) -> list[tuple[list[Segment], str]]:
    """Where a chain uses what #1159 added: a model without an ``experiment``, and a decision
    passed on by a link."""
    if document.get("domain") != "chain":
        return []
    places: list[tuple[list[Segment], str]] = []
    for key, what in (
        ("models", "A chain's model without an 'experiment'"),
        ("links", "A link's 'variable'"),
    ):
        items = document.get(key)
        for index, item in enumerate(items if isinstance(items, list) else ()):
            if not isinstance(item, dict):
                continue
            if key == "models" and "experiment" not in item:
                places.append(([key, index], what))
            start = item.get("from")
            if key == "links" and isinstance(start, dict) and "variable" in start:
                places.append(([key, index, "from", "variable"], what))
    return places


#: Each later minor and where a file uses what it added (spec 1 "Versioning").
_LATER_MINORS = (
    (_PER_MEMBER_MINOR, _per_member_places),
    (_EXPRESSION_MINOR, _expression_places),
    (
        _SOLVER_MINOR,
        lambda document: [(["solver"], "The 'solver' settings")] if "solver" in document else [],
    ),
    (
        _TRADE_OFF_MINOR,
        lambda document: [(["trade_off"], "A 'trade_off'")] if "trade_off" in document else [],
    ),
    (_OBJECTIVES_MINOR, _objectives_places),
    (_VARIED_MINOR, _varied_places),
)


def _per_member_keys(document: Mapping[str, Any]) -> list[_Problem]:
    """E100 for each use of what format 0.4 (#258) or a later minor added in a file whose
    minor is older (spec 1 "Versioning")."""
    version = document.get("format_version")
    return [
        _issue(
            at,
            document,
            f"{what} arrived in format version 0.{minor}, but this file is format "
            f"version {version}, which has none.",
            f"Set 'format_version' to \"0.{minor}\", or remove it.",
        )
        for minor, places in _LATER_MINORS
        if _older_than(document, minor)
        for at, what in places(document)
    ]


# Integers longer than this many bits (about 4,200 decimal digits) are replaced before
# validation: jsonschema formats the offending value with repr() when it builds an error,
# and Python refuses to print an integer of more than 4,300 digits.
_HUGE_INTEGER_BITS = 14_000


def _is_huge_integer(value: object) -> bool:
    return is_whole(value) and value.bit_length() > _HUGE_INTEGER_BITS


def _without_huge_integers(document: object) -> object:
    """``document``, or a copy with every very large integer replaced by 0.

    The copy keeps every key and JSON type, so the schema reports the same problems at the
    same paths; messages name a number's kind, never its value. Both walks use an explicit
    stack, so a deeply nested file cannot exhaust Python's recursion limit here.
    """
    stack: list[Iterable[object]] = [(document,)]
    while stack:
        values = stack.pop()
        if any(isinstance(value, int) and _is_huge_integer(value) for value in values):
            break
        # Only objects and arrays go on the stack, never their numbers (#696).
        stack.extend(value.values() for value in values if isinstance(value, dict))
        stack.extend(value for value in values if isinstance(value, list))
    else:
        return document
    holder: list[object] = [document]
    work: list[tuple[dict[Any, object] | list[object], Any]] = [(holder, 0)]
    while work:
        container, key = work.pop()
        value = container[key]
        if isinstance(value, dict):
            copied_dict = dict(value)
            container[key] = copied_dict
            work.extend((copied_dict, name) for name in copied_dict)
        elif isinstance(value, list):
            copied_list = list(value)
            container[key] = copied_list
            work.extend((copied_list, index) for index in range(len(copied_list)))
        elif _is_huge_integer(value):
            container[key] = 0
    return holder[0]


def _version_issue(document: Mapping[str, Any]) -> Issue | None:
    """E101 for a ``format_version`` string this reader cannot open as it is; ``None``
    otherwise (``ithax.model.migration.version_issue``, which says in its hint whether the
    file can be converted). A missing or non-string ``format_version`` is left to the
    schema (E100).
    """
    version = document.get("format_version")
    if not isinstance(version, str):
        return None
    return version_issue(version)


def _problems_from_error(error: ValidationError, document: object) -> list[_Problem]:
    """Plain-language E100 issues for one validator error; its own message is never used."""
    at: list[Segment] = list(error.absolute_path)
    instance = error.instance
    where = _describe(at, document, capital=True)
    place = _describe(at, document, capital=False)
    if error.validator == "additionalProperties" and isinstance(instance, dict):
        known = list(error.schema.get("properties", {})) if isinstance(error.schema, dict) else []
        allowed = ", ".join(_allowed_keys(at, known, document))
        return [
            _issue(
                [*at, key],
                document,
                f"{where} has an unknown key '{key}'.",
                f"Remove '{key}' or correct its spelling. The keys allowed here are: {allowed}.",
            )
            for key in instance
            if key not in known
        ]
    if error.validator == "required" and isinstance(instance, dict):
        required = error.validator_value if isinstance(error.validator_value, list) else []
        return [
            _issue(
                [*at, key],
                document,
                f"{where} is missing the required key '{key}'.",
                f"Add '{key}' to {place}.",
            )
            for key in required
            if key not in instance
        ]
    if error.validator == "type":
        expected = "a JSON object" if not at else _expected_type(error.validator_value)
        return [
            _issue(
                at,
                document,
                f"{where} must be {expected}, not {_json_kind(instance)}.",
                f"Change {place} to {expected}.",
            )
        ]
    if error.validator == "not" and len(at) == 1 and isinstance(document, dict):
        key = str(at[0])
        owner = _domain_keys()[0][key]
        return [
            _issue(
                at,
                document,
                f"The key '{key}' belongs to the '{owner}' domain, but this model's domain is "
                f"'{document['domain']}'.",
                f"Remove '{key}', or change 'domain' if the model is meant for the '{owner}' "
                "domain.",
            )
        ]
    if error.validator == "not" and isinstance(document, dict):
        key = str(at[-1])
        domain = document["domain"]
        return [
            _issue(
                at,
                document,
                f"{where} is not allowed in a model of the '{domain}' domain.",
                f"Remove '{key}'. {_NOT_IN_DOMAIN.get((domain, key), '')}".rstrip(),
            )
        ]
    # Not reached with the shipped schema; kept so that a schema change can never show a
    # validator's own message to a user.
    return [
        _issue(
            at,
            document,
            f"{where} does not fit the model format.",
            "Correct this value; the model format is described in spec 1.",
        )
    ]


#: Why a key inside an entry is not allowed in a domain (spec 5 "Model file for the new
#: domains", #437), said after "Remove '<key>'.".
_NOT_IN_DOMAIN: Mapping[tuple[str, str], str] = MappingProxyType(
    {
        ("process", "time_step"): "A process model is not stepped: its engine moves from "
        "event to event.",
        ("system_dynamics", "replications"): "A system dynamics model is deterministic, so "
        "a run has one replication.",
        ("system_dynamics", "warmup"): "A system dynamics model is deterministic; its "
        "statistics start at time 0.",
        ("system_dynamics", "search"): "A search runs on process models only.",
        ("agent", "search"): "A search runs on process models only.",
    }
)


def _issue(path: Sequence[Segment], document: object, message: str, hint: str) -> _Problem:
    return _Problem(tuple(path), message, hint, _component_id(path, document))


def _allowed_keys(at: Sequence[Segment], known: list[str], document: object) -> list[str]:
    """The keys allowed in the object at ``at``; at top level, those of the model's domain,
    and in an experiment, those its domain does not forbid (#437)."""
    domain = document.get("domain") if isinstance(document, dict) else None
    if not isinstance(domain, str):
        return known
    allowed = _domain_keys()[1]
    if not at and domain in allowed:
        return list(allowed[domain])
    if len(at) == 2 and at[0] == "experiments":
        return [key for key in known if key not in _experiment_keys_forbidden(domain)]
    return known


@cache
def _experiment_keys_forbidden(domain: str) -> frozenset[str]:
    """The experiment keys the schema forbids in ``domain`` (spec 5; #437)."""
    for branch in _schema()["allOf"]:
        if branch["if"]["properties"]["domain"]["const"] == domain:
            rules = branch["then"]["properties"].get("experiments", {})
            properties = rules.get("items", {}).get("properties", {})
            return frozenset(key for key, rule in properties.items() if rule == {"not": {}})
    return frozenset()


def _component_id(path: Sequence[Segment], document: object) -> str | None:
    """The id of the component the path lies in, when it has a string id."""
    if len(path) < 2 or path[0] != "components" or not isinstance(path[1], int):
        return None
    item = _value_at(path[:2], document)
    if isinstance(item, dict) and isinstance(item.get("id"), str):
        component: str = item["id"]
        return component
    return None


# Entries named by a noun and their id rather than "item n of ...": the top-level lists,
# and the scenarios of an experiment.
_NOUNS = {
    "components": "component",
    "connections": "connection",
    "experiments": "experiment",
    "objectives": "objective",
    "constraints": "constraint",
    "variables": "variable",
}


def _describe(path: Sequence[Segment], document: object, *, capital: bool) -> str:
    """The place ``path`` names, in plain language: "component 'till'", "'set' in ..."."""
    text = _place(list(path), document)
    return text[0].upper() + text[1:] if capital else text


def _place(path: list[Segment], document: object) -> str:
    if not path:
        return "the model file"
    *parent, last = path
    if isinstance(last, int):
        container = parent[-1] if parent else None
        noun = None
        if len(path) == 2 and isinstance(container, str):
            noun = _NOUNS.get(container)
        elif len(path) == 4 and path[0] == "experiments" and container == "scenarios":
            noun = "scenario"
        if noun is None:
            return f"item {last + 1} of {_place(parent, document)}"
        item = _value_at(path, document)
        ident = item.get("id") if isinstance(item, dict) else None
        text = f"{noun} {quoted(ident)}" if isinstance(ident, str) else f"{noun} {last + 1}"
        if len(path) > 2:
            text += f" in {_place(path[:-2], document)}"
        return text
    if parent == ["parameters"]:
        return f"parameter {quoted(last)}"
    text = quoted(last)
    if parent:
        text += f" in {_place(parent, document)}"
    return text


def _value_at(path: Sequence[Segment], document: object) -> object:
    value: object = document
    for segment in path:
        if isinstance(segment, int) and isinstance(value, list) and segment < len(value):
            value = value[segment]
        elif isinstance(segment, str) and isinstance(value, dict) and segment in value:
            value = value[segment]
        else:
            return None
    return value


_TYPE_NAMES = {
    "object": "an object",
    "array": "an array",
    "string": "text",
    "number": "a number",
    "integer": "a whole number",
    "boolean": "true or false",
    "null": "null",
}


def _expected_type(validator_value: object) -> str:
    names = validator_value if isinstance(validator_value, list) else [validator_value]
    return " or ".join(_TYPE_NAMES.get(str(name), str(name)) for name in names)


def _json_kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "an array"
    if isinstance(value, str):
        return "text"
    return "a number"


class _Places:
    """Sort keys for places: array indexes in numeric order, keys by name as a JSON Pointer
    writes them.

    A segment of ASCII digits sorts as a number, compared by length and then by text
    after leading zeros are dropped, so a key of any length needs no int() conversion
    (Python refuses to convert more than 4,300 digits). Object keys made of digits sort
    the same way; they never share a parent with an array index. The key of a segment is made
    once, since many places can hold one long name.
    """

    def __init__(self) -> None:
        self._parts: dict[str, tuple[int, int, str, str]] = {}

    def key(self, at: Sequence[Segment]) -> tuple[tuple[int, int, str, str], ...]:
        return tuple(self._part(str(segment)) for segment in at)

    def _part(self, segment: str) -> tuple[int, int, str, str]:
        part = self._parts.get(segment)
        if part is None:
            text = pointer(segment)[1:]
            if _INDEX.fullmatch(text):
                digits = text.lstrip("0") or "0"
                part = (0, len(digits), digits, text)
            else:
                part = (1, 0, text, "")
            self._parts[segment] = part
        return part
