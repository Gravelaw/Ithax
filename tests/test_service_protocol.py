"""The MCP server and the launcher reach the service through ``ithax.service_protocol``
alone (retrospective P16; #245): importing them loads none of the service, the run manager
or the engines, which ``ithax.service.main`` used to bring in (72 of 97 modules, W7)."""

import subprocess
import sys

import ithax.service.config
import ithax.service.discovery
import ithax.service.main
import ithax.service.paths
import ithax.service_protocol as protocol

CLIENTS = ("ithax.mcp.client", "ithax.mcp.server", "ithax.launcher.launch")
NOT_LOADED = ("ithax.service.", "ithax.runs", "ithax.engines")


def test_the_clients_import_without_the_service() -> None:
    code = (
        "import sys\n"
        + "".join(f"import {name}\n" for name in CLIENTS)
        + "print('\\n'.join(m for m in sys.modules if m.startswith('ithax')))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    loaded = done.stdout.split()
    assert [name for name in loaded if name.startswith(NOT_LOADED)] == []


def test_the_service_modules_re_export_the_protocol_names() -> None:
    assert ithax.service.main.LOCAL_ADDRESS == protocol.LOCAL_ADDRESS == "127.0.0.1"
    assert ithax.service.main.STARTUP_WAIT_S is protocol.STARTUP_WAIT_S
    assert ithax.service.paths.canonical is protocol.canonical
    assert ithax.service.discovery.read_service_file is protocol.read_service_file
    assert ithax.service.config.default_config_dir is protocol.default_config_dir
