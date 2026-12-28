"""The project events broadcaster behind ``GET /v1/projects/{pid}/events`` (spec 3
"Endpoints", "External edits"; the route is in ``ithax.service.models``).

``ProjectEvents`` sends each event of a project to every listener of that project. A
listener lives in the event loop that serves its WebSocket; events are published from any
thread (the routes that write the model run in FastAPI's thread pool, and the run driver
of AKS-112 in its own threads) and reach each listener's loop through
``call_soon_threadsafe``, in the order they were published. Three kinds are published:

- ``model_written(pid, revision, client, renames)``: ``{"type": "model", "revision",
  "client"}``, on every write of the model (AKS-111), with ``renames`` where its edits renamed
  a component or a parameter (#506);
- ``run_changed(pid, run_id, state)``: ``{"type": "run", "run_id", "state"}``, when a run
  is created (``queued``) and on every run state change (``ithax.service.run_service``,
  AKS-112);
- ``data_changed(pid, file, change, client)``: ``{"type": "data", "file", "change",
  "client"}``, after an import (``imported``), a removal (``removed``) or a unit change
  (``units``) of a data file has committed, with the file's stored name and the request's
  ``X-Client`` (#266, M9-65).

The WebSocket first checks the token message (``authenticate_websocket``), then sends
``{"type": "model", "revision": N, "client": null}`` with the current revision, then every
later event. A project the service does not know (E185), or one it cannot read (E186), is
closed with 1008 and that code as the reason, after the token (AKS-111, owner to confirm).
What the client sends after its token is read and ignored, so that its leaving is seen.

A listener's queue holds at most ``MAX_QUEUED_EVENTS`` (#569). An event published while
that many wait is not queued: the listener is marked slow, and ``attend``, which both
WebSocket streams run under, closes its socket with 1013 and the reason ``slow``, also when
the handler is waiting in a send the client does not read (review of PR #657). A client that
connects again gets the current state first, as every connection does, so it misses only the
events between; the service's memory does not grow with what a client does not read.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import Coroutine, Iterator, Mapping, Sequence
from typing import Any

from starlette.websockets import WebSocket, WebSocketDisconnect

__all__ = [
    "CLOSE_WAIT_S",
    "MAX_QUEUED_EVENTS",
    "SLOW",
    "TRY_AGAIN_LATER",
    "Event",
    "Listener",
    "ProjectEvents",
    "Rename",
    "attend",
    "forward",
    "until_closed",
]

Event = Mapping[str, Any]
#: ``{"kind": "component" | "parameter", "from", "to"}``.
Rename = Mapping[str, str]

#: The most events a listener's queue holds (spec 3 "Bounded queues and registries";
#: proposed).
MAX_QUEUED_EVENTS = 1000
#: The close code and reason of a listener that fell that far behind.
TRY_AGAIN_LATER = 1013
SLOW = "slow"


#: How long a slow listener's close waits for the client to read again: uvicorn sends the
#: close frame only once the client has taken what was sent before it. After it the
#: listener is removed without the frame; the socket and its unsent bytes stay until the
#: client leaves or reads them, or the service ends, since uvicorn's close of the transport
#: waits for those bytes (second review of PR #657).
CLOSE_WAIT_S = 10.0


class Listener:
    """One listener of one project: the events published to it, in order, read with
    ``next`` in the event loop it was made in."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self._queue: asyncio.Queue[Event] = asyncio.Queue(MAX_QUEUED_EVENTS)
        self._fell_behind = asyncio.Event()

    def deliver(self, event: Event) -> None:
        """Queue ``event`` from any thread; dropped when the listener's loop has closed."""
        with contextlib.suppress(RuntimeError):
            self.loop.call_soon_threadsafe(self._put, event)

    def _put(self, event: Event) -> None:
        """In the listener's loop: queue ``event``, or mark the listener slow when its
        queue is full; a slow listener's events are dropped."""
        if self.slow:
            return
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            self._fell_behind.set()

    async def next(self) -> Event:
        """The next event."""
        return await self._queue.get()  # ends: the next event, or the caller's cancel

    @property
    def slow(self) -> bool:
        """Whether an event found the queue full."""
        return self._fell_behind.is_set()

    async def fell_behind(self) -> None:
        """Returns once the listener is ``slow``."""
        await self._fell_behind.wait()  # ends: the queue found full, or the caller's cancel


class ProjectEvents:
    """The listeners of every project, and publishing to them; safe from any thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._listeners: dict[str, list[Listener]] = {}

    @contextlib.contextmanager
    def listen(self, pid: str) -> Iterator[Listener]:
        """Listen to project ``pid`` while the block runs; called in an event loop."""
        listener = Listener(asyncio.get_running_loop())
        with self._lock:
            self._listeners.setdefault(pid, []).append(listener)
        try:
            yield listener
        finally:
            with self._lock:
                remaining = [item for item in self._listeners[pid] if item is not listener]
                if remaining:
                    self._listeners[pid] = remaining
                else:
                    del self._listeners[pid]

    def listeners(self, pid: str) -> int:
        """How many listeners project ``pid`` has."""
        with self._lock:
            return len(self._listeners.get(pid, ()))

    def publish(self, pid: str, event: Event) -> None:
        """Send ``event`` to every listener of project ``pid``."""
        with self._lock:
            listeners = list(self._listeners.get(pid, ()))
        for listener in listeners:
            listener.deliver(event)

    def model_written(
        self, pid: str, revision: int, client: str | None, renames: Sequence[Rename] = ()
    ) -> None:
        """A write of the model of ``pid``, now at ``revision``, by ``client``; ``None``
        for a save a replay finished, whose writer is not known (#71). ``renames`` are those
        that its edits made, in their order (#506)."""
        event: dict[str, Any] = {"type": "model", "revision": revision, "client": client}
        if renames:
            event["renames"] = [dict(rename) for rename in renames]
        self.publish(pid, event)

    def data_changed(self, pid: str, file: str, change: str, client: str) -> None:
        """A data file of ``pid``, ``file`` as stored, that ``client`` has ``imported``,
        ``removed`` or changed the ``units`` of (#266): every screen reads the project's data
        again."""
        self.publish(pid, {"type": "data", "file": file, "change": change, "client": client})

    def run_changed(self, pid: str, run_id: str, state: str) -> None:
        """A run of ``pid`` that has moved to ``state`` (AKS-112)."""
        self.publish(pid, {"type": "run", "run_id": run_id, "state": state})


async def until_closed(websocket: WebSocket) -> None:
    """Read and ignore what the client sends, until it leaves."""
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


def _seen(task: asyncio.Future[Any]) -> None:
    """Takes a task's exception, so one that ends beside another is not logged as lost."""
    if not task.cancelled():
        task.exception()


async def attend(
    websocket: WebSocket, listener: Listener, sending: Coroutine[Any, Any, None]
) -> None:
    """Run ``sending``, which sends ``listener``'s events, until it returns, the client
    leaves or the listener falls behind, whichever is first; then stop it wherever it waits.
    A listener that fell behind has its socket closed with 1013 and ``slow``."""
    work = asyncio.ensure_future(sending)
    leaving = asyncio.ensure_future(until_closed(websocket))
    behind = asyncio.ensure_future(listener.fell_behind())
    tasks = (work, leaving, behind)
    for task in tasks:
        task.add_done_callback(_seen)
    try:
        # ends: the last event sent, the socket closing, or the queue found full
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if leaving.done():
            return
        if work.done():
            work.result()
            return
    finally:
        for task in tasks:
            task.cancel()
    await asyncio.wait({work})  # ends: at its cancel, so no send is under way at the close
    # The client may leave while the close waits.
    with contextlib.suppress(TimeoutError, WebSocketDisconnect, RuntimeError):
        async with asyncio.timeout(CLOSE_WAIT_S):
            await websocket.close(code=TRY_AGAIN_LATER, reason=SLOW)


async def forward(websocket: WebSocket, listener: Listener, revision: int) -> None:
    """Send ``listener``'s events until the client leaves or falls behind, leaving out a
    ``model`` event the first message already covered (a write between listening and reading
    the revision)."""

    async def sending() -> None:
        while True:  # bound: ``attend`` stops it
            event = await listener.next()
            if event["type"] != "model" or event["revision"] > revision:
                await websocket.send_json(dict(event))

    await attend(websocket, listener, sending())
