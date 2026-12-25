"""Drops a file on a window, as a file manager does: ``python xdnd.py <window title> <file>``.

It speaks the X11 drag and drop protocol (XDND, version 5,
https://www.freedesktop.org/wiki/Specifications/XDND/) through libX11, with no pointer and no
other program: the file is held over the middle of the window until the window accepts it, then
dropped. It exits with 0 when the window says that it took the drop, else with a reason. It is a
program of its own because libX11 ends the process it runs in on an error.
"""

import ctypes
import ctypes.util
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

LIMIT_S = 20.0
#: The file is dropped once this many moves in a row were accepted.
STEADY = 10
CLIENT_MESSAGE, SELECTION_REQUEST, SELECTION_NOTIFY = 33, 30, 31
XA_ATOM, ANY_TYPE = 4, 0


class Event(ctypes.Structure):
    """An ``XEvent``: its type, then the fields as longs, since every one read here is a long
    or padded to one (an ``XEvent`` is 24 longs)."""

    _fields_ = (("longs", ctypes.c_long * 24),)

    @property
    def type(self) -> int:
        return int(self.longs[0]) & 0xFFFFFFFF


class Source:
    """The dragging side: a window that owns the drag's selection."""

    def __init__(self) -> None:
        self.x: Any = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XInternAtom.restype = ctypes.c_ulong
        self.x.XDefaultRootWindow.restype = ctypes.c_ulong
        self.x.XCreateSimpleWindow.restype = ctypes.c_ulong
        opened = self.x.XOpenDisplay(None)
        if not opened:
            sys.exit("no display")
        self.display = ctypes.c_void_p(opened)
        self.root = int(self.x.XDefaultRootWindow(self.display))
        self.window = int(
            self.x.XCreateSimpleWindow(self.display, ctypes.c_ulong(self.root), 0, 0, 1, 1, 0, 0, 0)
        )
        self.x.XSetSelectionOwner(
            self.display, self.atom("XdndSelection"), ctypes.c_ulong(self.window), 0
        )

    def atom(self, name: str) -> ctypes.c_ulong:
        return ctypes.c_ulong(self.x.XInternAtom(self.display, name.encode(), 0))

    def windows(self, under: int) -> Iterator[int]:
        """Every window under ``under``, itself first."""
        yield under
        root, parent, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
        children = ctypes.POINTER(ctypes.c_ulong)()
        self.x.XQueryTree(
            self.display,
            ctypes.c_ulong(under),
            ctypes.byref(root),
            ctypes.byref(parent),
            ctypes.byref(children),
            ctypes.byref(count),
        )
        for at in range(count.value):
            yield from self.windows(int(children[at]))

    def text(self, window: int, name: str) -> bytes | None:
        """A property of ``window``, or ``None`` when it has none."""
        kind, size = ctypes.c_ulong(), ctypes.c_int()
        items, rest = ctypes.c_ulong(), ctypes.c_ulong()
        value = ctypes.POINTER(ctypes.c_ubyte)()
        self.x.XGetWindowProperty(
            self.display,
            ctypes.c_ulong(window),
            self.atom(name),
            ctypes.c_long(0),
            ctypes.c_long(1024),
            0,
            ctypes.c_ulong(ANY_TYPE),
            ctypes.byref(kind),
            ctypes.byref(size),
            ctypes.byref(items),
            ctypes.byref(rest),
            ctypes.byref(value),
        )
        if kind.value == 0:
            return None
        return bytes(value[: items.value]) if size.value == 8 else b""

    def target(self, title: str) -> int:
        """The window named ``title`` that takes drops."""
        for window in self.windows(self.root):
            if self.text(window, "XdndAware") is None:
                continue
            if self.text(window, "_NET_WM_NAME") == title.encode():
                return window
        sys.exit(f"no window named {title!r} takes drops")

    def middle(self, window: int) -> tuple[int, int]:
        """The middle of ``window``, on the screen."""
        root, child = ctypes.c_ulong(), ctypes.c_ulong()
        x, y = ctypes.c_int(), ctypes.c_int()
        width, height, border, depth = (ctypes.c_uint() for _ in range(4))
        sizes = [ctypes.byref(each) for each in (x, y, width, height, border, depth)]
        self.x.XGetGeometry(self.display, ctypes.c_ulong(window), ctypes.byref(root), *sizes)
        self.x.XTranslateCoordinates(
            self.display,
            ctypes.c_ulong(window),
            ctypes.c_ulong(self.root),
            int(width.value // 2),
            int(height.value // 2),
            ctypes.byref(x),
            ctypes.byref(y),
            ctypes.byref(child),
        )
        return x.value, y.value

    def tell(self, window: int, name: str, *data: int) -> None:
        """Sends ``window`` the protocol's message ``name``; its first datum is this window."""
        event = Event()
        # type, serial, send_event, display, window, message_type, format, data[5]
        fields = [CLIENT_MESSAGE, 0, 1, 0, window, self.atom(name).value, 32, self.window, *data]
        for at, value in enumerate(fields):
            event.longs[at] = value
        self.x.XSendEvent(self.display, ctypes.c_ulong(window), 0, 0, ctypes.byref(event))
        self.x.XFlush(self.display)

    def give(self, asked: Event, uri: bytes) -> None:
        """Answers a request for the dragged data with ``uri``."""
        requestor, selection, target, prop, when = (int(asked.longs[at]) for at in range(5, 10))
        self.x.XChangeProperty(
            self.display,
            ctypes.c_ulong(requestor),
            ctypes.c_ulong(prop),
            ctypes.c_ulong(target),
            8,
            0,
            uri,
            len(uri),
        )
        event = Event()
        # type, serial, send_event, display, requestor, selection, target, property, time
        fields = [SELECTION_NOTIFY, 0, 1, 0, requestor, selection, target, prop, when]
        for at, value in enumerate(fields):
            event.longs[at] = value
        self.x.XSendEvent(self.display, ctypes.c_ulong(requestor), 0, 0, ctypes.byref(event))
        self.x.XFlush(self.display)

    def messages(self, uri: bytes) -> Iterator[tuple[int, int]]:
        """The protocol's messages that are waiting, each its kind and its second datum;
        requests for the data are answered on the way."""
        while self.x.XPending(self.display):  # ends when no event is waiting
            event = Event()
            self.x.XNextEvent(self.display, ctypes.byref(event))
            if event.type == SELECTION_REQUEST:
                self.give(event, uri)
            elif event.type == CLIENT_MESSAGE:
                yield int(event.longs[5]), int(event.longs[8])


def drop(title: str, path: Path) -> None:
    source = Source()
    uri = f"{path.resolve().as_uri()}\r\n".encode()
    window = source.target(title)
    x, y = source.middle(window)
    copy = source.atom("XdndActionCopy").value
    status, finished = source.atom("XdndStatus").value, source.atom("XdndFinished").value
    source.tell(window, "XdndEnter", 5 << 24, source.atom("text/uri-list").value, 0, 0)
    deadline = time.monotonic() + LIMIT_S
    accepted = 0  # moves the window has accepted, in a row
    while time.monotonic() < deadline:
        if accepted < STEADY:
            # A hand is never quite still, and the page answers one move at the next.
            x += 1 if accepted % 2 else -1
            source.tell(window, "XdndPosition", 0, x << 16 | y, 0, copy)
        time.sleep(0.05)
        for kind, datum in source.messages(uri):
            if kind == status and accepted < STEADY:
                accepted = accepted + 1 if datum & 1 else 0
                if accepted == STEADY:
                    source.tell(window, "XdndDrop", 0, 0, 0, 0)
            elif kind == finished:
                sys.exit(0 if datum & 1 else "the window refused the drop")
    sys.exit(
        "the drop was not finished" if accepted == STEADY else "the window never accepted the file"
    )


if __name__ == "__main__":
    drop(sys.argv[1], Path(sys.argv[2]))
