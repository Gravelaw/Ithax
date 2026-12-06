"""A stand-in for ``ssh`` in the remote target's tests (M22, #433): it drops the options up
to ``--``, takes the destination and the remote command, and runs the command with
``sh -c`` on this machine, with ``remote_site/`` and this folder first on ``PYTHONPATH`` so
that the "host" knows the test adapters (``remote_site/sitecustomize.py``).

Some destinations stand for a host that fails: ``unreachable`` (every command, status 255
as ``ssh`` gives), ``dropping`` (``run`` only), ``nosend`` (``send`` fails), ``garbled``
(``check`` answers with text that is not JSON), ``silent`` (``check`` never answers) and
``stuck`` (``run`` fails as ``dropping``, and ``remove`` never answers) ``badsend``
(``send`` writes an archive without ``engine/``) and ``deaf`` (``run`` never reads its input).
"""

import io
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(arguments: list[str]) -> int:
    cut = arguments.index("--")
    destination, command = arguments[cut + 1], arguments[cut + 2]
    words = command.split()
    action = words[3] if len(words) > 3 else ""
    if destination == "deaf" and action == "run":
        time.sleep(60)  # sleep: a host that never reads its input, until it is killed
        return 0
    if destination == "stuck" and action == "remove":
        time.sleep(30)  # sleep: a host that never answers, until the caller's timeout
        return 0
    if destination == "unreachable" or (destination in ("dropping", "stuck") and action == "run"):
        print(f"ssh: connect to host {destination} port 22: Connection refused", file=sys.stderr)
        return 255
    if destination == "badsend" and action == "send":
        archive = io.BytesIO()  # an archive, but without engine/
        with tarfile.open(fileobj=archive, mode="w:") as writing:
            member = tarfile.TarInfo("other.txt")
            writing.addfile(member, io.BytesIO(b""))
        sys.stdout.buffer.write(archive.getvalue())
        return 0
    if destination == "nosend" and action == "send":
        print("send failed", file=sys.stderr)
        return 1
    if destination == "garbled" and action == "check":
        print("Welcome to the host!")
        return 0
    if destination == "silent" and action == "check":
        time.sleep(30)  # sleep: a host that never answers, until the caller's timeout
        return 0
    environment = dict(os.environ)
    paths = [str(HERE / "remote_site"), str(HERE), environment.get("PYTHONPATH", "")]
    environment["PYTHONPATH"] = os.pathsep.join(path for path in paths if path)
    return subprocess.call(["sh", "-c", command], env=environment)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
