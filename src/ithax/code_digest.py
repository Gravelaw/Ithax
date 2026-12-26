"""The digest of Ithax's own code (#1019).

Every build between two releases calls itself by the same version, so the version alone does not
say that two results came from the same code. A run's manifest records this digest, a chain
reuses a run only when it is the same, and a remote host must give the same one.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

__all__ = ["code_sha256"]


#: Ithax's package, and the driver beside it that builds and solves the SCIP programs. It is read
#: here as files and never imported (its licence differs, ``ithax_scip_driver/LICENSE``).
_ITHAX = Path(__file__).parent
PACKAGES = (_ITHAX, _ITHAX.parent / "ithax_scip_driver")


def code_sha256(*packages: Path) -> str:
    """The SHA-256 of every Python file in ``packages`` (``PACKAGES`` when none is given), by its
    package and path, in lower-case hexadecimal.

    Line ends count as one line feed, so a checkout on Windows and one on Linux agree. It takes
    about 20 ms and is worked out at each call, since a run's worker starts from the files as
    they are at that moment. A link to nothing, as an editor leaves beside a file it has open,
    is no code.
    """
    found = hashlib.sha256()
    named = {
        f"{index}/{path.relative_to(package).as_posix()}": path
        for index, package in enumerate(packages or PACKAGES)
        for path in package.rglob("*.py")
        if path.is_file()
    }
    for name in sorted(named):
        code = named[name].read_bytes().replace(b"\r\n", b"\n")
        found.update(f"{name}\n{len(code)}\n".encode())
        found.update(code)
    return found.hexdigest()
