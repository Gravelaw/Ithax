"""``GET /v1/system``: detected hardware and the active tier (spec 3 "Endpoints" and
"Hardware tiers").

The response is ``{cores, memory, graphics, tier, workers, remote_host}``: ``memory`` in
bytes (or ``null``), ``graphics`` the vendors found (or ``null``), ``workers`` what a run
receives on the active tier, ``remote_host`` the SSH destination that ``remote`` runs go to
until the service restarts (or ``null``), which the settings may have changed since. The
second start of the service probes this route (spec 3 "One service per user"). Its shape is
``SystemInfo``, the route's ``response_model`` (#250).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from ithax.service.hardware import TierName, tier_workers
from ithax.service.state import ServiceState, service_state

__all__ = ["SystemInfo", "router"]

router = APIRouter(prefix="/v1")


class SystemInfo(BaseModel):
    """The body of ``GET /v1/system``."""

    model_config = ConfigDict(extra="forbid")

    cores: int
    memory: int | None
    graphics: list[str] | None
    tier: TierName
    workers: int
    remote_host: str | None


@router.get("/system", response_model=SystemInfo)
def get_system(state: Annotated[ServiceState, Depends(service_state)]) -> SystemInfo:
    """Cores, memory, graphics, the active tier and its workers, and the remote host in use."""
    hardware = state.hardware
    remote = state.runs.settings.remote
    return SystemInfo(
        cores=hardware.cores,
        memory=hardware.memory,
        graphics=None if hardware.graphics is None else list(hardware.graphics),
        tier=state.tier,
        workers=tier_workers(state.tier, hardware.cores),
        remote_host=None if remote is None else remote.destination,
    )
