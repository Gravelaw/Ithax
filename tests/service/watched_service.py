"""``python tests/service/watched_service.py [service options]``: the service of ``python -m
ithax.service``, which writes a line to the file ``ITHAX_TEST_DECODERS`` names for each
third-party decoder this process loads, with the function of Ithax that asked for it (#561).

Everything happens in the ``__main__`` block, so a run's worker, started with ``spawn``, does
nothing here but import, and a decode worker (``python -I -m``) never comes here.
"""

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

DECODERS = {"openpyxl", "lxml", "defusedxml", "pandas", "pysd", "pyarrow.parquet"}
DECODERS |= {f"pyarrow.{name}" for name in ("dataset", "csv", "json", "feather", "orc")}
VARIABLE = "ITHAX_TEST_DECODERS"


class Watch:
    """A finder that finds nothing and writes down who asks for a decoder first."""

    @staticmethod
    def find_spec(
        name: str, _path: Sequence[str] | None, _target: ModuleType | None = None
    ) -> None:
        if name not in DECODERS:
            return
        frame = sys._getframe(1)
        while frame.f_back and not frame.f_globals.get("__name__", "").startswith("ithax."):
            frame = frame.f_back
        with Path(os.environ[VARIABLE]).open("a", encoding="utf-8") as log:
            log.write(f"{name} {frame.f_globals.get('__name__')}.{frame.f_code.co_name}\n")


if __name__ == "__main__":
    sys.meta_path.insert(0, Watch)
    from ithax.service import main as service_main

    raise SystemExit(service_main.main(sys.argv[1:]))
