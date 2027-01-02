"""``GET /v1/system``: detected hardware and the active tier (spec 3 "Endpoints" and
"Hardware tiers"); ``POST /v1/system/stop`` stops an idle service (#815).

The response is ``{cores, memory, graphics, tier, workers, remote_host, version, commit}``:
``memory`` in bytes (or ``null``), ``graphics`` the vendors found (or ``null``), ``workers``
what a run receives on the active tier, ``remote_host`` the SSH destination that ``remote``
runs go to until the service restarts (or ``null``), which the settings may have changed
since, ``version`` and ``commit`` the build that runs (``ithax.build``). The second start of
the service probes this route (spec 3 "One service per user"). Its shape is ``SystemInfo``,
the route's ``response_model`` (#250).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

import ithax
from ithax.service.auth import request_client
from ithax.service.hardware import TierName, tier_workers
from ithax.service.state import ServiceState, service_state

__all__ = ["Stop", "SystemInfo", "router"]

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
    version: str
    commit: str | None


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
        version=ithax.__version__,
        commit=state.config.build.commit,
    )


class Stop(BaseModel):
    """The body of ``POST /v1/system/stop``: whether the service stops now, and what it is busy
    with when it does not."""

    model_config = ConfigDict(extra="forbid")

    stopping: bool
    unfinished_runs: int
    window_open: bool
    window_recent: bool
    requests: int


@router.post("/system/stop", response_model=Stop)
def stop_service(request: Request, state: Annotated[ServiceState, Depends(service_state)]) -> Stop:
    """Stop the service, unless a run, a window's stream or another request holds it: how another
    build of Ithax takes its place (``ithax.service_protocol.replace_other_build``; #815).

    Not every window has a stream open: Home and Settings have none. The person who starts
    another build means to use that one, but an assistant's MCP server starts by itself, so for
    that one a window counts for as long as the service would stay up for it: its idle limit."""
    lifetime, stop = state.lifetime, state.config.on_idle
    window_s = lifetime.timeout_s if request_client(request) == "mcp" else 0.0
    found = lifetime.end_if_free(window_s, may_end=stop is not None)
    if stop is not None and found.ended:
        stop()
    return Stop(
        stopping=found.ended,
        unfinished_runs=found.runs,
        window_open=found.sockets > 0,
        window_recent=found.window,
        requests=found.requests,
    )
