"""``python tests/service/gated_service.py [service options]``: the service of
``python -m ithax.service`` with the test adapters ``gated`` and ``stubborn``
(``run_adapters.py``) installed beside the product's adapters, so a test can hold a run of a
real service process unfinished for as long as it needs (AKS-112).

With ``ITHAX_TEST_STOP_RAISES`` set to ``before`` or ``after``, stopping the runs as the
service stops raises before it interrupts them or once it has stopped them, and with
``ITHAX_TEST_START_RAISES`` set, starting them raises, so a test can see what an exception
during cleanup or a failed start leaves (#246). ``stop_points.py`` reads two more variables,
which make the process signal itself at a named point of its start or stop (#703).

The run's worker is started with ``spawn``, which imports this file again as the worker's
main module; the guard keeps the service from starting there, and the worker finds
``service.run_adapters`` on the ``sys.path`` it inherits.
"""

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ithax.engines.registry import Discovery, installed_adapters
    from ithax.service import app
    from ithax.service.main import main
    from ithax.service.run_service import RunService
    from service import stop_points
    from service.run_adapters import GatedAdapter, StubbornGatedAdapter

    adapters = {
        **installed_adapters(),
        "gated": GatedAdapter(),
        "stubborn": StubbornGatedAdapter(),
    }
    raises = os.environ.get("ITHAX_TEST_STOP_RAISES")
    if raises:
        stop = RunService.stop

        def stop_and_raise(self: RunService, timeout_s: float = 30.0) -> None:
            if raises == "after":
                stop(self, timeout_s)
            raise RuntimeError("cleanup detail 6174")

        RunService.stop = stop_and_raise  # type: ignore[method-assign]
    if os.environ.get("ITHAX_TEST_START_RAISES"):

        def refuse_to_start(self: RunService) -> None:
            raise RuntimeError("start detail 1729")

        RunService.start = refuse_to_start  # type: ignore[method-assign]
    stop_points.install()
    # Replace the name create_app calls (a module attribute, so not a typed assignment).
    vars(app)["installed"] = lambda: Discovery(adapters, ())
    raise SystemExit(main(sys.argv[1:]))
