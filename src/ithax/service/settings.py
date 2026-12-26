"""``/v1/settings``: the user's settings (spec 3 "Endpoints"; AKS-119, owner to confirm).

``GET`` gives ``{settings, issues}``, the settings of ``settings.json`` as the service
takes them; ``PUT`` writes any of them and gives the same body after the write. The
checks and the file are ``ithax.service.settings_store``. The thresholds take effect at the
next summary, the tier, the run settings and the idle timeout at the next start.
``POST /v1/settings/remote/check`` asks a remote host what it can run (#591).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from ithax.engines.registry import installed_adapters
from ithax.runs.remote import RemoteTarget
from ithax.service.settings_store import host_to_check
from ithax.service.state import ServiceState, service_state

__all__ = ["RemoteCheck", "router"]

router = APIRouter(prefix="/v1/settings")

State = Annotated[ServiceState, Depends(service_state)]


@router.get("")
def get_settings(state: State) -> dict[str, Any]:
    """The settings as the service takes them, and the issues of reading them."""
    return state.settings.read()


@router.put("")
async def put_settings(request: Request, state: State) -> dict[str, Any]:
    """Write the settings the body names."""
    body = await request.body()
    return await run_in_threadpool(state.settings.write, body)


class RemoteCheck(BaseModel):
    """The body of ``POST /v1/settings/remote/check``: why the host can run nothing, or its
    processors and which engines of this machine it lacks or has in another version."""

    model_config = ConfigDict(extra="forbid")

    problem: str | None
    cores: int | None
    lacks: list[str]


@router.post("/remote/check", response_model=RemoteCheck)
async def check_remote(request: Request, state: State) -> RemoteCheck:
    """Ask the host the body names what it can run, over ``ssh``, within 30 s; nothing is
    stored."""
    host = host_to_check(await request.body())
    target = RemoteTarget(host, state.runs.host_folders, checks=state.runs.host_checks)
    found = await run_in_threadpool(target.look)
    if found.problem is not None:
        return RemoteCheck(problem=found.problem, cores=None, lacks=[])
    adapters = installed_adapters().values()
    lacks = sorted(adapter.name for adapter in adapters if found.lacks(adapter) is not None)
    return RemoteCheck(problem=None, cores=found.cores, lacks=lacks)
