"""``Overlap``: callers meet in a section that should be serialised (P22, #247).

Each caller that enters waits, up to ``limit_s``, for another caller to enter after it,
instead of sleeping a fixed time to widen the race window. When nothing serialises the
section, the callers release each other as they arrive and are inside together, so a
missing lock shows every time. When a lock serialises it, no one else can enter while a
caller waits, and each goes on after ``limit_s``: the cost of the old fixed sleep, as a
bound rather than a guess.
"""

import threading


class Overlap:
    def __init__(self, limit_s: float = 0.2) -> None:
        self.limit_s = limit_s
        self._changed = threading.Condition()
        self._entered = 0
        self.overlapped = False

    def enter(self) -> None:
        """Called inside the section by each caller."""
        with self._changed:
            self._entered += 1
            mine = self._entered
            self._changed.notify_all()
            if self._changed.wait_for(lambda: self._entered > mine, timeout=self.limit_s):
                self.overlapped = True
