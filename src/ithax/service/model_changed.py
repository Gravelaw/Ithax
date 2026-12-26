"""Whether a project's model is still the one a run ran, for Results to say (spec 3 "Endpoints",
``GET .../summary``; #592).

Only what a run reads counts: not where a component is drawn, the label or description of a part,
the model's name and notes, where runs go, or an experiment other than the run's.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ithax.model.model_file import read_model_file
from ithax.runs.targets import MODEL_FILE
from ithax.strict_json import read_json

__all__ = ["model_changed"]

#: The parts of a model file no run reads, and those of an item of one of its lists.
_NOT_READ = frozenset({"format_version", "meta"})
_DRAWN = frozenset({"ui", "label", "description"})


def model_changed(run_folder: Path, project_folder: Path, experiment_id: str | None) -> bool | None:
    """Whether the project's ``model.json`` differs from the run's in what the run read;
    ``None`` where it cannot be told: one of them cannot be read, or the run is a member of a
    chain, whose model is not the project's own."""
    ran, now = _document(run_folder), _document(project_folder)
    if ran is None or now is None:
        return None
    if now.get("domain") == "chain":
        return None
    return _read_by(ran, experiment_id) != _read_by(now, experiment_id)


def _document(folder: Path) -> dict[str, Any] | None:
    try:
        found = read_json(read_model_file(folder / MODEL_FILE), unique_keys=True)
    except (OSError, ValueError):  # over the size limit, or the strict reader's refusal
        return None
    return found if isinstance(found, dict) else None


def _read_by(document: Mapping[str, Any], experiment_id: str | None) -> dict[str, Any]:
    read: dict[str, Any] = {
        key: _items(value) for key, value in document.items() if key not in _NOT_READ
    }
    experiments = read.get("experiments")
    if isinstance(experiments, list):
        read["experiments"] = [
            item
            for item in experiments
            if isinstance(item, dict) and item.get("id") == experiment_id
        ]
    run = read.get("run")
    if isinstance(run, dict):
        read["run"] = {key: value for key, value in run.items() if key != "target"}
    return read


def _items(value: object) -> object:
    """A list of parts, or the parameters by name, without what is only for a reader."""
    if isinstance(value, list):
        return [_item(item) for item in value]
    if isinstance(value, dict):
        return {name: _item(item) for name, item in value.items()}
    return value


def _item(item: object) -> object:
    if not isinstance(item, dict):
        return item
    return {key: value for key, value in item.items() if key not in _DRAWN}
