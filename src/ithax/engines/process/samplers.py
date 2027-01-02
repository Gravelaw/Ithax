"""A distribution of the engine input as what draws from it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ithax.model.distributions import Sampler, sampler_from_numbers

__all__ = ["sampler_from_json"]

# The keys of a distribution object that are not named fields.
_DIST_KEYS = frozenset({"dist", "values"})


def sampler_from_json(distribution: Mapping[str, Any]) -> Sampler:
    """The sampler of a distribution as the engine input holds it: ``dist``, its named
    fields as SI floats, and ``values`` for an ``empirical``."""
    fields = {name: float(value) for name, value in distribution.items() if name not in _DIST_KEYS}
    values = distribution.get("values")
    return sampler_from_numbers(
        str(distribution["dist"]),
        fields,
        [float(value) for value in values] if values is not None else None,
    )
