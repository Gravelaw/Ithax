"""How far the build has got, for the benchmark harness (AKS-100).

Spec 2 "Benchmark definitions": a case runs when its milestone (its latest row's) is at or
before ``LAST_CLOSED``, or is one of the ``ACTIVE`` milestones; any other case is skipped.
M18, M19 and M20 run at the same time (owner instruction of 2026-12-04), so one "current"
milestone no longer describes the build
(docs/decisions/2026-12-04-benchmark-milestones.md). Move a milestone from ``ACTIVE`` to
``LAST_CLOSED`` when it closes, and add the next one to ``ACTIVE`` when it starts.
"""

import pytest

LAST_CLOSED = "M20"
# M19 and M20 closed on 2026-12-05. M21, M22 and M23 run at the same time
# (docs/decisions/2026-12-06-parallel-m21-m22-m23.md); M23's spec 5 cases are active,
# M24's from its first case (#781), and "M21" those of M21a (#820).
ACTIVE: frozenset[str] = frozenset({"M21", "M23", "M24"})


@pytest.fixture
def build_progress() -> tuple[str, frozenset[str]]:
    """The last closed milestone and the active ones, ``LAST_CLOSED`` and ``ACTIVE``."""
    return LAST_CLOSED, ACTIVE
