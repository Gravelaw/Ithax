"""``python tests/service/decoding_service.py [service options]``: the service of
``python -m ithax.service``, whose decode child never answers once the file
``<ITHAX_TEST_CHILD_MARKER>.hang`` exists (#638); before that it is the real one. The hanging
child is a shell script with a process of its own; it writes both ids to the file
``ITHAX_TEST_CHILD_MARKER`` names. It asks for no parent-death signal, as no child does on
macOS, so only the service's own stop can end it.

Everything happens in the ``__main__`` block, so a run's worker, started with ``spawn``, does
nothing here but import.
"""

import os
import sys
from pathlib import Path

MARKER_VARIABLE = "ITHAX_TEST_CHILD_MARKER"

if __name__ == "__main__":
    from ithax.service import main as service_main

    marker = Path(os.environ[MARKER_VARIABLE])
    script = marker.with_suffix(".sh")
    lines = [
        "#!/bin/sh",
        f'[ -e "{marker}.hang" ] || exec "{sys.executable}" "$@"',
        "sleep 120 &",
        f'echo "$$ $!" > "{marker}.new"',
        f'mv "{marker}.new" "{marker}"',  # whole at once
        "wait",
    ]
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    script.chmod(0o755)
    sys.executable = str(script)
    raise SystemExit(service_main.main(sys.argv[1:]))
