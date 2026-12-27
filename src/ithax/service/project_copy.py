"""New ids for the runs of a project's copy (spec 3 "Endpoints", the open note; #825).

The run endpoints find a run by its id in any project, so a copy that becomes a project of its
own cannot keep the ids of the first one's runs. ``renew_runs`` gives each run folder a new
one, in its name and in every place where a manifest names a run of the copy: the run itself,
a chain's members, and the run that a value came from. The run index is removed: it is a cache
of the old ids.

A copy stopped half way is still a copy of the first project, since ``project.json`` gets its
new id last (``ithax.service.projects_store``), and opening it again starts afresh: a manifest
that was not written yet takes its folder's name. A chain's run that is not in the
copy, which that can leave, is ``null``: it never names a run of the first project.
"""

from __future__ import annotations

from collections.abc import Container
from pathlib import Path
from typing import Any

from ithax.files import atomic_write, is_link, move, remove
from ithax.runs.ids import RUN_ID_PATTERN, another_run_id
from ithax.runs.index import INDEX_FILE, RUNS_FOLDER
from ithax.runs.manifest import MANIFEST_FILE, MAX_MANIFEST_BYTES
from ithax.strict_json import encode_json, read_json_file

__all__ = ["renew_runs"]


def _runs(folder: Path) -> list[tuple[Path, dict[str, Any]]]:
    """The run folders of the project ``folder`` with their manifests; anything else under
    ``runs/`` is left as it is."""
    root = folder / RUNS_FOLDER
    found: list[tuple[Path, dict[str, Any]]] = []
    for entry in sorted(root.iterdir()) if root.is_dir() else ():
        if RUN_ID_PATTERN.fullmatch(entry.name) is None or is_link(entry):
            continue
        try:
            manifest = read_json_file(entry / MANIFEST_FILE, MAX_MANIFEST_BYTES)
        except (OSError, ValueError):
            continue
        if isinstance(manifest, dict):
            found.append((entry, manifest))
    return found


def _without_others(manifest: dict[str, Any], known: Container[str]) -> None:
    """Takes out of a chain's manifest the runs that are not ``known``: its members, and those
    that a member's values came from."""
    chain = manifest.get("chain")
    members = chain.get("members") if isinstance(chain, dict) else None
    for named in (members, manifest.get("chain_inputs")):
        for item in named if isinstance(named, list) else ():
            if isinstance(item, dict) and str(item.get("run_id")) not in known:
                item["run_id"] = None


def renew_runs(folder: Path, pid: str) -> None:
    """Gives the runs of the copy in ``folder`` new ids and the project id ``pid`` (module
    docstring); ``OSError`` when the folder cannot be written."""
    runs = _runs(folder)
    taken = {entry.name for entry, _ in runs}
    renewed: dict[str, str] = {}
    for entry, _ in runs:
        renewed[entry.name] = another_run_id(entry.name, taken)
        taken.add(renewed[entry.name])
    for entry, manifest in runs:
        manifest.update(run_id=entry.name, project_id=pid)
        _without_others(manifest, renewed)
        text = encode_json(manifest).decode("utf-8")
        text = RUN_ID_PATTERN.sub(lambda named: renewed.get(named[0], named[0]), text)
        target = entry.with_name(renewed[entry.name])
        move(entry, target)
        atomic_write(target / MANIFEST_FILE, text.encode("utf-8"))
    for left in folder.glob(f"{INDEX_FILE}*"):
        remove(left)
