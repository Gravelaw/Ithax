"""``GET /v1/problem-report``: what a user can send with a report of a problem (spec 3
"Settings"; #829).

The answer is ``{name, text}``: a file name and one plain text with the versions, the system, the
settings, the end of the service's log and, when ``run`` names one, a run's manifest and the end
of its log. The user reads that text before it is saved, and nothing is sent.

``Redactor`` goes over the whole text last, so no part can be added that it does not see. It
replaces the access token and everything shaped like one (a one-time code, or the token of an
earlier start that the log may hold), the user's name and home folder, this computer's name, the
remote host with its user, and the path of a key.
"""

from __future__ import annotations

import getpass
import platform
import re
import socket
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from ithax import __version__
from ithax.code_digest import code_sha256
from ithax.files import is_link, open_read
from ithax.runs.run_log import RUN_LOG_FILE
from ithax.service.projects_store import utc_now
from ithax.service.remote_settings import REMOTE
from ithax.service.state import ServiceState, service_state
from ithax.service_protocol import LOG_FILE, PREVIOUS_LOG_FILE
from ithax.strict_json import json_text

__all__ = ["MAX_PART_BYTES", "ProblemReport", "Redactor", "router"]

router = APIRouter(prefix="/v1")

#: The most that is shown of a log, and of a manifest (proposed): what a person can look through.
MAX_PART_BYTES = 64 * 2**10
#: A longer value of a manifest is left out (proposed), such as what a chain hands on.
MAX_VALUE_CHARACTERS = 4_000
#: A longer key of a manifest, which anyone may have written, is only counted (proposed).
MAX_KEY_CHARACTERS = 100
#: The longest name a host can have. A run's ``host`` may be anyone's text, and looking for a long
#: one takes its length at each place of the report.
MAX_HOST_CHARACTERS = 255

_INTRODUCTION = """\
Ithax made this file on your computer and sent it nowhere. Read it before you pass it on.
Your user name, your home folder, the names of computers and every access code are replaced by
words in angle brackets. Names that you gave to projects, models and files may still be in it."""

#: What is replaced whatever its value: each pattern and what takes its place. 32 random bytes in
#: base64url, as the token and a one-time code are, have 43 characters; a longer piece is replaced
#: too, but for a digest, which is hexadecimal. Each starts only where a word does, so that one
#: long line takes no longer than its length.
_SHAPES = (
    (r"(?i)([#?&](?:token|code)=)[^\s&\"'<>]+", r"\1<removed>"),
    (r"(?i)(\bbearer\s+)[^\s\"'<>]+", r"\1<removed>"),
    (r"(?<![\w-])(?![0-9a-fA-F]+(?![\w-]))[A-Za-z0-9_-]{43,}", "<removed>"),
    (r"(?<![^\s\"'])[^\s\"']*[\\/]\.ssh[\\/][^\s\"']*", "<key path>"),
    (
        r"(?i)(?<![\w.+-])[\w.+-]+@(?:\[[0-9a-f:.]+(?:%\w+)?\]"
        r"|[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}(?:%\w+)?|\w(?:[\w.-]*\w)?)",
        "<user>@<host>",
    ),
    # What ssh says of a host, which may be a name that only the user's ssh configuration has.
    (
        r"(?i)((?:connect to (?:host|address)|(?:closed|reset) by"
        r"|disconnect(?:ed)? from|negotiate with|connection to) )"
        r"[^\s<]\S*(?= port )",
        r"\1<host>",
    ),
    (r"(?i)(resolve hostname )[^\s:<]+(?::[^\s:]+)*", r"\1<host>"),
    (r"(?i)(connection to )[^\s<]\S*(?= closed)", r"\1<host>"),
    (r"(?i)(server )[^\s<]\S*(?= not responding)", r"\1<host>"),
    (r"(?i)(host key (?:is known )?for )[^\s<]\S*(?= (?:has|and) )", r"\1<host>"),
    (r"(?i)((?:authenticity of host|permanently added) )'[^'\n]+'", r"\1<host>"),
)
#: The folder of anyone's home: up to the separator after it, spaces and all (not past
#: a comma or a closing quote), else one word.
_HOMES = re.compile(
    r"(?i)([\\/](?:home|users)[\\/]+)"
    r"(?:(?:[^\\/\r\n\t\"'<>:|?*,]|'(?=\w)){1,64}(?<!\s)(?=[\\/])|[^\\/\s\"':<]+)"
)
_PLACEHOLDER = "<(?:removed|key path|user|host|home|remote python|remote folder)>"
#: Where a name may begin: not inside a word, unless that is an escape of JSON or of an address.
_BEGINS = r"(?:(?<![^\W_])|(?<=\\[bfnrt])|(?<=%[0-9a-f]{2}))"


class ProblemReport(BaseModel):
    """The body of ``GET /v1/problem-report``: the report, and a name to save it under."""

    model_config = ConfigDict(extra="forbid")

    name: str
    text: str


def _own_names() -> dict[str, str]:
    """This user's home folder and name, and this computer's name, each with its placeholder."""
    found: dict[str, str] = {}
    try:
        home = Path.home()
        if home.name:  # not "/", the home of a user without one
            found |= {str(home): "<home>", str(home.resolve()): "<home>", home.name: "<user>"}
        found[getpass.getuser()] = "<user>"
    except (OSError, RuntimeError, KeyError, ImportError):
        pass  # a user that the system does not name has no name to replace
    return found | _host_names(socket.gethostname())


def _host_names(host: str) -> dict[str, str]:
    """``host`` and its first label, unless that is a number, as an address's is, which stands for
    much else in a report."""
    short = host.partition(".")[0]
    return {host: "<host>"} | ({} if short.isdigit() or ":" in host else {short: "<host>"})


def _destination_names(destination: str) -> dict[str, str]:
    """The user and the host that an SSH destination names: ``user@host``, a host alone, or
    ``ssh://user@host:port``, where the host may be an address in brackets or with a zone."""
    user, _, host = re.sub("(?i)^ssh://", "", destination).rpartition("@")
    if host.startswith("["):
        host = host[1:].partition("]")[0]
    elif host.count(":") == 1:
        host = host.partition(":")[0]
    host = host.partition("%")[0].rstrip("/")
    return ({user: "<user>"} if user else {}) | _host_names(host)


class Redactor:
    """Replaces what a report must not hold (module docstring). ``secrets`` go wherever they
    stand; each of ``names``, with its placeholder, as a whole word in any letter case."""

    def __init__(self, secrets: Iterable[str], names: Mapping[str, str]) -> None:
        self._secrets = [secret for secret in secrets if secret]
        words = {
            form.lower(): placeholder
            for name, placeholder in names.items()
            # A path of Windows is written in JSON with each backslash doubled.
            for form in (name, name.replace("\\", "\\\\"), name.replace("\\", "/"))
            if form
        }
        self._words = words
        # The longest first: a home folder before the user's name in it. What was put in before
        # is passed over, or a user called "user" would be looked for in it.
        each = "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))
        names_in_text = rf"{_BEGINS}(?:{each})(?![^\W_])" if words else "(?!)"
        self._names = re.compile(f"{_PLACEHOLDER}|{names_in_text}", re.IGNORECASE)

    def __call__(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, "<removed>")
        for pattern, placeholder in _SHAPES:
            text = re.sub(pattern, placeholder, text)
        text = self._names.sub(self._placeholder, text)
        return _HOMES.sub(r"\1<user>", text)

    def _placeholder(self, found: re.Match[str]) -> str:
        if found[0].startswith("<"):
            return found[0]
        return self._words.get(found[0].lower(), "<removed>")


def _remote_names(remote: Mapping[str, str] | None) -> dict[str, str]:
    """The parts of a remote host's settings that name a person, a computer or a folder."""
    if remote is None:
        return {}
    return _destination_names(remote["destination"]) | {
        remote[field]: f"<remote {field}>"
        for field in ("python", "folder")
        if "/" in remote[field] or "\\" in remote[field]
    }


def _end_of(path: Path) -> str:
    """The last whole lines of the log at ``path``, ``MAX_PART_BYTES`` at most. A link is not
    followed: a project may come from anyone."""
    try:
        if is_link(path) or not path.is_file():
            return "(There is no log.)"
        with open_read(path) as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - MAX_PART_BYTES))
            held = stream.read(MAX_PART_BYTES)
    except OSError:
        return "(The log cannot be read.)"
    if size > MAX_PART_BYTES:
        # Half a line could begin with half a token, which nothing would recognise.
        held = held.partition(b"\n")[2]
        if not held.strip():
            return "(The last line is too long to show.)"
    # Windows ends the lines that the service prints with two characters.
    text = held.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return text.rstrip() or "(The log is empty.)"


def _service_logs(folder: Path) -> dict[str, str]:
    """The end of the service's log, after that of the log before it when it is short: the
    launcher may have put away what went wrong a moment ago."""
    log, previous = folder / LOG_FILE, folder / PREVIOUS_LOG_FILE
    parts = {"The end of the service's log": _end_of(log)}
    if previous.is_file() and not (log.is_file() and log.stat().st_size > MAX_PART_BYTES):
        return {"The end of the service's log before it": _end_of(previous)} | parts
    return parts


def _lines(values: Mapping[str, Any]) -> str:
    """One ``key: value`` a line, the value as JSON, ``MAX_PART_BYTES`` characters at most."""
    lines: list[str] = []
    left = MAX_PART_BYTES
    for key, value in values.items():
        text = json_text(value)
        if len(text) > MAX_VALUE_CHARACTERS:
            text = f"({len(text):,} characters, left out)"
        if len(key) > MAX_KEY_CHARACTERS:
            key = f"(a name of {len(key):,} characters)"
        left -= len(key) + len(text) + 3
        if left < 0:
            lines.append(f"({len(values) - len(lines):,} more values are left out.)")
            break
        lines.append(f"{key}: {text}")
    return "\n".join(lines)


def _versions(state: ServiceState) -> str:
    engines = (state.adapters[name] for name in sorted(state.adapters))
    commit = state.config.build.commit
    source = f"build {commit[:12]}" if commit else "run from its source"
    lines = [f"Ithax {__version__}, {source}, code {code_sha256()[:12]}"]
    return "\n".join(lines + [f"{engine.name} {engine.version}" for engine in engines])


def _system(state: ServiceState, browser: str) -> str:
    hardware = state.hardware
    memory = "unknown" if hardware.memory is None else f"{hardware.memory / 1e9:.1f} GB"
    return (
        f"System: {platform.platform()}\n"
        f"Python: {platform.python_version()}\n"
        f"Processors: {hardware.cores}\n"
        f"Memory: {memory}\n"
        f"Browser: {browser[:300] or 'unknown'}"
    )


def _run_parts(state: ServiceState, rid: str) -> tuple[dict[str, str], dict[str, str]]:
    """The parts of the report about run ``rid``, and the names in the host it ran on, each with
    its placeholder; 404 with E185 for a run that there is not."""
    folder, manifest = state.runs.find(rid)
    host = manifest.get("host")
    if not isinstance(host, str) or len(host) > MAX_HOST_CHARACTERS:
        manifest, host = manifest | {"host": "(left out)"}, ""
    parts = {
        f"The run {rid}": _lines(manifest),
        "The end of the run's log": _end_of(folder / RUN_LOG_FILE),
    }
    return parts, _destination_names(host)


@router.get("/problem-report", response_model=ProblemReport)
def get_problem_report(
    request: Request,
    state: Annotated[ServiceState, Depends(service_state)],
    run: str | None = None,
) -> ProblemReport:
    """The report, with the run ``run`` when it is given (module docstring)."""
    now = utc_now()
    settings: dict[str, Any] = state.settings.read()["settings"]
    stored = settings[REMOTE]
    used = state.runs.settings.remote
    names = _own_names() | _remote_names(stored)
    if used is not None:
        names |= _remote_names(vars(used))
    parts = {
        "Versions": _versions(state),
        "System": _system(state, request.headers.get("user-agent", "")),
        "Settings": _lines(settings | {REMOTE: None if stored is None else "set"}),
    } | _service_logs(state.config.config_dir)
    if run is not None:
        about_run, computers = _run_parts(state, run)
        parts |= about_run
        names |= computers
    text = "\n\n".join(f"== {heading} ==\n{held}" for heading, held in parts.items())
    return ProblemReport(
        name=f"ithax-problem-report-{now[:19].replace(':', '')}.txt",
        text=f"Ithax problem report, {now}\n\n{_INTRODUCTION}\n\n"
        f"{Redactor([state.config.token], names)(text)}\n",
    )
