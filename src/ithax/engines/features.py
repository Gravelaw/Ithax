"""The features of an ``optimization`` model, and which engine solves each (review of PR
#381; spec 2 "Mathematical optimization in the model file", "Features an engine supports").

An adapter never drops a part of the model it does not solve: each optimization adapter
names the features it supports in ``SUPPORTED``, and its ``validate`` refuses every other
feature the model uses with E523 at the feature's first place, its hint naming the engines
that support it. ``tests/engines/test_features.py`` walks every feature against every
optimization adapter, and every key the schema allows an ``optimization`` model against
``FEATURE_KEYS`` and ``CORE_KEYS``, so a feature added later must be declared here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ithax.model.issues import Issue
from ithax.model.model import IndexedProgram, Model

__all__ = [
    "CORE_KEYS",
    "FEATURES",
    "FEATURE_KEYS",
    "SUPPORTED",
    "features_used",
    "unsupported",
]

#: Every feature an ``optimization`` model may use beyond a linear program of continuous
#: variables.
FEATURES = ("integer", "indexed", "expression", "trade_off", "solver")
#: The top-level key or the item key that brings each feature into a file.
FEATURE_KEYS: Mapping[str, tuple[str, ...]] = {
    "integer": ("type",),
    "indexed": (
        "where",
        "outside",
        "sets",
        "tables",
        "for",
        "terms",
        "over",
        "index",
        "variable",
        "coefficient",
        "values",
    ),
    "expression": ("expression",),
    "trade_off": ("trade_off",),
    "solver": ("solver",),
}
#: The keys of an ``optimization`` model that every optimization engine solves.
CORE_KEYS = frozenset(
    {"format_version", "meta", "domain", "parameters", "run", "variables", "objective"}
    | {"constraints", "id", "sense", "linear", "op", "rhs", "lower", "upper", "scenarios"}
    # Words that are written out before a model reaches its engine (#1158).
    | {"when", "soft", "or_zero"}
)
#: The features each optimization engine solves (HiGHS from M5, SCIP from M20, #348): an
#: indexed model reaches both expanded, and SCIP takes the solver settings as its limits.
SUPPORTED: Mapping[str, frozenset[str]] = {
    "highs": frozenset({"integer", "indexed", "trade_off", "solver"}),
    "scip": frozenset({"integer", "indexed", "expression", "solver"}),
}

_NAMES = {
    "integer": "an integer or binary variable",
    "indexed": "an indexed model (sets and tables)",
    "expression": "a nonlinear 'expression'",
    "trade_off": "a 'trade_off' of several objectives",
    "solver": "the 'solver' settings",
}
_ENGINE_NAMES = {"highs": "HiGHS", "scip": "SCIP"}


def _expression_place(declared: IndexedProgram) -> tuple[str | int, ...] | None:
    if declared.objective.expression is not None:
        return ("objective", "expression")
    for index, item in enumerate(declared.constraints):
        if item.expression is not None:
            return ("constraints", index, "expression")
    return None


def features_used(model: Model) -> dict[str, tuple[str | int, ...]]:
    """Each feature ``model`` uses, with the first place in the file that uses it."""
    program, declared = model.program, model.declared
    if program is None or declared is None:
        return {}
    used: dict[str, tuple[str | int, ...]] = {}
    for index, variable in enumerate(declared.variables):
        if variable.type != "continuous":
            used["integer"] = ("variables", index, "type")
            break
    if declared.sets:
        used["indexed"] = ("sets",)
    place = _expression_place(declared)
    if place is not None:
        used["expression"] = place
    if program.trade_off is not None:
        used["trade_off"] = ("trade_off",)
    if program.settings.time_limit is not None or program.settings.mip_gap is not None:
        used["solver"] = ("solver",)
    return {feature: used[feature] for feature in FEATURES if feature in used}


def _engines(feature: str) -> list[str]:
    return [name for name, features in SUPPORTED.items() if feature in features]


def unsupported(model: Model, engine: str) -> list[Issue]:
    """E523 for each feature ``model`` uses that ``engine`` does not solve."""
    issues = []
    supported = SUPPORTED[engine]
    used = features_used(model)
    for feature, at in used.items():
        if feature in supported:
            continue
        others: Sequence[str] = _engines(feature)
        able = [name for name in others if SUPPORTED[name].issuperset(used)]
        if able:
            hint = f"Set 'engine' in 'run' to '{able[0]}', which solves it, or remove it."
        elif others:
            # Each engine would send the user to the other (#596).
            lacks = next(one for one in used if one not in SUPPORTED[others[0]])
            hint = f"No engine solves it together with {_NAMES[lacks]} yet: remove one of them."
        else:
            hint = "Remove it: no installed engine solves it."
        issues.append(
            Issue(
                code="E523",
                component=None,
                path="/" + "/".join(str(part) for part in at),
                message=f"{_ENGINE_NAMES[engine]} does not solve {_NAMES[feature]}.",
                hint=hint,
            )
        )
    return issues
