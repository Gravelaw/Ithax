"""What a client needs to find and reach the engine service, without importing it
(retrospective P16; #245): the address and start-up wait, the per-user folders, the
discovery file ``service.json`` and its probe, and ``canonical`` paths.

The MCP server and the launcher import only this module, not ``ithax.service``, which
brings in the application, the run manager and the engines. ``ithax.service.discovery``,
``ithax.service.paths`` and ``ithax.service.config`` re-export these names for the service.

Discovery (spec 3 "Service rules"): the service writes ``service.json``
``{port, token, pid, started}`` with mode 0600 in its configuration folder; the interface,
the MCP server and scripts read it. A second start reads the file and probes
``GET /v1/system`` with its token; if that answers 200 the second start exits, otherwise
it overwrites the file. The file is written to a temporary file in the same folder, created
with mode 0600, and renamed over the old one, so a reader never sees half a file. On
Windows the mode bits cannot express 0600 (``os.chmod`` sets only the read-only flag); the
per-user configuration folder keeps the file private there.

Paths (spec 3 "Endpoints" notes on projects, "Discovery"; redesigned after the review of
PR #34): every path the service admits or stores goes through ``canonical``: resolved to
its real path with ``Path.resolve``, which makes it absolute against the working folder,
follows symbolic links and Windows junctions before applying a ``..`` that comes after one,
and does not need the path to exist. A path a client sends must first be
``fully_qualified`` by the platform's rules (on Windows a drive and a root, or a UNC share),
since ``os.path.isabs`` takes ``\\projects`` there as absolute although it names a folder
on whichever drive is current. ``same_folder`` is the one test for "the same project
folder": equal canonical paths, or, when both exist, ``os.path.samefile``.
"""

from __future__ import annotations

import http.client
import io
import os
import re
import socket
import sys
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import cast

from ithax.files import atomic_write, remove
from ithax.strict_json import is_whole, json_text, read_json, read_json_file

__all__ = [
    "APP_FOLDER",
    "LEGACY_APP_FOLDER",
    "LOCAL_ADDRESS",
    "PATH_FLAVOUR",
    "PROBE_TIMEOUT_S",
    "SERVICE_FILE",
    "SERVICE_LOCK",
    "STARTUP_WAIT_S",
    "ServiceInfo",
    "canonical",
    "default_config_dir",
    "default_data_dir",
    "fully_qualified",
    "page_code",
    "probe",
    "read_service_file",
    "remove_service_file",
    "same_folder",
    "write_service_file",
]


#: The path rules of the platform the service runs on; a test replaces it to check
#: Windows paths on any platform.
PATH_FLAVOUR: type[PurePath] = PureWindowsPath if os.name == "nt" else PurePosixPath


def fully_qualified(path: str, flavour: type[PurePath] | None = None) -> bool:
    """Whether ``path`` names one folder wherever the service is started: on Windows a
    drive and a root (``C:\\projects``) or a share (``\\\\server\\share``), elsewhere a
    root."""
    return (flavour or PATH_FLAVOUR)(path).is_absolute()


def canonical(path: str | os.PathLike[str]) -> Path:
    """``path`` resolved to its real path: made absolute against the working folder, with
    each link followed before the ``..`` after it is applied, as the file system reads it
    (``alias/../project`` with ``alias`` naming ``real/child`` is ``real/project``). A
    lexical normalisation first, as ``os.path.abspath`` does, would drop the alias and
    give ``project`` beside it (review of PR #34)."""
    return Path(path).resolve()


def same_folder(first: Path, second: Path) -> bool:
    """Whether ``first`` and ``second`` name the same folder."""
    if canonical(first) == canonical(second):
        return True
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


#: Spec 3 "Local only".
LOCAL_ADDRESS = "127.0.0.1"


#: Spec 3 "Discovery".
SERVICE_FILE = "service.json"


#: How long the probe waits for ``GET /v1/system`` (AKS-110).
PROBE_TIMEOUT_S = 2.0


_MODE = 0o600
#: A page's code is put in an address.
_CODE = re.compile(r"[A-Za-z0-9_-]+")
#: A token that one header line can hold.
_HEADER = re.compile(r"[!-~]+")
#: The most that an answer to ``_ask`` may hold: each is a few hundred bytes.
_MAX_ANSWER = 2**16


@dataclass(frozen=True)
class ServiceInfo:
    """The content of ``service.json``: ``started`` is ISO 8601 UTC ending in ``Z``."""

    port: int
    token: str
    pid: int
    started: str


def write_service_file(config_dir: Path, info: ServiceInfo) -> Path:
    """Write ``service.json`` in ``config_dir`` (created if missing) with mode 0600, by a
    temporary file and a rename; return its path."""
    config_dir.mkdir(parents=True, exist_ok=True)
    path = config_dir / SERVICE_FILE
    text = json_text(asdict(info), ascii_only=True) + "\n"
    atomic_write(path, text.encode("utf-8"), mode=_MODE)
    return path


def read_service_file(config_dir: Path) -> ServiceInfo | None:
    """The ``service.json`` in ``config_dir``, or ``None`` when it is missing or does not
    hold the four fields with the right JSON types."""
    try:
        loaded = read_json_file(config_dir / SERVICE_FILE)
    except (OSError, ValueError):
        return None
    if not isinstance(loaded, dict) or set(loaded) != {"port", "token", "pid", "started"}:
        return None
    port, token, pid, started = (loaded[key] for key in ("port", "token", "pid", "started"))
    whole = all(is_whole(value) for value in (port, pid))
    if not (whole and isinstance(token, str) and isinstance(started, str)):
        return None
    return ServiceInfo(port=port, token=token, pid=pid, started=started)


def remove_service_file(config_dir: Path, info: ServiceInfo) -> bool:
    """Remove ``service.json`` if it still describes ``info``'s service; return whether
    it was removed. A file another service has written since is left alone."""
    if read_service_file(config_dir) != info:
        return False
    remove(config_dir / SERVICE_FILE)
    return True


class _Received:
    """A whole answer as ``http.client`` reads one: from a socket's file."""

    def __init__(self, data: bytes) -> None:
        self._data = data

    def makefile(self, _mode: str) -> io.BytesIO:
        return io.BytesIO(self._data)


def _exchange(port: int, request: bytes, timeout_s: float) -> bytes:
    """What ``port`` answers to ``request`` until it closes the connection: at most
    ``_MAX_ANSWER`` bytes, all of it within ``timeout_s`` seconds, however slowly they come;
    ``OSError`` past either."""
    deadline = time.monotonic() + timeout_s
    data = b""
    with socket.create_connection((LOCAL_ADDRESS, port), timeout=timeout_s) as link:
        link.sendall(request)
        while len(data) <= _MAX_ANSWER and (left := deadline - time.monotonic()) > 0:
            link.settimeout(left)
            piece = link.recv(_MAX_ANSWER)
            if not piece:
                return data
            data += piece
    raise OSError("the answer is too long, or comes too slowly")


def _ask(
    info: ServiceInfo, method: str, path: str, timeout_s: float = PROBE_TIMEOUT_S
) -> object | None:
    """The body of a 200 answer to ``method path`` at ``info``'s port and token within
    ``timeout_s`` seconds, else ``None`` (``_exchange``). The request goes to ``127.0.0.1``
    without any proxy. What holds the port may be another program, when the file is a stale one."""
    if not 0 < info.port < 65536 or not _HEADER.fullmatch(info.token):
        return None
    request = (
        f"{method} {path} HTTP/1.1\r\nHost: {LOCAL_ADDRESS}:{info.port}\r\n"
        f"Authorization: Bearer {info.token}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    )
    try:
        received = _Received(_exchange(info.port, request.encode("ascii"), timeout_s))
        response = http.client.HTTPResponse(cast(socket.socket, received), method=method)
        response.begin()
        return read_json(response.read()) if response.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


def probe(info: ServiceInfo, timeout_s: float = PROBE_TIMEOUT_S) -> bool:
    """Whether a service answers ``GET /v1/system`` with 200 and a JSON body (``_ask``)."""
    return _ask(info, "GET", "/v1/system", timeout_s) is not None


def page_code(info: ServiceInfo) -> str | None:
    """A one-time code for the address of a page (``POST /v1/page-codes``; #832), or ``None``
    from a service that gives none."""
    body = _ask(info, "POST", "/v1/page-codes")
    code = body.get("code") if isinstance(body, dict) else None
    return code if isinstance(code, str) and _CODE.fullmatch(code) else None


#: The lock a running service holds in its configuration folder (AKS-110); the launcher
#: holds it for a moment while it rotates the service's log.
SERVICE_LOCK = "service.lock"


#: How long a second start waits for a service that is still starting: twice spec 3's
#: proposed "ready within 5 seconds" (AKS-110).
STARTUP_WAIT_S = 10.0


#: The folder name under the platform's configuration and data folders (owner decision C8).
APP_FOLDER = "ithax"


#: The folder name before the product was named (#70). A folder of that name is used, for
#: one release, when the ``ithax`` folder does not exist, so projects and settings made
#: before the rename are still found; the ``ithax`` folder wins once it exists.
LEGACY_APP_FOLDER = "lcsim"


def _platform_folder(
    env: Mapping[str, str],
    platform: str,
    home: Path,
    *,
    windows_variable: str,
    windows_default: str,
    xdg_variable: str,
    xdg_default: str,
) -> Path:
    if platform == "win32":
        base = env.get(windows_variable)
        root = Path(base) if base else home / windows_default
    elif platform == "darwin":
        root = home / "Library" / "Application Support"
    else:
        base = env.get(xdg_variable)
        # The XDG specification ignores a relative path.
        root = Path(base) if base and Path(base).is_absolute() else home / xdg_default
    folder, legacy = root / APP_FOLDER, root / LEGACY_APP_FOLDER
    return legacy if not folder.exists() and legacy.is_dir() else folder


def default_config_dir(
    env: Mapping[str, str] | None = None,
    platform: str | None = None,
    home: Path | None = None,
) -> Path:
    """The per-user configuration folder: ``%APPDATA%\\ithax`` on Windows,
    ``~/Library/Application Support/ithax`` on macOS, ``$XDG_CONFIG_HOME/ithax``
    (default ``~/.config/ithax``) elsewhere.

    The arguments default to the running process's environment, platform and home folder.
    """
    return _platform_folder(
        os.environ if env is None else env,
        sys.platform if platform is None else platform,
        Path.home() if home is None else home,
        windows_variable="APPDATA",
        windows_default="AppData/Roaming",
        xdg_variable="XDG_CONFIG_HOME",
        xdg_default=".config",
    )


def default_data_dir(
    env: Mapping[str, str] | None = None,
    platform: str | None = None,
    home: Path | None = None,
) -> Path:
    """The per-user data folder, which holds ``projects/``: ``%LOCALAPPDATA%\\ithax`` on
    Windows, ``~/Library/Application Support/ithax`` on macOS, ``$XDG_DATA_HOME/ithax``
    (default ``~/.local/share/ithax``) elsewhere."""
    return _platform_folder(
        os.environ if env is None else env,
        sys.platform if platform is None else platform,
        Path.home() if home is None else home,
        windows_variable="LOCALAPPDATA",
        windows_default="AppData/Local",
        xdg_variable="XDG_DATA_HOME",
        xdg_default=".local/share",
    )
