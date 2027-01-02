"""The one-time codes by which a page that a browser opens gets the
token (spec 3 "Service rules", Token; #832); the routes are ``ithax.service.pages``.

Every user of a computer can read the address that a browser was started with, so that
address holds no token. The launcher, which has the token from ``service.json``, asks for a
code and opens the page with it, and the page gives the code back for the token. A code
counts once, and for ``CODE_LIFE_S`` at most.

Whoever reads the code first could still give it back before the page does. So on Linux,
where the address can be read, the code is taken only from a process of the user that the
service runs as, or of root, who can read ``service.json`` too: the kernel names the owner of
the connection's other end in ``/proc/net/tcp``. Another user's request is refused, logged
(once a minute at most), and leaves the code for the page. On Windows a user cannot read the
command line of another user's process. Anywhere, a code taken first by someone else is one
the page cannot use, and it says so, and how to open the page without a code.

A WSL that shares the network of Windows ("mirrored") has no line for a browser of Windows,
only for the service's end, so there a connection with no client's end at all counts too. One
of this system's own users always has such a line, in whatever state.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable

__all__ = ["CODE_LIFE_S", "LOG_EVERY_S", "MAX_CODES", "PageCodes"]

#: How long a code counts (proposed): a browser's first start on a slow machine.
CODE_LIFE_S = 120.0
#: The most codes kept at once; a further one takes the place of the oldest.
MAX_CODES = 16
#: How often a refused request is logged at most: another user could fill the log with them.
LOG_EVERY_S = 60.0


class PageCodes:
    """The codes given out and not yet taken. Safe to use from several threads."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._ends: dict[str, float] = {}
        self._logged: float | None = None

    def new(self) -> str:
        """A code that counts from now: 32 random bytes, base64url. A secret, as the token is."""
        code = secrets.token_urlsafe(32)
        with self._lock:
            while len(self._ends) >= MAX_CODES:  # bound: one turn a code
                del self._ends[next(iter(self._ends))]
            self._ends[code] = self._clock() + CODE_LIFE_S
        return code

    def take(self, code: str) -> bool:
        """Whether ``code`` counts; it does not from now on."""
        with self._lock:
            end = self._ends.pop(code, None)
        return end is not None and self._clock() < end

    def may_log(self) -> bool:
        """Whether a refused request is logged now: the first in ``LOG_EVERY_S``."""
        with self._lock:
            now = self._clock()
            if self._logged is not None and now - self._logged < LOG_EVERY_S:
                return False
            self._logged = now
            return True
