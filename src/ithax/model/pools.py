"""The units of each ``resource_pool`` that a server's item is served with (spec 2 "Pool"): one
of its ``pool``, or the number that ``pools`` gives for each (#924). The engine, validation and
the findings all read a server's pools here."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = ["pool_units"]


def pool_units(settings: Mapping[str, Any]) -> dict[str, Any]:
    """The units that ``settings`` ask for by pool: a number or a parameter, as written."""
    several = settings.get("pools")
    pool = settings.get("pool")
    units: dict[str, Any] = {} if pool is None else {str(pool): 1}
    return {**units, **(several if isinstance(several, Mapping) else {})}
