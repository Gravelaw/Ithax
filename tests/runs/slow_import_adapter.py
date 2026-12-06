"""A dummy adapter whose module takes 1 s to import (#459): a worker started with it is
still importing the adapter, in multiprocessing's start-up, for that second, so a signal
sent at once reaches it before ``child_main`` runs."""

import time

from dummy_adapters import DummyAdapter

time.sleep(1.0)  # sleep: the import a signal must land in, not a wait


class SlowImportAdapter(DummyAdapter):
    """The dummy adapter, from a module that is slow to import."""
