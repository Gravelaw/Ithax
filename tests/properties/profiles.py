"""Hypothesis profiles for the property tests (docs/retrospective/proposed-agent-setup.md,
P6; #99), loaded by ``conftest.py`` before any test module is imported.

- ``ci``, used when ``CI`` is set (GitHub Actions sets it): derandomized, so a failure is
  reproducible from the log, and with no deadline, so a slow runner does not fail a test.
- ``thorough``: 2,000 examples per test, for a long run by hand
  (``HYPOTHESIS_PROFILE=thorough``).
- ``nightly``: 20,000 examples per test, for the scheduled fuzz run
  (``.github/workflows/fuzz.yml``; #248), each failure printed with the
  ``@reproduce_failure`` line that replays it.
- otherwise ``local``: Hypothesis's default, 100 random examples per test, but with no
  deadline, so `scripts/check.sh` run by hand on a loaded machine does not fail a test on
  time alone (M21 stabilisation).

A test that sets its own example count does so only through ``examples``: a literal
``@settings(max_examples=...)`` would override the long profiles too, and the nightly run
would try that test no more than a PR run does (review of PR #331).
``tests/test_conventions.py`` fails on any other ``max_examples=`` in ``tests/properties``.
"""

import os

from hypothesis import settings

#: The profiles that run the tests at length; a test's own count gives way to theirs.
LONG_PROFILES = ("thorough", "nightly")

settings.register_profile("ci", derandomize=True, deadline=None)
settings.register_profile("local", deadline=None)
settings.register_profile("thorough", max_examples=2000, deadline=None)
settings.register_profile("nightly", max_examples=20_000, deadline=None, print_blob=True)

#: The profile in use: ``HYPOTHESIS_PROFILE`` when set, else ``ci`` under CI, else ``local``.
PROFILE = os.environ.get("HYPOTHESIS_PROFILE") or ("ci" if os.environ.get("CI") else "local")
settings.load_profile(PROFILE)


def examples(count: int, *, at_most: int | None = None) -> int:
    """A test's own example count: ``count`` in a short profile, and at least the profile's
    count in a long one, but no more than ``at_most``, for a test whose examples are slow
    (the first nightly run, #340: 20,000 licence listings at 0.12 s each passed the 10-minute
    limit for one test)."""
    if PROFILE in LONG_PROFILES:
        longer = max(count, settings.get_profile(PROFILE).max_examples)
        return longer if at_most is None else max(count, min(longer, at_most))
    return count
