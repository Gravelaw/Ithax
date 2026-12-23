"""An adapter whose module hangs, or ends the process, while a worker imports it (#565).

What it does is read from ``ITHAX_TEST_IMPORT`` (``hang`` or ``die``), which a test sets after
its own import of the module, so only the worker's import is hit. ``ON_IMPORT`` is a file the
import creates first, so a test knows the worker has reached it.
"""

import os
import time
from pathlib import Path

from dummy_adapters import DummyAdapter

ON_IMPORT = "ITHAX_TEST_IMPORT_RECORD"

if os.environ.get("ITHAX_TEST_IMPORT") is not None:
    Path(os.environ[ON_IMPORT]).touch()
if os.environ.get("ITHAX_TEST_IMPORT") == "hang":
    time.sleep(60)  # sleep: simulated import that hangs until its process is stopped
if os.environ.get("ITHAX_TEST_IMPORT") == "die":
    os._exit(9)


class StuckImportAdapter(DummyAdapter):
    """A ``DummyAdapter`` of this module."""
