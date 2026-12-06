"""The one reference walker (``ithax.model.references``; review of PR #483) and the
expression rename it drives."""

from typing import Any

from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.references import references
from ithax.model.sd_expressions import renamed


def model() -> dict[str, Any]:
    return {
        "format_version": "0.17",
        "meta": {"name": "Tank"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "parameters": {"population": {"type": "number", "value": 10}},
        "components": [
            {"id": "level", "type": "stock", "params": {"initial": "$population - 1"}},
            {"id": "out", "type": "stock", "params": {"initial": "0"}},
            {
                "id": "drain",
                "type": "flow",
                "params": {"from": "level", "to": "out", "rate": "level + 1"},
            },
        ],
        "experiments": [{"id": "base", "length": "10 d", "time_step": "1 d"}],
        "objectives": [{"id": "low", "sense": "minimize", "metric": "level.value.final"}],
    }


def test_the_walker_finds_names_inside_expressions_and_every_other_form() -> None:
    found = {
        (ref.kind, ref.target, ref.how, ref.path)
        for ref in references(model(), SYSTEM_DYNAMICS_TYPES)
    }
    assert (
        "parameter",
        "population",
        "expression",
        ("components", 0, "params", "initial"),
    ) in found
    assert ("component", "level", "expression", ("components", 2, "params", "rate")) in found
    assert ("component", "level", "text", ("components", 2, "params", "from")) in found
    assert ("component", "level", "metric", ("objectives", 0, "metric")) in found


def test_rename_rewrites_an_expression_operand_and_keeps_its_text() -> None:
    """Codex P2 4816434788: renaming 'level' left "level + 1" naming nothing (E403)."""
    edit = {"edit": "rename_component", "id": "level", "new_id": "tank"}
    outcome = apply_edits(model(), [edit], SYSTEM_DYNAMICS_TYPES)
    assert outcome.model is not None
    drain = outcome.model["components"][2]["params"]
    assert drain == {"from": "tank", "to": "out", "rate": "tank + 1"}
    assert outcome.model["objectives"][0]["metric"] == "tank.value.final"


def test_a_parameter_used_in_an_expression_is_not_removed() -> None:
    """Codex P2 4816434796: '$population' in an expression did not count as a use."""
    outcome = apply_edits(
        model(), [{"edit": "remove_parameter", "id": "population"}], SYSTEM_DYNAMICS_TYPES
    )
    assert outcome.model is None
    [issue] = outcome.issues
    assert issue.code == "E180"
    assert "'level' (its 'initial' setting)" in issue.message


def test_renamed_touches_only_whole_operands() -> None:
    assert renamed("levels*level+ level_x", "level", "tank") == "levels*tank+ level_x"
    assert renamed("exp(level)", "exp", "x") == "exp(level)"  # a function, not a name
    assert renamed("$level + level", "level", "tank") == "$level + tank"
    assert renamed("$level + level", "level", "n", parameter=True) == "$n + level"
    assert renamed("level +", "level", "tank") == "level +"  # E404 text names nothing
