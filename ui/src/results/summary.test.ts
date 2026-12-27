/** Reading `summary.json` (spec 1, spec 2) for the Results screen, defensively. */
import { describe, expect, it } from "vitest";
import {
  aRun,
  frontSummary,
  lineSummary,
  optionsSummary,
  paretoSummary,
  planSummary,
  RID,
  STEP_WARNING,
  searchSummary,
} from "../test/runs";
import {
  answerOf,
  differencesOf,
  estimateOf,
  footerOf,
  keyNumbersOf,
  kindOf,
  metricsOf,
  NO_WARRANTY,
  PLAN_NO_WARRANTY,
  partialText,
  scenariosOf,
  searchOf,
  solutionOf,
  tradeOffOf,
  warningsOf,
} from "./summary";

describe("the run's warnings (issue 1017)", () => {
  it("are read defensively, and W211 and W201 are left to the findings", () => {
    expect(warningsOf({})).toEqual([]);
    const { hint: _, ...bare } = STEP_WARNING;
    const odd = [null, { code: 1, message: "x" }, { code: "W1" }];
    const found = warningsOf({
      warnings: [
        ...odd,
        STEP_WARNING,
        { ...STEP_WARNING, code: "W211" },
        { ...STEP_WARNING, code: "W201" },
        { ...bare, path: 1 },
      ],
    });
    expect(found).toEqual([STEP_WARNING, { ...bare, path: "", hint: null }]);
  });
});

describe("the answer of a model solved once that is no plan (issue 604)", () => {
  it("is every key its engine gave, as text, and none for a plan", () => {
    const depots = { model: "D", status: "feasible", depot: "b", total_distance: 4, warnings: [] };
    expect(kindOf(depots)).toBe("answer");
    expect(answerOf(depots)).toEqual([
      ["depot", "b"],
      ["total distance", "4"],
    ]);
    const long = { ...depots, objective: 4, stops: "x".repeat(400) };
    expect(kindOf(long)).toBe("answer");
    expect(answerOf(long).at(-1)?.[1]).toHaveLength(301);
    expect(answerOf(long, 400).at(-1)?.[1]).toHaveLength(400);
    expect(kindOf({ ...planSummary(), status: "infeasible" })).toBe("optimization");
    expect(kindOf({ status: "infeasible" })).toBe("optimization");
  });
});

describe("summary.json", () => {
  it("tells the run kinds apart", () => {
    expect(kindOf(lineSummary())).toBe("process");
    expect(kindOf(searchSummary())).toBe("search");
    expect(kindOf(planSummary())).toBe("optimization");
  });

  it("reads estimates of spec 1's shape only", () => {
    expect(estimateOf({ mean: 1, half_width: null, unit: "s", n: 2 })).toEqual({
      mean: 1,
      half_width: null,
      unit: "s",
      n: 2,
    });
    expect(estimateOf({ mean: "1", half_width: 0, unit: "s", n: 2 })).toBeNull();
    expect(estimateOf({ mean: 1, half_width: 0, unit: 1, n: 2 })).toBeNull();
    expect(estimateOf([1])).toBeNull();
    expect(metricsOf({ a: { mean: 1, half_width: 0, unit: "1", n: 1 }, b: 3 })).toHaveLength(1);
    expect(metricsOf(null)).toEqual([]);
  });

  it("reads scenarios and their differences in order", () => {
    const scenarios = scenariosOf(optionsSummary());
    expect(scenarios.map((scenario) => scenario.id)).toEqual(["default", "faster"]);
    expect(scenarios[0]?.metrics.map(([name]) => name)).toContain("weld.wait.mean");
    expect(scenariosOf({ scenarios: { odd: 3 } })).toEqual([{ id: "odd", metrics: [] }]);
    expect(scenariosOf(planSummary())).toEqual([]);
    const [difference] = differencesOf(optionsSummary());
    expect(difference?.scenario).toBe("faster");
    expect(difference?.metrics.map((item) => [item.name, item.separated])).toEqual([
      ["weld.wait.mean", true],
      ["weld.utilization", false],
    ]);
    expect(
      differencesOf({ differences: [3, { scenario: 1 }, { scenario: "a", against: "b" }] }),
    ).toEqual([{ scenario: "a", against: "b", metrics: [] }]);
    expect(differencesOf({})).toEqual([]);
  });

  it("reads every trial of a search, the best marked", () => {
    const search = searchOf(searchSummary());
    expect(search?.metric).toBe("till.wait.mean");
    expect(search?.variables).toEqual(["tills"]);
    expect(
      search?.trials.map((trial) => [trial.index, trial.best, trial.feasible, trial.confirmed]),
    ).toEqual([
      [0, false, true, true],
      [1, true, true, true],
      [2, false, false, false],
    ]);
    expect(search?.after).toBe(14.7);
    // #85: a summary written before it has no method or count.
    expect([search?.method, search?.tried]).toEqual(["", null]);
    const infeasible = searchSummary();
    (infeasible.search as Record<string, unknown>).status = "infeasible";
    expect(searchOf(infeasible)?.trials.some((trial) => trial.best)).toBe(false);
    expect(searchOf(searchSummary())?.selection).toBe(
      "No correct-selection guarantee: the search gives no indifference zone.",
    );
    expect(searchOf({ search: { objective: { metric: "m" } } })?.selection).toBeNull();
    expect(searchOf({ search: { objective: { metric: 3 } } })).toBeNull();
    expect(
      searchOf({
        search: { objective: { metric: "m" }, candidates: [3, { set: { constructor: 1 } }] },
      }),
    ).toEqual({
      status: "",
      method: "",
      tried: null,
      metric: "m",
      before: null,
      after: null,
      separated: false,
      selection: null,
      rate: "1/h",
      variables: ["constructor"],
      trials: [
        {
          index: 1,
          set: { constructor: 1 },
          objective: null,
          feasible: false,
          confirmed: false,
          best: false,
        },
      ],
      front: null,
    });
  });

  it("reads an optimization's solution", () => {
    expect(solutionOf(planSummary())).toEqual({
      status: "optimal",
      objective: 2200,
      variables: [
        ["chairs", 24],
        ["tables", 14],
      ],
      limits: [
        { name: "wood", tight: true, slack: 0, dual: 1 },
        { name: "labour", tight: true, slack: 0, dual: 4 },
      ],
    });
    // An integer or nonlinear program has no duals: `null`, or none at all (issue 415).
    expect(solutionOf({ constraints: { a: { tight: false, slack: 2, dual: null } } })).toEqual(
      expect.objectContaining({ limits: [{ name: "a", tight: false, slack: 2, dual: null }] }),
    );
    expect(solutionOf({ constraints: { a: 3 } })).toEqual({
      status: "",
      objective: null,
      variables: [],
      limits: [],
    });
  });

  it("gives every footer item", () => {
    expect(footerOf(lineSummary(), aRun())).toEqual([
      "Model: Three-machine line",
      `Run: ${RID}`,
      "Fidelity: Standard: 30 replications of 100 h, 95% confidence",
      "Replications: 30 · Confidence: 95%",
      "Engine: simpy 4.1.2",
      NO_WARRANTY,
    ]);
    expect(NO_WARRANTY).toBe("Simulation results are estimates and carry no warranty.");
    const plan = footerOf(planSummary(), aRun({ engine: { name: "highs", version: null } }));
    expect(plan[3]).toBe("Replications and confidence: not replicated");
    expect(plan[4]).toBe("Engine: highs");
    // An optimization is the solver's answer, not an estimate (issue 426).
    expect(plan[5]).toBe(PLAN_NO_WARRANTY);
    expect(PLAN_NO_WARRANTY).toBe(
      "Results are the solver's answer to the model as written and carry no warranty.",
    );
    const bare = footerOf({}, aRun({ engine: null }));
    expect(bare[0]).toBe("Model: not recorded");
    expect(bare[2]).toBe("Fidelity: not recorded");
    expect(bare[4]).toBe("Engine: not recorded");
  });
});

describe("a run stopped before its end (issue 813)", () => {
  const stopped = (finished: Record<string, number>) => ({
    ...lineSummary(),
    partial: { finished },
  });

  it("says how many repeat runs its results are from, and what that does to them", () => {
    expect(partialText(lineSummary())).toBeNull();
    expect(partialText({ ...lineSummary(), partial: { finished: 12 } })).toBeNull();
    expect(partialText(stopped({ default: 12 }))).toBe(
      "This run was stopped before its end. These results are from 12 of its 30 repeat runs. " +
        "Repeat runs that take less time to work out finish first, so the averages can lean " +
        "towards them.",
    );
    const two = partialText(stopped({ today: 30, faster: 0 }));
    expect(two).toContain("30 of its 60 repeat runs (today: 30 of 30, faster: 0 of 30)");
    expect(two).toContain("An option with none finished is not shown.");
  });

  it("counts them in the footer", () => {
    const line = (finished: Record<string, number>) => footerOf(stopped(finished), aRun())[3];
    expect(line({ default: 12 })).toBe("Replications: 12 of 30 · Confidence: 95%");
    expect(line({ today: 30, faster: 4 })).toBe("Replications: 4 to 30 of 30 · Confidence: 95%");
  });
});

describe("tradeOffOf", () => {
  it("reads the front's objectives and points in order (issue 351)", () => {
    expect(tradeOffOf(frontSummary())).toEqual({
      method: "epsilon_constraint",
      objectives: ["objective", "y_goal"],
      units: [null, null],
      points: [
        {
          values: [3, 0],
          halfWidths: [null, null],
          proven: true,
          limits: [
            { name: "reach", tight: true, slack: 0, dual: null },
            { name: "room", tight: false, slack: 4, dual: null },
          ],
          variables: [
            ["x", 3],
            ["y", 0],
          ],
        },
        {
          values: [1.5, 0.5],
          halfWidths: [null, null],
          proven: true,
          limits: [
            { name: "reach", tight: true, slack: 0, dual: null },
            { name: "room", tight: false, slack: 2.5, dual: null },
          ],
          variables: [
            ["x", 1.5],
            ["y", 0.5],
          ],
        },
        {
          values: [0, 2],
          halfWidths: [null, null],
          proven: true,
          limits: [
            { name: "reach", tight: false, slack: 2, dual: null },
            { name: "room", tight: true, slack: 0, dual: null },
          ],
          variables: [
            ["x", 0],
            ["y", 2],
          ],
        },
      ],
      basis: null,
      truncated: false,
      rate: "1/h",
      likes: [],
      stopped: 0,
    });
  });

  it("is null without a trade-off, and skips a point with a value missing", () => {
    expect(tradeOffOf(planSummary())).toBeNull();
    const summary = frontSummary();
    (summary.trade_off as { front: unknown[] }).front.push({ objective: 1 });
    expect(tradeOffOf(summary)?.points).toHaveLength(3);
  });
});

describe("a search's front (issue 400)", () => {
  it("reads the objectives by metric, each point's means, half-widths and setting", () => {
    const front = searchOf(paretoSummary())?.front;
    expect(front?.method).toBe("exhaustive");
    expect(front?.objectives).toEqual(["till.wait.mean", "till.utilization"]);
    expect(front?.units).toEqual(["s", "1"]);
    expect(front?.points.map((point) => point.variables)).toEqual([
      [["tills", 1]],
      [["tills", 2]],
      [["tills", 3]],
    ]);
    expect(front?.points[1]?.values).toEqual([14.7, 0.375]);
    expect(front?.points[1]?.halfWidths).toEqual([1.47, 0.01]);
    expect(front?.basis).toMatch(/^Non-dominated on confirmed means of 30 replications/);
    expect(front?.truncated).toBe(false);
  });

  it("is null for a search with one objective, and skips a point missing a mean", () => {
    expect(searchOf(searchSummary())?.front).toBeNull();
    const summary = paretoSummary();
    const search = summary.search as { front: unknown[]; front_truncated: boolean };
    search.front.push({ set: { tills: 4 }, metrics: {} });
    search.front_truncated = true;
    const front = searchOf(summary)?.front;
    expect(front?.points).toHaveLength(3);
    expect(front?.truncated).toBe(true);
  });
});

describe("the key numbers of a line that finishes batches (issue 820)", () => {
  const measure = (mean: number) => ({ mean, half_width: 0, unit: "1", n: 30 });
  const words = (count: number, items: number) =>
    keyNumbersOf({
      id: "default",
      metrics: [
        ["arrivals.created", measure(1440)],
        ["exit.throughput", measure(1)],
        ["exit.count", measure(count)],
        ["exit.items", measure(items)],
        ["oven.state.idle", measure(0.5)],
      ],
    }).map(([, name]) => name);

  it("say that each batch counts as one, and how many items are inside", () => {
    expect(words(100, 1400)).toEqual([
      "arrivals: items created",
      "exit: throughput, a batch or assembly as one",
      "exit: items finished, a batch or assembly as one",
      "exit: items finished, inside batches too",
    ]);
  });

  it("give one count where every item finishes on its own", () => {
    expect(words(1400, 1400)).toEqual([
      "arrivals: items created",
      "exit: throughput",
      "exit: items finished",
    ]);
  });
});
