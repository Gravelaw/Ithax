"""A stand-in for ``ssh`` in the remote target's tests (M22, #433): it drops the options up
to ``--``, takes the destination and the remote command, and runs the command with
``sh -c`` on this machine, with ``remote_site/`` and this folder first on ``PYTHONPATH`` so
that the "host" knows the test adapters (``remote_site/sitecustomize.py``).

Some destinations stand for a host that fails: ``unreachable`` (every command, status 255
as ``ssh`` gives), ``dropping`` (``run`` only), ``nosend`` (``send`` fails), ``garbled``
(``check`` answers with text that is not JSON), ``silent`` (``check`` never answers),
``stuck`` (``run`` fails as ``dropping``, and ``remove`` never answers), ``badsend``
(``send`` writes an archive without ``engine/``), ``deaf`` (``run`` never reads its input),
``badissue`` (``run`` answers with an issue line whose code is empty, status 4),
``slowsend`` (``send`` stalls), ``chatty`` (``check`` and ``send`` answer with 2 MiB),
``deafstuck`` (``run`` as ``deaf``, ``remove`` as ``stuck``) and ``slowremove`` (``remove``
never answers while ``ITHAX_TEST_REMOVE_STALLS`` is set). A ``remove``
of ``stuck`` or ``deafstuck`` also leaves a process outside its group holding its
output open, as an orphan would, named by ``ITHAX_TEST_HOLDER``.

The host side runs in a session of its own, as it would on another machine: killing this
stand-in does not kill it; it ends on the end of its input. When ``ITHAX_TEST_PROXY`` is
set, the stand-in first starts a child in its own group that ignores the end of its input
and holds standard error, as a ProxyCommand does, named by that variable; it ends the child
when it ends by itself, as ``ssh`` does, so only a kill of the whole group can leave it.
"""

import io
import json
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(arguments: list[str]) -> int:
    tag = os.environ.get("ITHAX_TEST_PROXY")
    proxy = None if tag is None else _proxy(tag)
    try:
        return _act(arguments)
    finally:
        if proxy is not None:
            proxy.kill()
            proxy.wait(5)


def _proxy(tag: str) -> subprocess.Popen[bytes]:
    """A child of this group that outlives the end of its input, as ``nc`` does."""
    sleeper = "import signal, time; signal.signal(signal.SIGHUP, signal.SIG_IGN); time.sleep(60)"
    return subprocess.Popen(
        [sys.executable, "-c", sleeper, tag], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL
    )


def _act(arguments: list[str]) -> int:
    cut = arguments.index("--")
    destination, command = arguments[cut + 1], arguments[cut + 2]
    words = command.split()
    action = words[3] if len(words) > 3 else ""
    if destination == "slowsend" and action == "send":
        time.sleep(60)  # sleep: a download that stalls, until it is killed
        return 0
    if destination in ("deaf", "deafstuck") and action == "run":
        time.sleep(60)  # sleep: a host that never reads its input, until it is killed
        return 0
    stalls = os.environ.get("ITHAX_TEST_REMOVE_STALLS")
    if stalls and destination == "slowremove" and action == "remove":
        time.sleep(60)  # sleep: a removal that stalls, until it is killed
        return 0
    if destination in ("stuck", "deafstuck") and action == "remove":
        holder = "import time; time.sleep(10)"
        name = os.environ.get("ITHAX_TEST_HOLDER", "ithax-test-pipe-holder")
        subprocess.Popen([sys.executable, "-c", holder, name], start_new_session=True)
        time.sleep(30)  # sleep: a host that never answers, until the caller's timeout
        return 0
    if destination == "unreachable" or (destination in ("dropping", "stuck") and action == "run"):
        print(f"ssh: connect to host {destination} port 22: Connection refused", file=sys.stderr)
        return 255
    if destination == "badissue" and action == "run":
        issue = {"code": "", "component": None, "path": "", "message": "m", "hint": "h"}
        print(json.dumps({"type": "issue", "issue": issue}))
        print("what the host's worker said", file=sys.stderr)
        return 4
    if destination == "badsend" and action == "send":
        # The real send runs (and removes the host's folder, as a host does); what reaches
        # this side is replaced by an archive without engine/.
        subprocess.run(["sh", "-c", command], env=_environment(), capture_output=True, check=False)
        archive = io.BytesIO()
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
    if destination == "chatty" and action in ("check", "send"):
        sys.stdout.buffer.write(b"x" * 2**21)
        return 0
    if destination == "silent" and action == "check":
        time.sleep(30)  # sleep: a host that never answers, until the caller's timeout
        return 0
    host = subprocess.Popen(["sh", "-c", command], env=_environment(), start_new_session=True)
    return host.wait()


def _environment() -> dict[str, str]:
    """This process's environment, with the test adapters' folders first on PYTHONPATH."""
    environment = dict(os.environ)
    paths = [str(HERE / "remote_site"), str(HERE), environment.get("PYTHONPATH", "")]
    environment["PYTHONPATH"] = os.pathsep.join(path for path in paths if path)
    return environment


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
