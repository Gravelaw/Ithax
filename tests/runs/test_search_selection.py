"""Ranking and selection after a search (#108, #344; owner decision D1; judge decisions on
#300 and #301): the rule of ``ithax.runs.ranking``, KN in the search on fresh, common random
numbers, the fallback and the wording of ``search.selection``."""

import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from test_search import confirmed, run, search_of_summary, searching, tills_of

from ithax.runs.ranking import (
    KN_REPLICATION_CAP,
    MAX_COMPARED,
    KnOutcome,
    Selection,
    run_kn,
    selection_reason,
    statement,
)

pytestmark = pytest.mark.filterwarnings("error")


def zoned(
    recipe: str, zone: Any = "0.5 s", *, constrained: bool = False, **options: Any
) -> dict[str, Any]:
    """``searching`` at format 0.6 with ``indifference_zone`` and, unless ``constrained``,
    no constraints."""
    document = searching(recipe, indifference_zone=zone, **options)
    document["format_version"] = "0.6"
    if not constrained:
        document["constraints"] = []
    return document


# --- the rule ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("zone", "constrained", "compared", "reason"),
    [
        (None, False, 5, "no_indifference_zone"),
        (None, True, 5, "no_indifference_zone"),
        (0.5, True, 5, "constraints"),
        (0.5, False, MAX_COMPARED + 1, "too_many_settings"),
        (0.5, False, 1, "too_few_settings"),
        (0.5, False, 2, None),
        (0.5, False, MAX_COMPARED, None),
    ],
)
def test_the_rule(zone: float | None, constrained: bool, compared: int, reason: str | None) -> None:
    assert selection_reason(zone, constrained, compared) == reason


def test_the_wording_with_and_without_the_guarantee() -> None:
    kn = Selection("kn", True, 0.5, 0.95, 5, None, 3)
    assert statement(kn, "s") == (
        "Compared 5 settings. If one of them is truly better than every other by at least "
        "0.5 s, this method picks it at least 95% of the time. This assumes replication "
        "results are roughly normal."
    )
    constrained = Selection("top_three", False, 0.5, 0.95, 5, "constraints")
    assert statement(constrained, "s") == (
        "No correct-selection guarantee: this search has constraints. The constraints were "
        "checked on the confirmed averages."
    )
    for text in (statement(kn, "s"), statement(constrained, "s")):
        assert "within" not in text and "optimal" not in text


# --- run_kn with a scripted runner ----------------------------------------------------------


def scripted(means: Mapping[int, float], spread: float = 1.0, nan_after: int | None = None) -> Any:
    calls: list[tuple[int, int, int]] = []

    def runner(key: int, first: int, count: int) -> dict[int, float]:
        calls.append((key, first, count))
        noise = {
            rep: spread * ((rep * 7919 + key * 104729) % 11 - 5) / 5
            for rep in range(first, first + count)
        }
        return {
            rep: math.nan if nan_after is not None and rep >= nan_after else means[key] + noise[rep]
            for rep in range(first, first + count)
        }

    runner.calls = calls  # type: ignore[attr-defined]
    return runner


def test_run_kn_picks_the_smallest_mean_when_minimising() -> None:
    runner = scripted({0: 3.0, 1: 1.0, 2: 2.0}, spread=0.0)
    outcome = run_kn([0, 1, 2], 10, 10, 0.5, 0.05, False, runner)
    assert outcome == KnOutcome(1)
    # The first stage is 10 fresh replications of each, numbered from 10.
    assert runner.calls == [(0, 10, 10), (1, 10, 10), (2, 10, 10)]


def test_run_kn_runs_rounds_of_survivors_until_it_selects() -> None:
    # Each setting has its own noise, so the paired differences vary and KN needs rounds.
    runner = scripted({0: 0.0, 1: 0.0}, spread=1.0)
    outcome = run_kn([0, 1], 10, 10, 0.5, 0.05, True, runner)
    assert outcome.selected in (0, 1)
    later = runner.calls[2:]
    assert later and all(count == 10 for _, _, count in later)
    assert [first for _, first, _ in later[::2]] == list(range(20, 20 + 10 * len(later[::2]), 10))


def test_run_kn_is_cut_short_by_an_undefined_objective() -> None:
    runner = scripted({0: 0.0, 1: 0.0}, spread=1.0, nan_after=20)  # the first value KN takes
    assert run_kn([0, 1], 10, 10, 0.5, 0.05, True, runner) == KnOutcome(None)


def test_run_kn_is_cut_short_at_its_replication_cap() -> None:
    # A zone far too small for the noise: KN's own limit is about 1e400 replications.
    runner = scripted({0: 0.0, 1: 0.0}, spread=1.0)
    outcome = run_kn([0, 1], 10, 10, 1e-200, 0.05, True, runner)
    assert outcome == KnOutcome(None, capped=True, in_contention=(0, 1), cap=KN_REPLICATION_CAP)
    assert max(first + count for _, first, count in runner.calls) == 10 + KN_REPLICATION_CAP


def test_run_kn_on_values_near_the_float_limit_does_not_raise() -> None:
    # Review of #367: one setting at 0, the other alternating 0 and 1e155, zone 1e155.
    def runner(key: int, first: int, count: int) -> dict[int, float]:
        return {rep: 0.0 if key == 0 or rep % 2 else 1e155 for rep in range(first, first + count)}

    outcome = run_kn([0, 1], 10, 10, 1e155, 0.05, False, runner)
    assert outcome.cancelled is False
    assert outcome.selected in (0, 1, None)


def test_run_kn_is_cut_short_when_an_observation_is_beyond_kn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Review of #367: a ValueError from KN.observe falls back like one from KN's start.
    def refuse(self: object, values: object) -> None:
        raise ValueError("beyond a float")

    monkeypatch.setattr("ithax.runs.selection.KN.observe", refuse)
    runner = scripted({0: 0.0, 1: 0.0}, spread=1.0)
    assert run_kn([0, 1], 10, 10, 0.5, 0.05, True, runner) == KnOutcome(None)


def test_run_kn_reports_a_cancel() -> None:
    def cancelled(key: int, first: int, count: int) -> None:
        return None

    assert run_kn([0, 1], 10, 10, 0.5, 0.05, True, cancelled) == KnOutcome(None, cancelled=True)


# --- in the search -------------------------------------------------------------------------


def test_kn_selects_the_best_setting_with_the_guarantee(tmp_path: Path) -> None:
    found = search_of_summary(run(zoned("bowl"), tmp_path))
    assert found["best"] == {"set": {"tills": 4}}
    assert found["selection"] == {
        "procedure": "kn",
        "guarantee": True,
        "indifference_zone": 0.5,
        "confidence": 0.95,
        "compared": 5,
        "reason": None,
        "in_contention": [],
        "statement": "Compared 5 settings. If one of them is truly better than every other "
        "by at least 0.5 s, this method picks it at least 95% of the time. This assumes "
        "replication results are roughly normal.",
    }
    # KN ran every compared setting on fresh replications 10 to 19, the same for each
    # (common random numbers); only the baseline and the selected setting were confirmed.
    assert tills_of(found) == [1, 2, 3, 4, 5]
    assert confirmed(found) == [1, 4]
    for candidate in found["candidates"]:
        stages = [item["stage"] for item in candidate["evaluations"]]
        selection = [item for item in candidate["evaluations"] if item["stage"] == "selection"]
        assert stages[:2] == ["search", "selection"]
        assert [(item["first_replication"], item["replications"]) for item in selection] == [
            (10, 10)
        ]


def test_without_a_zone_the_top_three_confirmation_is_unchanged(tmp_path: Path) -> None:
    found = search_of_summary(run(searching("bowl"), tmp_path))
    assert found["selection"]["procedure"] == "top_three"
    assert found["selection"]["guarantee"] is False
    assert found["selection"]["reason"] == "no_indifference_zone"
    assert found["selection"]["indifference_zone"] is None
    assert found["selection"]["statement"] == (
        "No correct-selection guarantee: the search gives no indifference zone."
    )
    assert all(
        item["stage"] != "selection"
        for candidate in found["candidates"]
        for item in candidate["evaluations"]
    )


def test_a_constrained_search_with_a_zone_states_no_guarantee(tmp_path: Path) -> None:
    found = search_of_summary(run(zoned("bowl", constrained=True), tmp_path))
    assert found["best"] == {"set": {"tills": 4}}
    assert found["selection"]["procedure"] == "top_three"
    assert found["selection"]["reason"] == "constraints"
    assert found["selection"]["indifference_zone"] == 0.5


def test_kn_cut_short_falls_back_to_the_top_three_confirmation(tmp_path: Path) -> None:
    found = search_of_summary(run(zoned("stale", high=3), tmp_path))
    assert found["selection"]["procedure"] == "top_three"
    assert found["selection"]["guarantee"] is False
    assert found["selection"]["reason"] == "stopped_early"
    assert found["best"] == {"set": {"tills": 1}}


def test_kn_selecting_the_baseline_confirms_it_once(tmp_path: Path) -> None:
    # Review of #367: confirming the baseline twice made engine/confirm-000 twice.
    found = search_of_summary(run(zoned("bowl", value=4), tmp_path))
    assert found["best"] == {"set": {"tills": 4}}
    assert found["selection"]["guarantee"] is True
    assert confirmed(found) == [4]
    stages = [item["stage"] for item in found["candidates"][0]["evaluations"]]
    assert stages == ["search", "selection", "confirmation"]


def test_the_kn_winner_keeps_its_tables_when_the_baseline_confirms_better(
    tmp_path: Path,
) -> None:
    # Review of #367: the winner's confirmation tables were dropped as "not the best".
    found = search_of_summary(run(zoned("swap"), tmp_path))
    assert found["best"] == {"set": {"tills": 5}}
    assert found["selection"]["procedure"] == "kn"
    assert found["objective"]["after"] > found["objective"]["before"]
    # Review of #367: the KN winner confirms worse than the baseline, so it is not
    # "separated" (clearly better), and the finding says the confirmation did not agree.
    assert found["separated"] is False


def test_kn_rounds_of_huge_values_compute_no_statistics(tmp_path: Path) -> None:
    # Review of #367: summary statistics of a KN round overflowed on 1e308 values, which
    # KN itself handles exactly. With 2 confirmation replications (10 and 11, all 0) the
    # rest of the search sees only zeros.
    document = zoned("huge", high=2, replications=10)
    document["experiments"][0]["replications"] = 2
    found = search_of_summary(run(document, tmp_path))
    assert found["selection"]["procedure"] in ("kn", "top_three")
    assert found["status"] == "feasible"


def test_kn_at_its_cap_names_the_settings_left_and_claims_nothing(tmp_path: Path) -> None:
    # Orchestrator's condition on the cap: every setting of "flat" has mean wait 10 and the
    # paired differences vary, so with a tiny zone KN can neither eliminate nor stop before
    # its cap. The result names the settings still in contention, says there is no
    # guarantee and that it is not a KN selection, and names the remedy.
    found = search_of_summary(run(zoned("flat", "0.000001 s", high=3), tmp_path))
    selection = found["selection"]
    assert selection["procedure"] == "top_three"
    assert selection["guarantee"] is False
    assert selection["reason"] == "replication_cap"
    assert selection["in_contention"] == [0, 1, 2]
    assert selection["statement"] == (
        "No correct-selection guarantee: the selection procedure stopped at its limit of "
        f"{KN_REPLICATION_CAP:,} replications per setting with 3 settings still in contention "
        "(candidates 0, 1, 2, numbered from 0, the starting values), so the best shown is "
        "from the usual confirmation of the best search averages, not a KN selection. A "
        "larger indifference zone lets it finish."
    )


def test_kn_never_observes_past_its_cap(tmp_path: Path) -> None:
    # Review of #367: with n0 = 30 the rounds overshot the cap of 1000 to 1020.
    runner = scripted({0: 0.0, 1: 0.0}, spread=1.0)
    outcome = run_kn([0, 1], 30, 30, 1e-200, 0.05, True, runner)
    assert outcome.capped and outcome.cap == KN_REPLICATION_CAP
    assert max(first + count for _, first, count in runner.calls) == 30 + KN_REPLICATION_CAP


def test_an_undefined_value_kn_never_reaches_is_not_used() -> None:
    # Review of #367: first stages alternate 0 and 1 in opposite order; replication 20
    # (1000 against 0) selects candidate 0, and the NaN at the end of that round is unused.
    def runner(key: int, first: int, count: int) -> dict[int, float]:
        values = {}
        for rep in range(first, first + count):
            if rep < 20:
                values[rep] = float((rep + key) % 2)
            elif rep == 20:
                values[rep] = 1000.0 if key == 0 else 0.0
            else:
                values[rep] = math.nan if rep == first + count - 1 else 0.0
        return values

    assert run_kn([0, 1], 10, 10, 0.5, 0.05, True, runner) == KnOutcome(0)


def test_the_finding_says_when_the_kn_winner_confirms_worse(tmp_path: Path) -> None:
    from test_search import load

    from ithax.findings.rules import find

    document = zoned("swap")
    outcome = run(document, tmp_path)
    assert outcome.summary is not None
    [result] = [
        item for item in find(outcome.summary, load(document)) if item.rule == "optimization_result"
    ]
    assert "clearly better" not in result.text
    assert "the confirmation did not agree" in result.text
