"""Which tests a system leaves out, and why (#833): CI's ``windows`` job runs the unit and
service shards on native Windows."""

import os

import pytest


def posix_only(reason: str) -> pytest.MarkDecorator:
    """Leaves a test out on Windows: what it checks, or checks with, is not there."""
    return pytest.mark.skipif(os.name == "nt", reason=reason)
