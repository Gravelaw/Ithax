"""The one place a process is read from ``/proc``, and so the one place that takes a process
as ended because it cannot be read (third review of #686; ``tests/test_conventions.py``).

Only "no such file" (``ENOENT``) and "no such process" (``ESRCH``) mean that. Any other error,
such as no descriptor left (``EMFILE``), says nothing of the process: whoever stops processes
is told that the reading is not whole, and never takes an unread process as gone.

``peer_users`` reads who is at the other end of a connection (#832).
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path
from typing import NamedTuple

__all__ = ["PROC", "Process", "in_wsl", "peer_users", "read_process", "read_processes"]

PROC = Path("/proc")

#: The state of an open connection in the kernel's tables.
_ESTABLISHED = "01"


class Process(NamedTuple):
    """One process of ``/proc``: its id, state (``Z``: a zombie), parent and group."""

    pid: int
    state: str
    parent: int
    group: int


def read_process(proc: Path, pid: int | str, name: str) -> str | None:
    """The file ``name`` of process ``pid``; ``None`` when the process has ended. Any other
    failure to read it raises ``OSError``."""
    try:
        return (proc / str(pid) / name).read_text(encoding="ascii", errors="replace")
    except (FileNotFoundError, ProcessLookupError):
        return None


def read_processes(proc: Path = PROC) -> tuple[list[Process], bool]:
    """The processes in ``proc``, and whether that is all of them: ``False`` when ``proc``
    cannot be listed, or a process that has not ended cannot be read."""
    try:
        names = [entry.name for entry in proc.iterdir() if entry.name.isdigit()]
    except OSError:
        return [], False
    found: list[Process] = []
    whole = True
    for name in names:
        try:
            stat = read_process(proc, name, "stat")
        except OSError:
            whole = False
            continue
        if stat is not None:
            # "pid (comm) state ppid pgrp ...": comm may hold spaces and parentheses.
            state, parent, group = stat[stat.rindex(")") + 2 :].split()[:3]
            found.append(Process(int(name), state, int(parent), int(group)))
    return found, whole


def _end(host: str, port: int) -> set[str]:
    """One end of an IPv4 connection as the kernel's tables write it: the address as a
    number of this machine, alone and as an IPv6 address holds it."""
    address = f"{int.from_bytes(socket.inet_aton(host), sys.byteorder):08X}"
    mapped = f"{socket.htonl(0xFFFF):08X}"
    return {f"{address}:{port:04X}", f"{'0' * 16}{mapped}{address}:{port:04X}"}


def _rows(proc: Path) -> list[tuple[str, str, str, int]]:
    """The connections of the kernel's tables: the near end, the far end, the state, the user."""
    rows = []
    for name in ("tcp", "tcp6"):
        table = proc / "net" / name
        if name == "tcp6" and not table.exists():  # a machine without IPv6
            continue
        for line in table.read_text(encoding="ascii").splitlines()[1:]:
            _, local, remote, state, *rest = line.split()
            rows.append((local, remote, state, int(rest[3])))
    return rows


def peer_users(
    client: tuple[str, int], server: tuple[str, int], proc: Path = PROC
) -> set[int] | None:
    """The users whose process holds the client's end of the open connection from ``client`` to
    ``server``: one, or none once it is closed. ``None`` when the tables hold the server's end,
    open, and no line of the client's in any state: that end is not on this system.
    ``OSError`` when the kernel does not say."""
    near, far = _end(*client), _end(*server)
    users: set[int] = set()
    here = False
    for _ in range(2):  # the kernel gives a table in pieces, and a line can be missed between two
        rows = _rows(proc)
        mine = [(state, user) for a, b, state, user in rows if a in near and b in far]
        # A socket its process has let go of is listed as root's, and is not open.
        users |= {user for state, user in mine if state == _ESTABLISHED}
        served = any(a in far and b in near and state == _ESTABLISHED for a, b, state, _ in rows)
        here = here or bool(mine) or not served
    return users if here else None


def in_wsl(proc: Path = PROC, interfaces: Path = Path("/sys/class/net")) -> bool:
    """Whether this Linux is one of WSL: its kernel says so, or, where the kernel is one of the
    user's own, it has the interface by which WSL mirrors the loopback of Windows."""
    try:
        release = (proc / "sys/kernel/osrelease").read_text(encoding="ascii", errors="replace")
    except OSError:
        release = ""
    return "microsoft" in release.lower() or (interfaces / "loopback0").exists()
