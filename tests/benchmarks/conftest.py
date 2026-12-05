"""How far the build has got, for the benchmark harness (AKS-100).

Spec 2 "Benchmark definitions": a case runs when its milestone (its latest row's) is at or
before ``LAST_CLOSED``, or is one of the ``ACTIVE`` milestones; any other case is skipped.
M18, M19 and M20 run at the same time (owner instruction of 2026-12-04), so one "current"
milestone no longer describes the build
(docs/decisions/2026-12-04-benchmark-milestones.md). Move a milestone from ``ACTIVE`` to
``LAST_CLOSED`` when it closes, and add the next one to ``ACTIVE`` when it starts.
"""

import pytest

LAST_CLOSED = "M18"
# M20 closed on 2026-12-05 but stays here while M19 is open: LAST_CLOSED cannot pass M19
# without running M19's cases early, and leaving M20 out would skip its seven cases. The
# M19 close moves LAST_CLOSED to "M20" and empties ACTIVE.
ACTIVE = frozenset({"M19", "M20"})


@pytest.fixture
def build_progress() -> tuple[str, frozenset[str]]:
    """The last closed milestone and the active ones, ``LAST_CLOSED`` and ``ACTIVE``."""
    return LAST_CLOSED, ACTIVE
