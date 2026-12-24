"""The shared fixture of renames inside system dynamics expressions (review r641b).

``tests/fixtures/sd_rename_cases.json`` holds ``{name, text, old, new, renamed}`` cases.
Here ``ithax.model.sd_expressions.renamed`` must give each ``renamed``; the interface's
port (``ui/src/canvas/sdExpression.ts``) reads the same file and must give the same, so
the review's rename of a baseline (``adoptRename``) cannot drift from the service's
``rename_component`` unseen.
"""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ithax.model.sd_expressions import renamed
from ithax.strict_json import encode_json, read_json

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sd_rename_cases.json"
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sd_rename_cases.py"
sys.path.insert(0, str(SCRIPT.parent))
import sd_rename_cases  # noqa: E402


def cases() -> list[dict[str, Any]]:
    loaded = read_json(FIXTURE.read_bytes())
    assert isinstance(loaded, dict)
    found: list[dict[str, Any]] = loaded["cases"]
    return found


GENERATED = "generated: "


@pytest.mark.parametrize(
    "case",
    [case for case in cases() if not str(case["name"]).startswith(GENERATED)],
    ids=lambda case: str(case["name"]),
)
def test_the_service_renames_each_named_case_as_written(case: dict[str, Any]) -> None:
    assert renamed(case["text"], case["old"], case["new"]) == case["renamed"]


def test_the_service_renames_each_generated_text_as_written() -> None:
    """The generated batch in one test, which reports the first mismatches (review r643b)."""
    batch = [case for case in cases() if str(case["name"]).startswith(GENERATED)]
    assert len(batch) > 2000
    wrong = [
        case["text"]
        for case in batch
        if renamed(case["text"], case["old"], case["new"]) != case["renamed"]
    ]
    assert wrong[:5] == [], f"{len(wrong)} generated texts differ"


def test_the_cases_cover_texts_that_parse_and_texts_that_do_not() -> None:
    changed = [case for case in cases() if case["renamed"] != case["text"]]
    kept = [case for case in cases() if case["renamed"] == case["text"]]
    assert len(changed) >= 10
    assert len(kept) >= 10


def test_the_fixture_is_what_the_script_writes_now() -> None:
    """The file is the script's output, so a change to the grammar or the cases fails here
    until ``scripts/sd_rename_cases.py`` writes it again (and the port then agrees)."""
    assert read_json(FIXTURE.read_bytes()) == sd_rename_cases.cases()


def test_the_script_answers_the_texts_the_interface_s_test_draws() -> None:
    """``--answer``: the service's side of the comparison on random texts (#653), which the
    interface's gate runs (``ui/src/canvas/sdExpression.generated.test.ts``)."""
    asked = [
        {"text": "a\x85+ $a", "old": "a", "new": "c"},
        {"text": "a +", "old": "a", "new": "c"},
    ]
    answer = subprocess.run(
        [sys.executable, str(SCRIPT), "--answer"],
        input=encode_json(asked),
        capture_output=True,
        timeout=60,
        check=True,
    )
    assert read_json(answer.stdout) == ["c\x85+ $a", "a +"]
