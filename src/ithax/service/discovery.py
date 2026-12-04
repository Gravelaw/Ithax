"""The discovery file and the one-service-per-user probe (spec 3 "Service rules").

The service writes ``service.json`` ``{port, token, pid, started}`` with mode 0600 in its
configuration folder; the interface, the MCP server and scripts read it. A second start
reads the file and probes ``GET /v1/system`` with its token; if that answers 200 the
second start exits, otherwise it overwrites the file.

The file is written to a temporary file in the same folder, created with mode 0600, and
renamed over the old one, so a reader never sees half a file. On Windows the mode bits
cannot express 0600 (``os.chmod`` sets only the read-only flag); the per-user
configuration folder keeps the file private there.

The discovery file and its probe live in ``ithax.service_protocol`` (#245, P16), which the MCP
server and the launcher import without the service; this module re-exports them.
"""

from __future__ import annotations

from ithax.service_protocol import (
    PROBE_TIMEOUT_S,
    SERVICE_FILE,
    ServiceInfo,
    probe,
    read_service_file,
    remove_service_file,
    write_service_file,
)

__all__ = [
    "PROBE_TIMEOUT_S",
    "SERVICE_FILE",
    "ServiceInfo",
    "probe",
    "read_service_file",
    "remove_service_file",
    "write_service_file",
]
