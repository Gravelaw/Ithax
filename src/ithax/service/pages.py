"""``/v1/page-codes``: the token for a page that a browser opens (spec 3 "Service rules",
Token; #832). What a code is and who may give it back: ``ithax.service.page_codes``.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from ithax.runs.proc import in_wsl, peer_users
from ithax.service.errors import REFUSED, TOKEN, ServiceError
from ithax.service.page_codes import PageCodes
from ithax.service.state import ServiceState, service_state
from ithax.service_protocol import LOCAL_ADDRESS

__all__ = ["router"]

_log = logging.getLogger(__name__)

#: Whether the system says whose process is at the other end of a connection.
PEERS_KNOWN = sys.platform == "linux"
#: Root can read ``service.json`` in any case, and relays a browser of Windows into a WSL whose
#: network is its own (NAT).
ROOT = 0


def _from_this_user(request: Request, port: int, codes: PageCodes) -> bool:
    """Whether the request comes from a process of the service's own user, or root's; or, in a
    WSL that shares the network of Windows, from Windows: no process here holds its end."""
    if not PEERS_KNOWN:
        return True
    try:
        assert request.client is not None  # a TCP connection has one
        users = peer_users((request.client.host, request.client.port), (LOCAL_ADDRESS, port))
    except OSError:
        users = set()
    if users is None and in_wsl():
        return True
    if users and users <= {os.getuid(), ROOT}:
        return True
    if codes.may_log():
        _log.warning(
            "A page's code was sent by another user of this computer: %s.", sorted(users or ())
        )
    return False


router = APIRouter(prefix="/v1/page-codes")

State = Annotated[ServiceState, Depends(service_state)]


class PageCode(BaseModel):
    """The body of ``POST /v1/page-codes``, and of the request that gives the code back."""

    model_config = ConfigDict(extra="forbid")

    code: str


class PageToken(BaseModel):
    """The body of ``POST /v1/page-codes/take``."""

    model_config = ConfigDict(extra="forbid")

    token: str


@router.post("", response_model=PageCode)
def new_code(state: State) -> PageCode:
    """A code for the address of one page."""
    return PageCode(code=state.page_codes.new())


@router.post("/take", response_model=PageToken)
def take_code(body: PageCode, request: Request, state: State) -> PageToken:
    """The token for a code, which needs no token."""
    if not _from_this_user(request, state.config.port, state.page_codes):
        raise ServiceError(
            403, REFUSED, "Only the user who started Ithax can open a page with this code."
        )
    if not state.page_codes.take(body.code):
        raise ServiceError(401, TOKEN, "The code was used before, or is too old.")
    return PageToken(token=state.config.token)
