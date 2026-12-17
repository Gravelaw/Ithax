/**
 * The run count's arithmetic against hand-worked cases (issue 111; research note
 * `docs/research/m21-run-count.md`).
 */
import { describe, expect, it } from "vitest";
import type { Model } from "../api/types";
import { coffeeShop } from "../test/fakeModel";
import { aRun, lineSummary } from "../test/runs";
import {
  countText,
  estimateSeconds,
  lastFinished,
  runCountOf,
  searchCountOf,
  searchRuns,
  searchText,
  secondsPerRun,
  suggestsSearch,
} from "./runCount";

function withParameters(parameters: Model["parameters"]): Model {
  return { ...coffeeShop(), parameters };
}

describe("runCountOf", () => {
  it("counts scenarios times repeat runs, one scenario when none is listed", () => {
    expect(runCountOf({ id: "base", replications: 30 })).toEqual({
      scenarios: 1,
      replications: 30,
      runs: 30,
    });
    const two = {
      id: "e",
      replications: 5,
      scenarios: [
        { id: "a", set: {} },
        { id: "b", set: {} },
      ],
    };
    expect(runCountOf(two).runs).toBe(10);
  });

  it("takes spec 1's default of 30 when the value is absent or not a count", () => {
    expect(runCountOf({ id: "base" }).replications).toBe(30);
    expect(runCountOf({ id: "base", replications: "lots" }).replications).toBe(30);
    expect(runCountOf({ id: "base", replications: 1 }).replications).toBe(30);
  });
});

describe("searchCountOf", () => {
  it("is null without a search", () => {
    expect(searchCountOf(coffeeShop(), { id: "base" })).toBeNull();
  });

  it("multiplies each integer variable's settings, with spec 1's defaults", () => {
    const model = withParameters({
      tills: { value: 1, type: "integer", min: 1, max: 5 },
      cooks: { value: 2, type: "integer", min: 0, max: 10 },
    });
    expect(searchCountOf(model, { id: "e", search: { objective: "o" } })).toEqual({
      combinations: 55,
      budget: 50,
      replications: 10,
    });
    const listed = { id: "e", search: { variables: ["tills"], budget: 8, replications: 4 } };
    expect(searchCountOf(model, listed)).toEqual({ combinations: 5, budget: 8, replications: 4 });
  });

  it("says a continuous range when a variable is not an integer", () => {
    const model = withParameters({
      tills: { value: 1, type: "integer", min: 1, max: 5 },
      speed: { value: 1, type: "number", min: 0.5, max: 2 },
    });
    expect(searchCountOf(model, { id: "e", search: {} })?.combinations).toBeNull();
  });
});

describe("the pace of the last run", () => {
  it("takes the newest finished run of the same experiment", () => {
    const runs = [
      aRun({ run_id: "old", ended: "2026-11-08T10:00:00Z" }),
      aRun({ run_id: "new", ended: "2026-11-09T10:00:00Z" }),
      aRun({ run_id: "other", experiment_id: "peak", ended: "2026-11-10T10:00:00Z" }),
      aRun({ run_id: "failed", state: "failed", ended: "2026-11-11T10:00:00Z" }),
    ];
    expect(lastFinished(runs, "base")?.run_id).toBe("new");
    expect(lastFinished(runs, "none")).toBeNull();
  });

  it("is its duration times the workers over its runs", () => {
    // 30 runs on 4 workers in 60 s: each run took 60 × 4 ÷ 30 = 8 s.
    const run = aRun({ started: "2026-11-08T10:00:00Z", ended: "2026-11-08T10:01:00Z" });
    expect(secondsPerRun(run, lineSummary(), 4)).toBe(8);
    // 60 runs at 8 s on 4 workers: 120 s.
    expect(estimateSeconds(8, 60, 4)).toBe(120);
    // Fewer runs than workers: they all run at once.
    expect(estimateSeconds(8, 2, 4)).toBe(8);
  });

  it("is not read from a search's run", () => {
    const run = aRun();
    expect(secondsPerRun(run, { ...lineSummary(), search: {} }, 4)).toBeNull();
    expect(secondsPerRun(aRun({ ended: null }), lineSummary(), 4)).toBeNull();
    expect(secondsPerRun(run, { replications: "x" }, 4)).toBeNull();
  });
});

describe("the words", () => {
  it("says the count, and the workers when they are known", () => {
    const count = { scenarios: 2, replications: 30, runs: 60 };
    expect(countText(count, 8)).toBe("2 scenarios × 30 repeat runs = 60 runs, up to 8 at a time");
    expect(countText({ scenarios: 1, replications: 2, runs: 2 }, 8)).toBe(
      "1 scenario × 2 repeat runs = 2 runs, up to 2 at a time",
    );
    expect(countText(count, null)).toBe("2 scenarios × 30 repeat runs = 60 runs");
  });

  it("says a search's runs at most, with the confirmation", () => {
    const count = { scenarios: 2, replications: 30, runs: 60 };
    const search = { combinations: 121, budget: 50, replications: 10 };
    // In each scenario: 50 × 10 + 30 = 530; two scenarios: 1,060.
    expect(searchRuns(count, search)).toBe(1060);
    expect(searchText(count, search, 8)).toBe(
      "A search over 121 combinations of the parameters searched: at most 50 candidates × " +
        "10 repeat runs, then 30 repeat runs to confirm the best in each of 2 scenarios = " +
        "at most 1,060 runs, up to 8 at a time",
    );
    expect(searchText({ ...count, scenarios: 1 }, { ...search, combinations: null }, null)).toBe(
      "A search over a continuous range of the parameters searched: at most 50 candidates × " +
        "10 repeat runs, then 30 repeat runs to confirm the best = at most 530 runs",
    );
  });
});

describe("suggestsSearch", () => {
  const count = { scenarios: 2, replications: 30, runs: 60 };
  it("points to a search past the run time limit or past 20 scenarios", () => {
    expect(suggestsSearch(count, false, 601, 600)).toBe(true);
    expect(suggestsSearch(count, false, 600, 600)).toBe(false);
    expect(suggestsSearch(count, false, null, 600)).toBe(false);
    expect(suggestsSearch({ ...count, scenarios: 21 }, false, null, 600)).toBe(true);
    expect(suggestsSearch({ ...count, scenarios: 20 }, false, null, 600)).toBe(false);
  });

  it("does not when a search is already set", () => {
    expect(suggestsSearch({ ...count, scenarios: 40 }, true, 6000, 600)).toBe(false);
  });
});
