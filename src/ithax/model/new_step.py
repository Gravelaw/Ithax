"""The step of a new ``agent`` model from its fastest rate (spec 5 "Agent-based models", Steps
that are too long; #806).

It is apart from ``ithax.model.edits``, which the MCP server reads for the edits' schemas:
this needs the loader, and a client never does.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ithax.model.domain import domains
from ithax.model.loading import build_document
from ithax.model.validation import InstalledEngine
from ithax.model.validation.agent_steps import LeavingRates

__all__ = ["fit_new_step"]

#: The most the step is divided by: past it a run would take too many, and W207 warns.
MOST_SHARE = 1_000


def _has_transitions(model: Mapping[str, Any]) -> bool:
    components = model.get("components")
    return isinstance(components, list) and any(
        isinstance(item, dict) and item.get("type") == "transition" for item in components
    )


def _chosen(before: Mapping[str, Any], after: Mapping[str, Any], edits: Sequence[Any]) -> set[str]:
    """The experiments whose step the batch sets, and with any, those it makes: they may have
    copied it (``set_experiment``)."""
    chosen = {
        edit["id"] for edit in edits if edit["edit"] == "set_experiment" and "time_step" in edit
    }
    if chosen:
        there = {item["id"] for item in before.get("experiments", ())}
        chosen |= {item["id"] for item in after.get("experiments", ())} - there
    return chosen


def fit_new_step(before: Mapping[str, Any], after: dict[str, Any], edits: Sequence[Any]) -> None:
    """Shortens the step in ``after``, what ``apply_edits`` made of ``before`` (each
    passes the schema pass), when ``edits``
    gave an ``agent`` model its first transitions: an experiment that still has a new project's
    step, which they do not set, gets one that is short for the rates."""
    if after["domain"] != "agent" or _has_transitions(before) or not _has_transitions(after):
        return
    # Which engine runs it does not matter here, so none is looked for (E102).
    plain = {key: value for key, value in after.items() if key != "run"}
    built = build_document(plain, engines=(InstalledEngine("any", ("agent",)),)).model
    if built is None:
        return  # a value another check refuses
    chosen = _chosen(before, after, edits)
    rates = LeavingRates(built)
    kind = domains()["agent"].experiments
    assert kind is not None  # an agent model has experiments
    for experiment, raw in zip(built.experiments, after.get("experiments", ()), strict=True):
        if raw.get("time_step") == kind.new["time_step"] and raw["id"] not in chosen:
            found = rates.long_step(experiment)
            if found is not None and found.share <= MOST_SHARE:
                raw["time_step"] = found.shorter
