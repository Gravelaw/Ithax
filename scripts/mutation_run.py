"""One part of the weekly mutation run (#249, #769), bounded in time and in memory.

``.github/workflows/mutation.yml`` starts one job per entry of ``PARTS``, and each runs this
script. mutmut numbers the changes it makes to a function from 1 and accepts name patterns, so
a part is the changes whose number ends in one of the part's digits. Each change is in exactly
one part, new ones too, and no list of the changes is needed before the jobs start.

What bounds a part:

- **Time.** After ``--minutes`` mutmut gets SIGINT, on which it stops its workers and keeps its
  results, and SIGKILL ``GRACE_S`` later. A cancelled job (SIGINT, then SIGTERM) stops it the
  same way, but sooner. The changes not tried stay "not checked". mutmut tries the changes with
  the fastest tests first.
- **Memory of a process.** Every process of the run has a data limit (``RLIMIT_DATA``) of
  ``PROCESS_GIB``, given by the kernel and inherited, so a change whose tests build an endless
  list gets a ``MemoryError``, which fails the test: it is killed. mutmut itself limits only a
  change's time. The tests run once without a change under the same limit, and the run stops
  there if one needs more.
- **Memory of the step.** With ``--cgroup``, the run is put into a control group (version 2)
  of ``STEP_GIB`` with no swap. Past it the kernel kills a process in the group, never the
  runner; mutmut goes on and the change reads "segfault", mutmut's word for SIGKILL.

``mutation-run.json`` holds how it ended, for ``scripts/mutation_report.py``. The exit status is
0 when mutmut finished or was cut at the limit, else mutmut's own.

Usage: ``python scripts/mutation_run.py --part <n> --minutes <n> [--cgroup <folder>]
[--output mutation-run.json] [--mutmut <command>]``.
"""

import argparse
import json
import os
import resource
import shlex
import signal
import subprocess
import sys
import time
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path
from typing import Self

#: The last digits of the changes each part tries. The first part is the largest, a third more
#: changes than the last, since a function with few changes has a 1 and no 9 or 10.
PARTS = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0")
#: Changes tried at once: a hosted runner has 4 processors and 16 GiB.
WORKERS = 4
#: Data, not resident memory: a healthy run held 3.6 GiB, of which 2.0 GiB was in memory.
PROCESS_GIB = 5
STEP_GIB = 13
#: How long mutmut may take to stop once it was told to.
GRACE_S = 300.0
#: The same once the job is cancelled, which leaves this process 10 s in all.
CANCEL_GRACE_S = 5.0
#: How often a run looks whether it was asked to stop.
POLL_S = 0.5
#: As root: make the group ``$1`` with ``$2`` bytes and no swap, and move the process ``$3`` in.
MAKE_GROUP = (
    'set -e; mkdir -p "$1"; echo "$2" > "$1/memory.max"; '
    'echo 0 > "$1/memory.swap.max"; echo "$3" > "$1/cgroup.procs"'
)


def patterns(part: int) -> list[str]:
    """What ``mutmut run`` is given to try the changes of ``part``, counted from 1."""
    return [f"*__mutmut_*{digit}" for digit in PARTS[part - 1]]


def part_of(name: str) -> int:
    """The part, counted from 1, that tries the change ``name``."""
    return next(i for i, digits in enumerate(PARTS, start=1) if name[-1] in digits)


def limit_step(group: Path, *, become_root: Sequence[str] = ("sudo", "-n")) -> bool:
    """Put this process, and so all it starts, into ``group``; whether that worked."""
    size = str(STEP_GIB * 1024**3)
    arguments = ["sh", "-c", MAKE_GROUP, "sh", str(group), size, str(os.getpid())]
    try:
        done = subprocess.run(
            [*become_root, *arguments], capture_output=True, text=True, timeout=30, check=False
        )
        problem = done.stderr.strip() if done.returncode else ""
    except (OSError, subprocess.TimeoutExpired) as failure:
        problem = str(failure)
    if problem:
        print(f"::warning::the step has no memory limit, only its processes: {problem}")
    return not problem


def group_memory(group: Path) -> dict[str, int]:
    """The most memory the group held, and how many of its processes the kernel killed."""
    found: dict[str, int] = {}
    with suppress(OSError, ValueError):
        found["peak_bytes"] = int((group / "memory.peak").read_text())
    with suppress(OSError, ValueError, KeyError):
        events = dict(line.split() for line in (group / "memory.events").read_text().splitlines())
        found["killed"] = int(events["oom_kill"])
    return found


class Stops:
    """Remembers a SIGINT or SIGTERM to this process, from entry to exit, and any more of them.

    A cancelled job sends SIGINT, SIGTERM 7.5 s later and SIGKILL 2.5 s after that, so the
    second one must not end this process before it has written its record."""

    def __init__(self) -> None:
        self.asked = False

    def __enter__(self) -> Self:
        self._earlier = {
            number: signal.signal(number, self._remember)
            for number in (signal.SIGINT, signal.SIGTERM)
        }
        return self

    def _remember(self, *_: object) -> None:
        self.asked = True

    def __exit__(self, *_: object) -> None:
        for number, handler in self._earlier.items():
            signal.signal(number, handler)


def run(
    command: Sequence[str],
    *,
    seconds: float,
    grace: float = GRACE_S,
    data_bytes: int,
    stops: Stops,
) -> tuple[int, str]:
    """Run ``command`` within its limits: its exit status, and how it ended.

    That is ``finished``, ``limit`` (its time was up) or ``cancelled`` (``stops`` was asked).
    Nothing the command started in its own process group outlives this call."""

    def limited() -> None:
        resource.setrlimit(resource.RLIMIT_DATA, (data_bytes, data_bytes))

    ended = "finished"
    end = time.monotonic() + seconds
    # Its own session, so that a stop reaches it once, from here.
    child = subprocess.Popen(command, preexec_fn=limited, start_new_session=True)
    try:
        while True:  # bound: `end`, which moves only as `ended` leaves finished, then limit
            with suppress(subprocess.TimeoutExpired):
                return child.wait(timeout=min(POLL_S, max(0, end - time.monotonic()))), ended
            if stops.asked and ended != "cancelled":
                if ended == "finished":
                    child.send_signal(signal.SIGINT)
                ended, end = "cancelled", time.monotonic() + min(grace, CANCEL_GRACE_S)
            elif time.monotonic() >= end:
                if ended != "finished":
                    child.kill()
                    return child.wait(), ended  # ends: SIGKILL cannot be ignored
                child.send_signal(signal.SIGINT)
                ended, end = "limit", time.monotonic() + grace
    finally:
        with suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGKILL)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--part", type=int, required=True, choices=range(1, len(PARTS) + 1))
    parser.add_argument("--minutes", type=float, required=True)
    parser.add_argument("--cgroup", type=Path, help="the control group to make for the run")
    parser.add_argument("--output", type=Path, default=Path("mutation-run.json"))
    parser.add_argument("--mutmut", default="mutmut", help="the command that runs mutmut")
    args = parser.parse_args(argv)
    command = [*shlex.split(args.mutmut), "run", "--max-children", str(WORKERS)]
    with Stops() as stops:
        bounded = args.cgroup is not None and limit_step(args.cgroup)
        start = time.monotonic()
        status, ended = run(
            [*command, *patterns(args.part)],
            seconds=args.minutes * 60,
            data_bytes=PROCESS_GIB * 1024**3,
            stops=stops,
        )
        outcome = {"status": status, "ended": ended, "seconds": round(time.monotonic() - start)}
        memory = group_memory(args.cgroup) if bounded else {}
        args.output.write_text(json.dumps(outcome | memory) + "\n", encoding="utf-8")
    print(f"mutmut, part {args.part}: {outcome | memory}")
    if ended != "finished":
        return 0
    return 128 - status if status < 0 else status


if __name__ == "__main__":
    sys.exit(main())
