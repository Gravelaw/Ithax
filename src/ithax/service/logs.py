"""The service's log lines and the id of each request (spec 3 "Service rules", Log; #829).

Every message of the service, and of uvicorn under it, is one line on the standard error, which
the launcher keeps in ``service.log``: the time, the level, the request's id in brackets (``-``
for what no request asked for), where it comes from, and the message. A traceback follows its
line. An error body names the same id (``ithax.service.errors.error_body``).
"""

from __future__ import annotations

import contextlib
import logging
import secrets
from collections.abc import Iterator
from contextvars import ContextVar
from datetime import UTC, datetime

from starlette.types import ASGIApp, Receive, Scope, Send

from ithax.runs.manifest import utc_text

__all__ = ["RequestIds", "logging_to_stderr", "request_id"]

#: The id of the request that is being answered; ``None`` outside one.
request_id: ContextVar[str | None] = ContextVar("ithax_request_id", default=None)


class RequestIds:
    """ASGI middleware that gives each request and WebSocket an id of eight hexadecimal digits.

    The id is not taken back: the server answers each in a task of its own, and the handler of an
    unexpected error, which names the id too, runs after every middleware has returned."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            request_id.set(secrets.token_hex(4))
        await self.app(scope, receive, send)


class _Lines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Worked out here, in the thread that logs: it knows which request it works for.
        record.at = utc_text(datetime.fromtimestamp(record.created, UTC))
        record.request = request_id.get() or "-"
        return super().format(record)


@contextlib.contextmanager
def logging_to_stderr() -> Iterator[None]:
    """Writes what is logged meanwhile, by any logger, to the standard error."""
    handler = logging.StreamHandler()
    handler.setFormatter(_Lines("%(at)s %(levelname)s [%(request)s] %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        yield
    finally:
        root.removeHandler(handler)
