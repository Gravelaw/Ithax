"""E122 for a ``failure`` whose repairs go first among those who wait for a person, and no pool
to wait for (spec 2 "Repair by a person"; #922)."""

from __future__ import annotations

from ithax.model.issues import Issue
from ithax.model.model import Model
from ithax.model.validation._common import _issue, _quote

__all__ = ["repair_issues"]


def repair_issues(model: Model) -> list[Issue]:
    """E122: ``repair_first`` and no ``repair_pool``."""
    return [
        _issue(
            "E122",
            ("components", index, "params", "repair_pool"),
            f"{_quote(block.id)} has 'repair_first', and no 'repair_pool' whose work the repairs "
            "go before.",
            "Name the pool that does the repairs in 'repair_pool', or remove 'repair_first'.",
            block.id,
        )
        for index, block in enumerate(model.components if model.domain == "process" else ())
        if block.settings.get("repair_first") is True and "repair_pool" not in block.settings
    ]
