"""What a solver's answer says in the model's own words (#1158; spec 2 "Mathematical optimization
in the model file", "Planning words").

An engine solves a plan whose planning words are written out (``ithax.model.planning``), with
decisions and limits that the file does not have. ``in_words`` takes those out of its answer and
says what they stand for: by how much a soft limit is ``missed`` and what that costs the goal
(``cost``), and for a limit with ``when`` whether it is ``in_force``."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ithax.engines.optimize.values import is_tight
from ithax.model.model import LinearProgram
from ithax.model.planning import MADE, missed_names

__all__ = ["WORDS_FILE", "in_words", "words_of"]

#: The soft limits, and those with ``when``, of the program beside it.
WORDS_FILE = Path("planning.json")


def words_of(program: LinearProgram) -> dict[str, Any]:
    """What ``in_words`` needs of ``program``: the penalty of each soft limit, and the yes/no
    variable of each limit that depends on one; empty for a program with neither."""
    found = {
        "soft": {
            item.id: float(item.penalty) for item in program.constraints if item.penalty is not None
        },
        "when": {item.id: list(item.when) for item in program.constraints if item.when},
    }
    return {key: value for key, value in found.items() if value}


def _own(named: Mapping[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in named.items() if not name.startswith(MADE)}


def _limits(
    limits: Mapping[str, Mapping[str, Any]], values: Mapping[str, float], words: Mapping[str, Any]
) -> dict[str, Any]:
    """``limits`` of a plan with ``values``, as the file has them."""
    told = {name: dict(item) for name, item in _own(limits).items()}
    for name, penalty in words.get("soft", {}).items():
        if name in told:
            missed = sum(values.get(each, 0.0) for each in missed_names(name))
            missed = 0.0 if is_tight(missed) else missed
            told[name] |= {"missed": missed, "cost": missed * penalty}
    for name, (switch, value) in words.get("when", {}).items():
        if name not in told:
            continue
        in_force = round(values.get(switch, value)) == value
        told[name]["in_force"] = in_force
        if not in_force:  # its slack is the room it was given
            told[name] |= {"tight": False, "slack": None}
            told[name].pop("one_more", None)
    return told


def _why(why: Mapping[str, Any]) -> dict[str, Any]:
    """Why there is no plan, without what the file does not have."""

    def own(items: Any, key: str) -> Any:  # noqa: ANN401 - a list of a JSON document, or null
        return items and [item for item in items if not str(item[key]).startswith(MADE)]

    told = dict(why)
    for part, key in (("changes", "constraint"), ("runs_away", "variable")):
        if part in told:
            told[part] = own(told[part], key)
    conflict = told.get("conflict")
    if conflict:
        told["conflict"] = {**conflict, "bounds": own(conflict["bounds"], "variable")}
    return told


def in_words(solution: Mapping[str, Any], words: Mapping[str, Any]) -> dict[str, Any]:
    """``solution``, an engine's in the layout of spec 2, in the model's own words."""
    told = dict(solution)
    values = told.get("variables") or {}
    if "variables" in told:
        told["variables"] = _own(values)
    if "constraints" in told:
        told["constraints"] = _limits(told["constraints"], values, words)
    if told.get("why"):
        told["why"] = _why(told["why"])
    trade_off = told.get("trade_off")
    if trade_off:
        points = trade_off["front"]
        told["trade_off"] = {
            **trade_off,
            "front": [{**point, "variables": _own(point["variables"])} for point in points],
        }
        if "constraints" in trade_off:
            told["trade_off"]["constraints"] = [
                _limits(limits, point["variables"], words)
                for limits, point in zip(trade_off["constraints"], points, strict=True)
            ]
    return told
