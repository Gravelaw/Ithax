"""The size limit of every request body (spec 3 "Service rules", "What an input may cost";
#564).

``BodyLimit`` is ASGI middleware. It reads an HTTP request's whole body before the route
sees it, refusing it with 400 and E184 when it is larger than the route's limit: at once
when ``Content-Length`` says so, and otherwise as soon as more than the limit has been
read, so no route parses or spools a body past its limit. The route then reads the body
from what the middleware kept. The limits are ``limit_of``'s:

- ``MAX_MODEL_BYTES`` for the bodies that carry a model: ``PUT .../model``,
  ``POST /v1/projects`` (a template's model) and ``POST .../model/edits``, whose batch may
  set as much as a model holds;
- none here for ``POST .../data``, whose route counts its own body against the upload's
  limit and refuses with E189 (``ithax.service.data``);
- ``MAX_BODY_BYTES`` for every other body, none of which carries model content.

``MAX_MODEL_BYTES`` is also the most a ``model.json`` may hold (``ithax.service.model_store``).
The middleware sits inside ``Hardening``, so a body is read only for a request that has
passed the host and token rules.
"""

from __future__ import annotations

import re

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ithax.model.issues import Issue
from ithax.service.errors import MALFORMED, error_response

__all__ = ["MAX_BODY_BYTES", "MAX_MODEL_BYTES", "BodyLimit", "limit_of", "too_large"]

#: The most a model's body, an edit batch's body or a ``model.json`` may hold (proposed).
MAX_MODEL_BYTES = 8 * 2**20
#: The most any other request body may hold (proposed).
MAX_BODY_BYTES = 2**20

_MODEL_BODIES = (
    ("PUT", re.compile(r"/v1/projects/[^/]+/model")),
    ("POST", re.compile(r"/v1/projects")),
    ("POST", re.compile(r"/v1/projects/[^/]+/model/edits")),
)
_OWN_LIMIT = (("POST", re.compile(r"/v1/projects/[^/]+/data")),)


def limit_of(method: str, path: str) -> int | None:
    """The most the body of ``method path`` may hold; ``None`` for a route that counts its
    own body (the data upload)."""
    if any(method == m and pattern.fullmatch(path) for m, pattern in _OWN_LIMIT):
        return None
    if any(method == m and pattern.fullmatch(path) for m, pattern in _MODEL_BODIES):
        return MAX_MODEL_BYTES
    return MAX_BODY_BYTES


def _mib(size: int) -> str:
    return f"{size // 2**20} MiB"


def too_large(limit: int) -> Issue:
    """The E184 issue of a body larger than ``limit``."""
    return Issue(
        code=MALFORMED,
        component=None,
        path="",
        message=f"The request body is larger than {_mib(limit)}, the most this request takes.",
        hint="Send a smaller body; a model, its request and an edit batch may hold "
        f"{_mib(MAX_MODEL_BYTES)}, and any other request {_mib(MAX_BODY_BYTES)}.",
    )


def _declared(headers: Headers) -> int | None:
    length = headers.get("content-length", "")
    return int(length) if length.isdigit() else None


class BodyLimit:
    """ASGI middleware refusing a request body over its route's limit (module docstring)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = limit_of(scope["method"], scope["path"]) if scope["type"] == "http" else None
        if limit is None:
            await self.app(scope, receive, send)
            return
        declared = _declared(Headers(scope=scope))
        body = None if declared is not None and declared > limit else await _read(receive, limit)
        if body is None:
            issue = too_large(limit)
            await error_response(400, MALFORMED, issue.message, [issue])(scope, receive, send)
            return
        await self.app(scope, _replay(body, receive), send)


async def _read(receive: Receive, limit: int) -> list[Message] | None:
    """The body's messages, ``None`` as soon as they hold more than ``limit`` bytes. A
    disconnect ends the reading; it is passed on, so the route sees it."""
    messages: list[Message] = []
    size = 0
    while True:  # bound: the body's last message, a disconnect, or the limit
        message = await receive()  # ends: the server's next message of this request
        messages.append(message)
        if message["type"] != "http.request":
            return messages
        size += len(message.get("body", b""))
        if size > limit:
            return None
        if not message.get("more_body", False):
            return messages


def _replay(messages: list[Message], receive: Receive) -> Receive:
    """A ``receive`` that gives the read body back as one message, then the server's."""
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.request")
    pending: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]
    pending += [m for m in messages if m["type"] != "http.request"]

    async def replayed() -> Message:
        if pending:
            return pending.pop(0)
        return await receive()  # ends: the server's next message (a disconnect)

    return replayed
