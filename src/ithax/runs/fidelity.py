"""The ``sketch`` preview fidelity of a process run (#253; 2026-11-09 B7 item 1; judge
decision on #364, ``docs/decisions/2026-12-04-sketch-fidelity.md``).

A ``sketch`` runs n = min(5, ``replications``) replications, numbered from 0 with the same
stream keys, so its replications are the first n of the standard run; ``length``,
``warmup``, the seed and ``record_interval`` are unchanged. A search runs min(5,
``search.replications``) per candidate at its search stage and min(5, ``replications``) at
confirmation, still numbered from the requested ``search.replications``, so a confirmation
is a prefix of the standard one; ``budget`` is unchanged and KN never runs. Every scenario
runs the same replication numbers. Only the process adapter offers ``sketch``.
"""

from __future__ import annotations

from dataclasses import replace

from ithax.model.model import Model

__all__ = ["SKETCH", "SKETCH_REPLICATIONS", "is_sketch", "sketched"]

#: The fidelity word.
SKETCH = "sketch"
#: The most replications a sketch runs, per experiment and per search stage.
SKETCH_REPLICATIONS = 5


def is_sketch(model: Model) -> bool:
    """Whether the model runs at ``sketch`` fidelity."""
    return model.run.fidelity == SKETCH


def sketched(model: Model, experiment_id: str | None) -> Model:
    """The model as a sketch runs it: unchanged unless ``run.fidelity`` is ``sketch``, then
    experiment ``experiment_id`` with its replications cut as the module says, the
    requested count kept in ``replications_requested``."""
    if not is_sketch(model) or experiment_id is None:
        return model
    experiments = []
    for experiment in model.experiments:
        if experiment.id == experiment_id:
            search = experiment.search
            if search is not None:
                search = replace(
                    search,
                    replications=min(SKETCH_REPLICATIONS, search.replications),
                    confirmation_first=search.replications,
                )
            experiment = replace(
                experiment,
                replications=min(SKETCH_REPLICATIONS, experiment.replications),
                replications_requested=experiment.replications,
                search=search,
            )
        experiments.append(experiment)
    return replace(model, experiments=tuple(experiments))
