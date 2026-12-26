/**
 * The run count's arithmetic against hand-worked cases (issue 111; research note
 * `docs/research/m21-run-count.md`), the search's from the rules of `ithax.runs.search`.
 */
import { describe, expect, it } from "vitest";
import runCounts from "../../../tests/fixtures/run_counts.json";
import type { Engine, Experiment, Model, Summary } from "../api/types";
import { coffeeShop } from "../test/fakeModel";
import { aRun, lineSummary } from "../test/runs";
import {
  atOnceAt,
  batchesOf,
  type Caveat,
  caveatsOf,
  caveatText,
  countText,
  departuresOf,
  estimateSeconds,
  finishedNewestFirst,
  isSearchSummary,
  paceOf,
  placeOf,
  planText,
  runCountOf,
  runsTogether,
  type SearchPlan,
  type Stage,
  searchPlanOf,
  searchQualifier,
  searchRuns,
  searchText,
  stagePlan,
  suggestsSearch,
  targetOf,
  timingChanged,
  timingOf,
} from "./runCount";

function withParameters(parameters: Model["parameters"], change: Partial<Model> = {}): Model {
  return { ...coffeeShop(), parameters, ...change };
}

/** The line's summary as a run of `length` and `warmup` seconds records it. */
function timed(summary: Summary = lineSummary(), length = 360_000, warmup = 0): Summary {
  return { ...summary, length, warmup };
}

const HUNDRED_HOURS = { length: 360_000, warmup: 0 };

describe("runCountOf", () => {
  it("counts scenarios times repeat runs, one scenario when none is listed", () => {
    expect(runCountOf(coffeeShop(), { id: "base", replications: 30 })).toEqual({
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
    expect(runCountOf(coffeeShop(), two).runs).toBe(10);
  });

  it("takes spec 1's default of 30 when the value is absent or not a count", () => {
    const model = coffeeShop();
    expect(runCountOf(model, { id: "base" }).replications).toBe(30);
    expect(runCountOf(model, { id: "base", replications: "lots" }).replications).toBe(30);
    expect(runCountOf(model, { id: "base", replications: 1 }).replications).toBe(30);
  });

  it("counts the five repeat runs a sketch runs", () => {
    const sketch = { ...coffeeShop(), run: { target: "local", fidelity: "sketch" } };
    expect(runCountOf(sketch, { id: "base", replications: 30 }).runs).toBe(5);
    expect(runCountOf(sketch, { id: "base", replications: 3 }).runs).toBe(3);
  });
});

describe("searchPlanOf, from the rules of ithax.runs.search", () => {
  const integers = {
    tills: { value: 1, type: "integer" as const, min: 1, max: 5 },
    cooks: { value: 2, type: "integer" as const, min: 0, max: 10 },
  };
  const count = (model: Model, experiment: Experiment) => {
    const plan = searchPlanOf(model, experiment);
    return plan === null ? null : searchRuns(runCountOf(model, experiment), plan);
  };

  it("is null without a search", () => {
    expect(searchPlanOf(coffeeShop(), { id: "base" })).toBeNull();
  });

  it("runs every combination when they fit the budget, then confirms the top three", () => {
    // Review r635a: tills 1..5 is 5 candidates × 10, then the baseline and 3 × 30: 170.
    const model = withParameters(integers);
    const experiment = { id: "e", search: { variables: ["tills"] } };
    expect(searchPlanOf(model, experiment)).toEqual({
      combinations: 5,
      exhaustive: true,
      candidates: 5,
      replications: 10,
      confirmation: "top_three",
      confirmed: 4,
      selection: 0,
      constrained: false,
      knRule: false,
    });
    expect(count(model, experiment)).toBe(170);
    // Review r635b: as many combinations as the budget still runs them all.
    const full = { id: "e", search: { variables: ["tills"], budget: 5 } };
    expect(searchPlanOf(model, full)).toMatchObject({ exhaustive: true, candidates: 5 });
    const short = { id: "e", search: { variables: ["tills"], budget: 4 } };
    expect(searchPlanOf(model, short)).toMatchObject({ exhaustive: false, candidates: 4 });
  });

  it("asks for at most the budget's candidates past it, with spec 1's defaults", () => {
    // 55 combinations, over the budget of 50: 50 × 10 + 4 × 30 = 620.
    const model = withParameters(integers);
    const plan = searchPlanOf(model, { id: "e", search: { objective: "o" } });
    expect(plan).toMatchObject({ combinations: 55, exhaustive: false, candidates: 50 });
    expect(count(model, { id: "e", search: {} })).toBe(620);
  });

  it("says a continuous range when a variable is not an integer: 620 runs planned", () => {
    // Review r635a: a continuous search with the defaults showed 530, and runs 620.
    const model = withParameters({ speed: { value: 1, type: "number", min: 0.5, max: 2 } });
    expect(searchPlanOf(model, { id: "e", search: {} })?.combinations).toBeNull();
    expect(count(model, { id: "e", search: {} })).toBe(620);
  });

  it("confirms only the baseline of a single combination", () => {
    const model = withParameters({ tills: { value: 1, type: "integer", min: 1, max: 1 } });
    const experiment = { id: "e", replications: 2, search: { replications: 2 } };
    expect(searchPlanOf(model, experiment)?.confirmed).toBe(1);
    expect(count(model, experiment)).toBe(4);
  });

  it("confirms KN's choice with an indifference zone, no constraints and 2 to 500 settings", () => {
    const model = withParameters(integers);
    const experiment = { id: "e", search: { variables: ["tills"], indifference_zone: 1 } };
    // Reviews r635b and r635c: the plan is the search stage, KN's first stage (every
    // candidate again), then the baseline and KN's choice: 50 + 50 + 60, said "about".
    expect(searchPlanOf(model, experiment)).toMatchObject({
      confirmation: "kn",
      confirmed: 2,
      selection: 50,
    });
    expect(count(model, experiment)).toBe(160);
    // tills 1..2, 40 repeat runs: 2 × 10 + 2 × 10 + 2 × 40 = 120.
    const two = withParameters({ tills: { value: 1, type: "integer", min: 1, max: 2 } });
    const forty = { id: "e", replications: 40, search: { indifference_zone: 1 } };
    expect(count(two, forty)).toBe(120);
    // With every default: 50 × 10 twice, then 2 × 30.
    const all = withParameters({ speed: { value: 1, type: "number", min: 0.5, max: 2 } });
    expect(count(all, { id: "e", search: { indifference_zone: 1 } })).toBe(1060);
    // Constraints, a sketch or more than 500 settings keep the top three.
    const constrained = { ...model, constraints: [{ metric: "m", op: "<=", value: 1 }] };
    expect(searchPlanOf(constrained, experiment)?.confirmation).toBe("top_three");
    const sketch = { ...model, run: { target: "local", fidelity: "sketch" } };
    expect(searchPlanOf(sketch, experiment)?.confirmation).toBe("top_three");
    const wide = { id: "e", search: { indifference_zone: 1, budget: 501 } };
    expect(
      searchPlanOf(withParameters({ x: integers.tills, y: { ...integers.cooks, max: 200 } }), wide),
    ).toMatchObject({ candidates: 501, confirmation: "top_three" });
  });

  it("confirms the baseline and up to 20 of a front of several objectives", () => {
    const model = withParameters(integers);
    const experiment = { id: "e", search: { objectives: ["a", "b"] } };
    expect(searchPlanOf(model, experiment)).toMatchObject({ confirmation: "front", confirmed: 21 });
    expect(count(model, experiment)).toBe(50 * 10 + 21 * 30);
  });

  it("runs a sketch's search with five repeat runs a stage", () => {
    const model = withParameters(integers, { run: { target: "local", fidelity: "sketch" } });
    // 5 candidates × 5, then 4 × 5.
    expect(count(model, { id: "e", search: { variables: ["tills"] } })).toBe(45);
  });

  it("searches each scenario on its own", () => {
    const model = withParameters(integers);
    const experiment = {
      id: "e",
      scenarios: [
        { id: "a", set: {} },
        { id: "b", set: {} },
      ],
      search: { variables: ["tills"] },
    };
    expect(count(model, experiment)).toBe(2 * 170);
  });
});

describe("the pace of the last run", () => {
  it("takes the finished runs of the same experiment, the newest first", () => {
    const runs = [
      aRun({ run_id: "old", ended: "2026-11-08T10:00:00Z" }),
      aRun({ run_id: "new", ended: "2026-11-09T10:00:00Z" }),
      aRun({ run_id: "other", experiment_id: "peak", ended: "2026-11-10T10:00:00Z" }),
      aRun({ run_id: "failed", state: "failed", ended: "2026-11-11T10:00:00Z" }),
    ];
    expect(finishedNewestFirst(runs, "base", HERE).map((run) => run.run_id)).toEqual([
      "new",
      "old",
    ]);
    expect(finishedNewestFirst(runs, "none", HERE)).toEqual([]);
  });

  const HERE = { target: "local", host: null };
  const MINUTE = { started: "2026-11-08T10:00:00Z", ended: "2026-11-08T10:01:00Z" };
  /** A run of a minute whose replications ran from 10:00:10 to `ended`, `at_once` at a time. */
  const replicating = (at_once: number | null, ended: string | null = "2026-11-08T10:00:50Z") =>
    aRun({ ...MINUTE, replicating: { started: "2026-11-08T10:00:10Z", ended, at_once } });
  const once = (runs: number) => [{ starts: 1, runs }];

  it("is its replications' time over the rounds they ran in, beside its start", () => {
    // Issue 739: 20 s to start and end, then 30 runs, 4 at once, in 40 s: 8 rounds of 5 s.
    const pace = paceOf(replicating(4), timed(), 4, HUNDRED_HOURS);
    expect(pace).toEqual({ start: 20, perRun: 5, atOnce: 4 });
    if (pace === null) return;
    expect(estimateSeconds(pace, once(30))).toBe(60);
    expect(estimateSeconds(pace, once(60))).toBe(20 + 15 * 5);
    // Two runs go at once, five take two rounds.
    expect(estimateSeconds(pace, once(2))).toBe(25);
    expect(estimateSeconds(pace, once(5))).toBe(30);
    // Two runs, both at once, though 4 could: each took the 40 s.
    const two = { ...timed(), replications: 2 };
    expect(paceOf(replicating(4), two, 4, HUNDRED_HOURS)?.perRun).toBe(40);
  });

  it("divides nothing by the workers for an engine that runs one replication at a time", () => {
    const pace = paceOf(replicating(null), timed(), 4, HUNDRED_HOURS);
    expect(pace).toEqual({ start: 20, perRun: 40 / 30, atOnce: 1 });
    if (pace === null) return;
    expect(estimateSeconds(pace, once(60))).toBeCloseTo(100);
    // One run alone, as a system dynamics run of one scenario: four take four rounds.
    const single = paceOf(replicating(null), { ...timed(), replications: 1 }, 4, HUNDRED_HOURS);
    expect(single && estimateSeconds(single, once(4))).toBe(20 + 4 * 40);
  });

  it("follows the service's workers when they change", () => {
    // 30 runs in 40 s: 8 rounds of 5 s on 4 workers, 30 of 4/3 s on one.
    const more = paceOf(replicating(4), timed(), 8, HUNDRED_HOURS);
    expect(more && estimateSeconds(more, once(60))).toBe(20 + 8 * 5);
    const one = paceOf(replicating(1), timed(), 4, HUNDRED_HOURS);
    expect(one && estimateSeconds(one, once(30))).toBeCloseTo(20 + (8 * 40) / 30);
  });

  it.each([
    // The review of pull request 746 (P1): 1 s before and 1 s after the replications.
    { runs: 96, cores: 32, workers: 4, seconds: 32, rounds: 3 },
    { runs: 128, cores: 64, workers: 4, seconds: 302, rounds: 2 },
    { runs: 96, cores: 2, workers: 8, seconds: 482, rounds: 48 },
  ])("says the last run's time again for $runs runs on a host of $cores cores", (row) => {
    const at = (seconds: number) =>
      new Date(Date.parse(MINUTE.started) + seconds * 1000).toISOString();
    const run = aRun({
      target: "remote",
      host: "me@big",
      started: at(0),
      ended: at(row.seconds),
      replicating: { started: at(1), ended: at(row.seconds - 1), at_once: row.cores },
    });
    const summary = { ...timed(), replications: row.runs };
    const pace = paceOf(run, summary, row.workers, HUNDRED_HOURS);
    if (pace === null) throw new Error("no pace");
    expect(estimateSeconds(pace, once(row.runs))).toBeCloseTo(row.seconds);
    const perRun = (row.seconds - 2) / row.rounds;
    expect(estimateSeconds(pace, once(row.runs + 1))).toBeCloseTo(row.seconds + perRun);
    // A search there: each candidate's runs go on the host's cores too.
    const search = [
      { starts: 5, runs: 10 },
      { starts: 4, runs: 30 },
    ];
    const each = (count: number) => 2 + perRun * Math.ceil(count / row.cores);
    expect(estimateSeconds(pace, search)).toBeCloseTo(5 * each(10) + 4 * each(30));
  });

  it("is of a run where the next one goes", () => {
    const local = aRun({ run_id: "LOCAL" });
    const big = aRun({ run_id: "BIG", target: "remote", host: "me@big" });
    const small = aRun({ run_id: "SMALL", target: "remote", host: "me@small" });
    const unknown = aRun({ run_id: "UNKNOWN", target: null, host: null });
    const at = (target: string | undefined, host: string | null) => {
      const model: Model = { ...coffeeShop(), run: target && { target, fidelity: "standard" } };
      const place = placeOf(targetOf(model), host);
      return finishedNewestFirst([local, big, small, unknown], "base", place).map((r) => r.run_id);
    };
    expect(at("local", "me@big")).toEqual(["LOCAL"]);
    expect(at(undefined, null)).toEqual(["LOCAL"]);
    expect(at("remote", "me@big")).toEqual(["BIG"]);
    expect(at("remote", "me@other")).toEqual([]);
    expect(at("remote", null)).toEqual([]);
  });

  it("says how many go at a time where the next run goes", () => {
    // Issue 749: here the service's workers, on the host what the newest run there recorded.
    const there = { target: "remote", host: "me@big" };
    const older = replicating(16);
    expect(atOnceAt(HERE, 4, [replicating(32)], true)).toBe(4);
    expect(atOnceAt(HERE, null, [replicating(32)], true)).toBeNull();
    expect(atOnceAt(there, 4, [replicating(32), older], true)).toBe(32);
    // A search or a run from before issue 739 records nothing; the one before it may.
    expect(atOnceAt(there, 4, [aRun({ replicating: null }), older], true)).toBe(16);
    expect(atOnceAt(there, 4, [], true)).toBeNull();
  });

  it("keeps to the most that the engine runs at once (issue 821)", () => {
    // One process of a large population, with 4 workers: 30 repeat runs took 40 s in 30 rounds.
    const run = replicating(1);
    const large = aRun({
      ...run,
      replicating: run.replicating && { ...run.replicating, at_most: 1 },
    });
    expect(atOnceAt(HERE, 4, [large], true)).toBe(1);
    const pace = paceOf(large, timed(), 4, HUNDRED_HOURS);
    expect(pace).toEqual({ start: 20, perRun: 40 / 30, atOnce: 1 });
    expect(pace && estimateSeconds(pace, [{ starts: 1, runs: 60 }])).toBeCloseTo(100);
  });

  it("gives no number for an engine that runs its replications one after another", () => {
    // Issue 748: what the newest run recorded, here as on the host, and with none the engine.
    const there = { target: "remote", host: "me@big" };
    expect(atOnceAt(there, 4, [replicating(null), replicating(16)], true)).toBeNull();
    expect(atOnceAt(HERE, 4, [replicating(null), replicating(4)], true)).toBeNull();
    expect(atOnceAt(HERE, 4, [replicating(4)], false)).toBe(4);
    const older = aRun({ replicating: null });
    for (const runs of [[], [older]]) {
      expect(atOnceAt(HERE, 4, runs, true)).toBe(4);
      expect(atOnceAt(HERE, 4, runs, false)).toBeNull();
      expect(atOnceAt(HERE, 4, runs, null)).toBeNull();
    }
  });

  it("knows from the engines listed whether a domain's runs go together", () => {
    const engine = (domain: string, parallel_modes: string[], name = domain): Engine => ({
      name,
      version: "1",
      domains: [domain],
      component_types: [],
      hardware: [],
      parallel_modes,
      licence: "MIT",
      invocation: "in-process",
    });
    const engines = [engine("process", ["replications"]), engine("agent", [])];
    expect(runsTogether(engines, "process")).toBe(true);
    expect(runsTogether(engines, "agent")).toBe(false);
    expect(runsTogether(engines, "chain")).toBeNull();
    expect(runsTogether([], undefined)).toBeNull();
    // A second engine of a domain: the one the model names, or the domain's default, decides.
    const two = [...engines, engine("process", [], "other")];
    expect(runsTogether(two, "process", "process")).toBe(true);
    expect(runsTogether(two, "process", "other")).toBe(false);
    expect(runsTogether(two, "process")).toBeNull();
  });

  it("counts a start for each candidate a search runs", () => {
    const count = { scenarios: 2, replications: 30, runs: 60 };
    expect(batchesOf(count, null)).toEqual([{ starts: 1, runs: 60 }]);
    const plan: SearchPlan = {
      combinations: 5,
      exhaustive: true,
      candidates: 5,
      replications: 10,
      confirmation: "kn",
      confirmed: 2,
      selection: 50,
      constrained: false,
      knRule: true,
    };
    const batches = batchesOf(count, plan);
    expect(batches).toEqual([
      { starts: 10, runs: 10 },
      { starts: 10, runs: 10 },
      { starts: 4, runs: 30 },
    ]);
    expect(batches.reduce((runs, batch) => runs + batch.starts * batch.runs, 0)).toBe(
      searchRuns(count, plan),
    );
    // 24 starts of 2 s; 20 tens of 3 rounds and 4 thirties of 8, 1 s a round.
    const pace = { start: 2, perRun: 1, atOnce: 4 };
    expect(estimateSeconds(pace, batches)).toBe(48 + 20 * 3 + 4 * 8);
  });

  it("scales the whole of a run that did not record its replications' times", () => {
    // 30 runs on 4 workers in 60 s: each run took 60 × 4 ÷ 30 = 8 s.
    const run = aRun(MINUTE);
    const pace = { start: null, perRun: 8, atOnce: 4 };
    expect(paceOf(run, timed(), 4, HUNDRED_HOURS)).toEqual(pace);
    expect(paceOf({ ...run, replicating: null }, timed(), 4, HUNDRED_HOURS)).toEqual(pace);
    // Times that do not end, end before they start, last longer than the run or are no times.
    for (const ended of [null, "2026-11-08T10:00:05Z", "2026-11-08T10:05:00Z", "soon"]) {
      expect(paceOf(replicating(4, ended), timed(), 4, HUNDRED_HOURS)).toEqual(pace);
    }
    // Two runs on 4 workers in 60 s ran at once: each took 60 s, not 120 s.
    const two = { ...timed(), replications: 2 };
    expect(paceOf(run, two, 4, HUNDRED_HOURS)?.perRun).toBe(60);
    // Two scenarios of 30: 60 runs on 4 workers in 60 s: 4 s each.
    const scenarios = { default: {}, peak: {} };
    expect(paceOf(run, { ...timed(), scenarios }, 4, HUNDRED_HOURS)?.perRun).toBe(4);
    // 60 runs at 8 s on 4 workers: 120 s; fewer runs than workers all run at once.
    expect(estimateSeconds(pace, once(60))).toBe(120);
    expect(estimateSeconds(pace, once(2))).toBe(8);
    expect(estimateSeconds(pace, [{ starts: 3, runs: 20 }])).toBe(120);
  });

  it("is not read from a search's run, another length or warm-up, or what cannot be read", () => {
    const run = aRun();
    expect(paceOf(run, { ...timed(), search: {} }, 4, HUNDRED_HOURS)).toBeNull();
    expect(paceOf(aRun({ ended: null }), timed(), 4, HUNDRED_HOURS)).toBeNull();
    expect(paceOf(run, { replications: "x" }, 4, HUNDRED_HOURS)).toBeNull();
    // Review r635a: a run of 100 h said how long one of 1,000 h takes.
    expect(paceOf(run, timed(), 4, { length: 3_600_000, warmup: 0 })).toBeNull();
    expect(paceOf(run, timed(), 4, { length: 360_000, warmup: 3_600 })).toBeNull();
    // A run from before the summary recorded its length cannot say.
    expect(paceOf(run, lineSummary(), 4, HUNDRED_HOURS)).toBeNull();
    // Review r635b: a search over listed scenarios writes `searches`.
    expect(paceOf(run, { ...timed(), searches: {} }, 4, HUNDRED_HOURS)).toBeNull();
    expect(isSearchSummary({ ...timed(), searches: {} })).toBe(true);
    expect(isSearchSummary(timed())).toBe(false);
  });

  it("says the length or warm-up changed only when the run recorded both and they differ", () => {
    // Review r635b: a run from before the summary recorded them is not "changed".
    expect(timingChanged(timed(), { length: 3_600_000, warmup: 0 })).toBe(true);
    expect(timingChanged(timed(), { length: 360_000, warmup: 60 })).toBe(true);
    expect(timingChanged(timed(), HUNDRED_HOURS)).toBe(false);
    expect(timingChanged(lineSummary(), { length: 3_600_000, warmup: 0 })).toBe(false);
    expect(timingChanged(timed(), { length: null, warmup: 0 })).toBe(false);
    // Review r635c: a summary with a length and no warm-up records neither.
    const { warmup: _, ...lengthOnly } = timed(lineSummary(), 360_000, 0);
    expect(timingChanged(lengthOnly, { length: 3_600_000, warmup: 0 })).toBe(false);
  });

  it("reads the experiment's length and warm-up in seconds", () => {
    expect(timingOf({ id: "e", length: "100 h", warmup: "30 min" })).toEqual({
      length: 360_000,
      warmup: 1_800,
    });
    expect(timingOf({ id: "e", length: "2 d" })).toEqual({ length: 172_800, warmup: 0 });
    expect(timingOf({ id: "e", length: "long", warmup: 5 })).toEqual({
      length: null,
      warmup: null,
    });
  });
});

describe("the words", () => {
  it("says the count, and the workers when they are known, at most the runs", () => {
    const count = { scenarios: 2, replications: 30, runs: 60 };
    expect(countText(count, 8)).toBe("2 scenarios × 30 repeat runs = 60 runs, up to 8 at a time");
    expect(countText({ scenarios: 1, replications: 2, runs: 2 }, 8)).toBe(
      "1 scenario × 2 repeat runs = 2 runs, up to 2 at a time",
    );
    expect(countText(count, null)).toBe("2 scenarios × 30 repeat runs = 60 runs");
  });

  const plan = (change: Partial<SearchPlan>): SearchPlan => ({
    combinations: 121,
    exhaustive: false,
    candidates: 50,
    replications: 10,
    confirmation: "top_three",
    confirmed: 4,
    selection: 0,
    constrained: false,
    knRule: false,
    ...change,
  });

  it("says a search's plan, and the stages that can change it", () => {
    const count = { scenarios: 2, replications: 30, runs: 60 };
    // In each scenario: 50 × 10 + 4 × 30 = 620; two scenarios: 1,240.
    expect(searchText(count, plan({}))).toBe(
      "A search of 121 combinations, at most 50 candidates × 10 repeat runs, then the " +
        "baseline and the best 3 × 30 repeat runs confirm, in each of 2 scenarios",
    );
    expect(planText(count, plan({}), 8)).toBe("Planned: 1,240 runs, up to 8 at a time");
    expect(caveatText(caveatsOf(plan({})))).toBe(
      "The confirmation can add groups of 3; Optuna can stop sooner when settings repeat; " +
        "settings with no value for the objective are not run again.",
    );
    // Review r635e: the constraint clause only with constraints, KN past 500 settings only
    // when Optuna can stop short, and more groups only past the first confirmation.
    expect(caveatsOf(plan({ constrained: true })).at(-1)?.text).toBe(
      "settings that break a constraint are not confirmed",
    );
    // Review r635f: KN can run past 500 candidates planned, every combination run or not,
    // when undefined objectives or Optuna's stop leave 500 or fewer to compare.
    const wide = plan({ knRule: true, candidates: 501, exhaustive: true, combinations: 501 });
    expect(departuresOf(wide)).toEqual(["kn_if_short", "groups_more", "undefined_fewer"]);
    expect(caveatsOf(wide)[0]?.text).toBe(
      "KN can run if the search compares 500 settings or fewer",
    );
    expect(departuresOf({ ...wide, candidates: 500 })).not.toContain("kn_if_short");
    const fourOnly = plan({ candidates: 4, exhaustive: true, combinations: 4 });
    expect(caveatsOf(fourOnly).map((caveat) => caveat.text)).toEqual([
      "settings with no value for the objective are not run again",
    ]);
    const one = { ...count, scenarios: 1 };
    const kn = plan({ combinations: null, confirmation: "kn", confirmed: 2, selection: 500 });
    expect(searchText(one, kn)).toBe(
      "A search of a continuous range, at most 50 candidates × 10 repeat runs, then KN runs " +
        "each candidate 10 times more, and the baseline and its choice × 30 repeat runs confirm",
    );
    expect(planText(one, kn, null)).toBe("Planned: 1,060 runs");
    expect(caveatsOf(kn).map((caveat) => caveat.text)).toEqual([
      "KN can run more, up to 1,000 repeat runs a setting",
      "KN confirms only the baseline when it chooses it",
      "the confirmation can add groups of 3",
      "Optuna can stop sooner when settings repeat",
      "settings with no value for the objective are not run again",
    ]);
    // KN's cap is 10 × the search's repeat runs past 100 of them (ranking.KN_REPLICATION_CAP).
    expect(caveatsOf({ ...kn, replications: 150 })[0]?.text).toBe(
      "KN can run more, up to 1,500 repeat runs a setting",
    );
    const front = plan({ confirmation: "front", confirmed: 21 });
    expect(searchText(one, front)).toBe(
      "A search of 121 combinations, at most 50 candidates × 10 repeat runs, then the " +
        "baseline and up to 20 candidates of the front × 30 repeat runs confirm",
    );
    expect(planText(one, front, null)).toBe("Up to 1,130 runs");
    expect(caveatsOf(front)).toEqual([]);
    expect(caveatText([])).toBe("");
    // Every combination of one, confirmed alone: 2 + 2 runs, all at once on 8 workers.
    const single = plan({
      combinations: 1,
      exhaustive: true,
      candidates: 1,
      replications: 2,
      confirmed: 1,
    });
    const two = { scenarios: 1, replications: 2, runs: 2 };
    expect(searchText(two, single)).toBe(
      "A search of every one of the 1 combination × 2 repeat runs, then the baseline × 2 " +
        "repeat runs confirms",
    );
    expect(planText(two, single, 8)).toBe("Planned: 4 runs, up to 4 at a time");
    expect(caveatsOf(single).map((caveat) => caveat.text)).not.toContain(
      "Optuna can stop sooner when settings repeat",
    );
    expect(searchQualifier(plan({}))).toBe("planned");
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

describe("the service's plan and runs for the reviewers' cases (tests/fixtures/run_counts.json)", () => {
  // Reviews r635a to r635d, rule 8: the Python test writes the service's plan
  // (`planned_replications`) and its runs by stage for each case, and fails when this file
  // is stale. Here the interface's plan must equal the service's, a front's "up to" no
  // fewer than its runs, and the caveats must name every stage whose runs differ.
  type Stages = Record<Stage | "plain", number>;
  const cases = runCounts.cases as unknown as {
    case: string;
    model: Model;
    experiment: string;
    plan: Stages;
    departures: string[];
    runs: Stages;
    taken: string[];
  }[];
  const shown = (model: Model, id: string) => {
    const experiment = model.experiments?.find((item) => item.id === id) as Experiment;
    const count = runCountOf(model, experiment);
    const plan = searchPlanOf(model, experiment);
    if (plan === null) {
      const stages = { search: 0, selection: 0, confirmation: 0, plain: count.runs };
      return { stages, plan, caveats: [] as Caveat[] };
    }
    return { stages: { ...stagePlan(count, plan), plain: 0 }, plan, caveats: caveatsOf(plan) };
  };
  const STAGES: readonly Stage[] = ["search", "selection", "confirmation"];

  it.each(cases)("$case: the plan is the service's", ({ model, experiment, plan }) => {
    expect(shown(model, experiment).stages).toEqual(plan);
  });

  it.each(cases)(
    "$case: the departures taken explain the runs",
    ({ model, experiment, plan, runs, taken, departures }) => {
      // Review r635g: each stage's difference from the plan is explained by a departure the run
      // took (read from the search's own result), of the right direction, and every departure
      // taken was among those planned.
      const figure = shown(model, experiment);
      if (figure.plan === null) {
        expect(runs).toEqual(plan);
        return;
      }
      if (searchQualifier(figure.plan) === "up to") {
        for (const stage of STAGES) expect(runs[stage]).toBeLessThanOrEqual(plan[stage]);
        return;
      }
      for (const key of taken) expect(departures, key).toContain(key);
      const caveats = figure.caveats.filter((caveat) => taken.includes(caveat.key));
      const more = new Set(caveats.flatMap((caveat) => caveat.more));
      const fewer = new Set(caveats.flatMap((caveat) => caveat.fewer));
      for (const stage of STAGES) {
        if (runs[stage] > plan[stage]) expect(more.has(stage), `more ${stage}`).toBe(true);
        if (runs[stage] < plan[stage]) expect(fewer.has(stage), `fewer ${stage}`).toBe(true);
      }
    },
  );

  it.each(cases)("$case: the departures are the service's", ({ model, experiment, departures }) => {
    // Review r635f, rule 8: the service decides which departures can apply; the interface's
    // must be the same, in every case.
    const figure = shown(model, experiment);
    expect(figure.caveats.map((caveat) => caveat.key).sort()).toEqual(departures);
  });

  it("holds the reviewers' cases, with runs both short of and past the plan", () => {
    expect(cases.map((item) => item.case)).toEqual([
      "plain",
      "top three",
      "sketch",
      "two scenarios",
      "pareto",
      "late",
      "kn default",
      "kn baseline best",
      "kn three scenarios",
      "kn exhaustive",
      "kn optuna",
      "optuna stops early",
      "nan candidate",
      "kn to its cap",
      "late, many groups",
      "optuna far short",
      "system dynamics",
      "kn after optuna stops short",
      "kn after an undefined objective",
      "kn with constraints",
      "kn in a sketch",
      "kn with one candidate",
      "few feasible",
      "budget 500",
      "budget 501",
      "budget 501 with constraints",
      "budget 501 in a sketch",
      "budget 1",
    ]);
    const total = (stages: Stages) =>
      stages.search + stages.selection + stages.confirmation + stages.plain;
    const off = cases.map((item) => total(item.runs) - total(item.plan));
    expect(off.some((difference) => difference < 0)).toBe(true);
    expect(off.some((difference) => difference > 0)).toBe(true);
  });
});
