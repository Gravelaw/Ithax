"""A pytest plugin (#748), loaded with ``xdist_routes``: under ``--cov``, the Python processes a
test marked ``measures_children`` starts are measured too.

A run's worker, a search's driver and the readers of outside files run only in processes of
their own, which the coverage of the test process does not see. coverage starts itself in a
process that has ``COVERAGE_PROCESS_START`` in its environment, with the settings of
``child_coverage.toml``, and pytest-cov combines what it wrote, beside this process's data, when the
session ends. A process that is killed writes nothing, or a file that is left out with a warning;
the resource tracker of ``multiprocessing`` ends last and leaves an empty file, which the next
session removes.

The mark is on the tests that need it, not on all: measured in every process a test starts
(coverage's ``patch = ["subprocess"]``), the ``service`` shard took a third longer.
"""

import os
from pathlib import Path

import coverage
import pytest

CONFIG = Path(__file__).resolve().with_suffix(".toml")


@pytest.fixture(autouse=True)
def children_are_measured(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    measuring = coverage.Coverage.current()
    if measuring is None or request.node.get_closest_marker("measures_children") is None:
        return
    data_file = measuring.get_option("run:data_file")
    assert isinstance(data_file, str)
    monkeypatch.setenv("COVERAGE_PROCESS_START", str(CONFIG))
    # Whole: a child may start in another folder.
    monkeypatch.setenv("COVERAGE_FILE", os.path.abspath(data_file))
