"""E102: the installed adapter that runs a model's ``domain``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ithax.model.issues import Issue
from ithax.model.validation._common import (
    _issue,
    _quote,
    _words,
)

#: The engine that runs a domain when several are installed and ``run.engine`` names none
#: (spec 1 "Top-level keys"; #348): another runs only a model that names it, so an extension
#: changes no answer (#816), and SCIP, which also takes ``optimization`` models, neither.
DEFAULT_ENGINES = {
    "agent": "mesa",
    "optimization": "highs",
    "process": "simpy",
    "system_dynamics": "pysd",
}


@dataclass(frozen=True)
class InstalledEngine:
    """An installed engine adapter as engine selection sees it: its name (spec 1
    ``run.engine``) and the domains its ``capabilities()`` include.

    Every Phase 1 domain has an adapter from M5 (``simpy`` for ``process``, ``highs`` for
    ``optimization``), so the model layer's stand-in, which had no name, is gone
    (AKS-108).
    """

    name: str
    domains: tuple[str, ...]


def engine_issues(
    domain: str,
    engine: str | None,
    installed: Sequence[InstalledEngine],
) -> list[Issue]:
    """E102 unless exactly one installed engine runs a model of ``domain``, or several do
    and the domain's default engine (``DEFAULT_ENGINES``) is among them.

    Spec 1 "Top-level keys": the one installed adapter whose capabilities include the
    model's ``domain``; if there are several and ``run.engine`` is absent, or none, the
    issue is E102. With ``run.engine``, the adapter of that name is chosen, and E102 is
    raised when no adapter of that name handles the domain. ``engine`` is ``run.engine``,
    or ``None`` when the file has none.
    """
    handling = [item for item in installed if domain in item.domains]
    if not handling:
        offered = sorted({name for item in installed for name in item.domains})
        return [
            _issue(
                "E102",
                ("domain",),
                f"The model's 'domain' is {_quote(domain)}, and no installed engine handles it.",
                f"Set 'domain' to {_words(offered)}."
                if offered
                else "Install an engine for this domain.",
            )
        ]
    names = [item.name for item in handling]
    if engine is not None:
        chosen = [item for item in handling if item.name == engine]
        if len(chosen) == 1:
            return []
        return [
            _issue(
                "E102",
                ("run", "engine"),
                f"The 'engine' in 'run' is {_quote(engine)}, but "
                + (
                    f"no installed engine of that name handles the domain {_quote(domain)}."
                    if not chosen
                    else f"several installed engines of that name handle the domain "
                    f"{_quote(domain)}."
                ),
                f"Name one of: {_words(names)}.",
            )
        ]
    if len(handling) == 1 or DEFAULT_ENGINES.get(domain) in names:
        return []
    return [
        _issue(
            "E102",
            ("run", "engine"),
            f"Several installed engines handle the domain {_quote(domain)} "
            f"({_words(names)}), and 'run' names no 'engine' to choose one.",
            f"Add 'engine' to 'run', naming one of: {_words(names)}.",
        )
    ]
