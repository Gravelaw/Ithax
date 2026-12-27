/**
 * Runs and summaries for the component tests of the Run monitor and Results (AKS-138),
 * shaped as the service gives them (spec 3 "A run as the run endpoints show it"; spec 1
 * "Run folder and results"; spec 2 for `search` and a solution).
 */
import type { Finding, Run, Summary } from "../api/types";

export const RID = "20261108T101502-K3QX7A";

export function aRun(change: Partial<Run> = {}): Run {
  return {
    run_id: RID,
    project_id: "p1",
    experiment_id: "base",
    engine: { name: "simpy", version: "4.1.2" },
    target: "local",
    host: "workshop",
    state: "done",
    fraction: 1,
    message: "",
    created: "2026-11-08T10:15:02.000Z",
    started: "2026-11-08T10:15:02.100Z",
    ended: "2026-11-08T10:15:05.000Z",
    error: null,
    ...change,
  };
}

/** The three-machine line at the M8 values (seed 12345), shortened to the metrics used. */
export function lineSummary(): Summary {
  return {
    model: "Three-machine line",
    experiment: "base",
    fidelity: "standard",
    fidelity_label: "Standard: 30 replications of 100 h, 95% confidence",
    replications: 30,
    confidence: 0.95,
    scenarios: {
      default: {
        set: {},
        metrics: {
          "cut.utilization": { mean: 0.6, half_width: 0.004, unit: "1", n: 30 },
          "cut.wait.mean": { mean: 108, half_width: 9, unit: "s", n: 30 },
          "weld.utilization": { mean: 0.901, half_width: 0.011, unit: "1", n: 30 },
          "weld.wait.mean": { mean: 941.5, half_width: 125.4, unit: "s", n: 30 },
          "exit.throughput": { mean: 0.00833, half_width: 0.0001, unit: "1/s", n: 30 },
          "model.wip.mean": { mean: 12.4, half_width: null, unit: "1", n: 30 },
        },
      },
    },
    differences: [],
    warnings: [],
  };
}

export const LINE_FINDINGS: Finding[] = [
  {
    rule: "bottleneck",
    severity: "info",
    component: "weld",
    scenario: "default",
    text: "weld is the bottleneck: busy 90% of the time, with an average wait of 15.7 min.",
    evidence: { "weld.utilization": 0.901, "weld.wait.mean": 941.5 },
  },
  {
    rule: "not_enough_runs",
    severity: "warning",
    component: null,
    scenario: "default",
    text: "The estimate of the average wait at weld is still uncertain: 15.7 min plus or minus 2.09 min. About 60 repeat runs would be needed for a 10% interval.",
    evidence: {},
  },
];

/** Two scenarios, for the differences and the bars side by side. */
export function optionsSummary(): Summary {
  const one = lineSummary();
  const scenarios = one.scenarios as Record<string, unknown>;
  return {
    ...one,
    scenarios: {
      default: scenarios.default,
      // The faster option's own wait: the default's 941.5 s less the paired 300 s.
      faster: (() => {
        const base = scenarios.default as { set: unknown; metrics: Record<string, unknown> };
        const wait = base.metrics["weld.wait.mean"] as Record<string, unknown>;
        return {
          ...base,
          metrics: { ...base.metrics, "weld.wait.mean": { ...wait, mean: 641.5 } },
        };
      })(),
    },
    differences: [
      {
        scenario: "faster",
        against: "default",
        metrics: {
          "weld.wait.mean": { mean: -300, half_width: 50, unit: "s", n: 30, separated: true },
          "weld.utilization": { mean: 0, half_width: 0.01, unit: "1", n: 30, separated: false },
        },
      },
    ],
  };
}

/** The machine-count search (spec 2): tills 1 to 3, the best 2. */
export function searchSummary(): Summary {
  const metrics = (wait: number, busy: number, n: number) => ({
    "till.wait.mean": { mean: wait, half_width: wait / 10, unit: "s", n },
    "till.utilization": { mean: busy, half_width: 0.01, unit: "1", n },
  });
  return {
    model: "Coffee shop",
    experiment: "base",
    fidelity: "standard",
    fidelity_label: "Standard: 30 replications of 200 h, 95% confidence",
    replications: 30,
    confidence: 0.95,
    scenarios: { default: { set: { tills: 2 }, metrics: metrics(14.7, 0.375, 30) } },
    differences: [],
    warnings: [],
    search: {
      status: "feasible",
      best: { set: { tills: 2 } },
      objective: { metric: "till.wait.mean", before: 270, after: 14.7 },
      separated: true,
      selection: {
        procedure: "top_three",
        guarantee: false,
        reason: "no_indifference_zone",
        statement: "No correct-selection guarantee: the search gives no indifference zone.",
      },
      candidates: [
        { set: { tills: 1 }, metrics: metrics(270, 0.75, 30), feasible: true, confirmed: true },
        { set: { tills: 2 }, metrics: metrics(14.7, 0.375, 30), feasible: true, confirmed: true },
        { set: { tills: 3 }, metrics: metrics(1.5, 0.25, 10), feasible: false, confirmed: false },
      ],
    },
  };
}

/**
 * A Pareto search (spec 2 "Several objectives: a Pareto search"; issue 350): the coffee shop
 * by wait and utilization, its front tills 1 to 3, worst wait first.
 */
export function paretoSummary(): Summary {
  const summary = searchSummary();
  const point = (tills: number, wait: number, busy: number) => ({
    set: { tills },
    metrics: {
      "till.wait.mean": { mean: wait, half_width: wait / 10, unit: "s", n: 30 },
      "till.utilization": { mean: busy, half_width: 0.01, unit: "1", n: 30 },
    },
  });
  Object.assign(summary.search as Record<string, unknown>, {
    method: "exhaustive",
    tried: 3,
    separated: false,
    selection: undefined,
    objectives: [
      { id: "wait", metric: "till.wait.mean", sense: "minimize" },
      { id: "busy", metric: "till.utilization", sense: "maximize" },
    ],
    front: [point(1, 270, 0.75), point(2, 14.7, 0.375), point(3, 1.5, 0.25)],
    front_truncated: false,
    front_basis:
      "Non-dominated on confirmed means of 30 replications each; means are estimates, so a point near another may swap places in a rerun with another seed.",
  });
  return summary;
}

export const SEARCH_FINDINGS: Finding[] = [
  {
    rule: "optimization_result",
    severity: "info",
    component: null,
    scenario: null,
    text: "Best found: tills 2. The average wait at till improved from 4.5 min to 14.7 s. It is clearly better than the next best setting tried.",
    evidence: {},
  },
];

/** The product mix (spec 2): 24 chairs, 14 tables, 2,200. */
/** A plan with a trade-off front of two objectives (spec 2 "Several objectives"; issue 349). */
export function frontSummary(): Summary {
  return {
    ...planSummary(),
    model: "Two goals",
    objective: 0,
    variables: { x: 0, y: 2 },
    trade_off: {
      method: "epsilon_constraint",
      objectives: ["objective", "y_goal"],
      constraints: [
        { reach: { tight: true, slack: 0 }, room: { tight: false, slack: 4 } },
        { reach: { tight: true, slack: 0 }, room: { tight: false, slack: 2.5 } },
        { reach: { tight: false, slack: 2 }, room: { tight: true, slack: 0 } },
      ],
      front: [
        { objective: 3, y_goal: 0, variables: { x: 3, y: 0 } },
        { objective: 1.5, y_goal: 0.5, variables: { x: 1.5, y: 0.5 } },
        { objective: 0, y_goal: 2, variables: { x: 0, y: 2 } },
      ],
    },
  };
}

/** A plan's finding, as the service words it (spec 4 `optimization_result`; issue 693). */
export const PLAN_FINDINGS: Finding[] = [
  {
    rule: "optimization_result",
    severity: "info",
    component: null,
    scenario: null,
    text: "The best plan reaches a goal of 1,040,444.375; no other plan within these limits does better, for the rules as entered. 67 of 816 decisions are not at 0, and 26 of 66 limits are fully used.",
    evidence: {},
  },
];

/**
 * A plan the size of OR-Library's cap41 (issue 693): 16 warehouses and 50 customers, 67
 * decisions not at 0, one of the others at a solver's noise, and 66 limits.
 */
export function networkSummary(): Summary {
  const variables: Record<string, number> = {};
  for (let w = 1; w <= 16; w += 1) variables[`open[w${w}]`] = w <= 13 ? 1 : 0;
  for (let w = 1; w <= 16; w += 1) {
    for (let c = 1; c <= 50; c += 1) {
      const used = w <= 13 && (c % 13 === w - 1 || (w === 1 && c <= 4));
      variables[`ship[w${w},c${c}]`] = used ? 100 * c + w / 8 : 0;
    }
  }
  variables["ship[w16,c50]"] = 4.37e-12;
  const constraints = Object.fromEntries(
    Array.from({ length: 66 }, (_, at) => [
      `limit[${at + 1}]`,
      { tight: at < 26, slack: at < 26 ? 0 : 1234.5678, dual: null },
    ]),
  );
  return { ...planSummary(), model: "cap41", objective: 1040444.375, variables, constraints };
}

export function planSummary(): Summary {
  return {
    model: "Product mix",
    status: "optimal",
    objective: 2200,
    variables: { chairs: 24, tables: 14 },
    constraints: {
      wood: { tight: true, slack: 0, dual: 1 },
      labour: { tight: true, slack: 0, dual: 4 },
    },
    fidelity_label: "Standard",
    warnings: [],
  };
}

/** The warning of a run whose step is too long, as `summary.json` holds it. */
export const STEP_WARNING = {
  code: "W212",
  severity: "warning",
  component: null,
  path: "/experiments/0/time_step",
  message: "The results depend on the step (Euler, step 1/4 d).",
  hint: "Divide the experiment's 'time_step' by 40.",
};
