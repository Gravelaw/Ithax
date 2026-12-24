"""Loads the Hypothesis profile (``profiles.py``) before the property tests are imported, and,
in the fuzz run, keeps each test's current input for a worker that dies (``last_input.py``)."""

import os

import pytest

import properties.profiles  # noqa: F401
from properties.last_input import keeping


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if not os.environ.get("FUZZ_INPUTS"):
        return
    wrapped: set[int] = set()
    for item in items:
        handle = getattr(getattr(item, "obj", None), "hypothesis", None)
        if handle is not None and id(handle) not in wrapped:
            wrapped.add(id(handle))  # a parametrized test is several items of one function
            handle.inner_test = keeping(handle.inner_test)
