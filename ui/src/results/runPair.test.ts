/** Two runs beside each other (issue 800). */
import { describe, expect, it } from "vitest";
import type { Estimate, Finding, Summary } from "../api/types";
import { aRun, lineSummary, planSummary } from "../test/runs";
import { comparable, firstMeasures, setupText } from "./CompareRuns";
import { changeOf, measurePairs, planPair, rangesMeet } from "./runPair";
import { scenariosOf } from "./summary";

const goal = (text: string): Finding[] => [
  {
    rule: "optimization_result",
    severity: "info",
    component: null,
    scenario: null,
    text: "",
    evidence: { goal: text },
  },
];
const planned = (variables: Record<string, number>, objective: number, words = "the most x") => ({
  summary: { ...planSummary(), variables, objective },
  findings: goal(words),
});

describe("two plans", () => {
  const one = planned({ a: 10, b: 5, c: 1, gone: 2 }, 100);

  it("lists the decisions that differ, the largest change first, and counts the rest", () => {
    const pair = planPair(one, planned({ a: 11, b: 25, c: 1 + 1e-10, made: 3 }, 140));
    expect(pair.changed.map(({ name }) => name)).toEqual(["b", "made", "gone", "a"]);
    expect(pair.changed.map(changeOf)).toEqual([20, null, null, 1]);
    expect([pair.same, pair.sameGoal]).toEqual([1, true]);
  });

  it("takes a solver's rounding for no difference, and says when a goal has other plans (review)", () => {
    const [first, second] = [
      planned({ a: 33.33333331 }, 93_715.179),
      planned({ a: 33.33333338 }, 93_715.17900000002),
    ];
    const pair = planPair(first, second);
    expect(pair.changed).toEqual([]);
    expect(pair.goalNoise).toBeGreaterThan(1e-10);
    expect(pair.isOneOfMany).toBe(false);
    const warned = { ...second.summary, warnings: [{ code: "W211", message: "" }] };
    expect(planPair(first, { ...second, summary: warned }).isOneOfMany).toBe(true);
  });

  it("does not set the values of two goals against each other", () => {
    expect(planPair(one, planned({ a: 10 }, 7, "the least y")).sameGoal).toBe(false);
    expect(planPair(one, { ...one, findings: [] }).sameGoal).toBeNull();
  });

  it("does not take a goal told in part for the same goal (review)", () => {
    for (const words of [
      "the most of the objective in the model",
      "the least total of cost times ship",
    ]) {
      const [first, second] = [planned({ a: 1 }, 1, words), planned({ a: 1 }, 2, words)];
      expect(planPair(first, second).sameGoal).toBeNull();
    }
  });

  it("compares no decision with a run that found no plan (review)", () => {
    const none = {
      summary: { ...planSummary(), status: "infeasible", objective: null, variables: {} },
      findings: [],
    };
    const pair = planPair(one, none);
    expect([pair.found, pair.changed]).toEqual([[true, false], []]);
  });
});

describe("two simulations", () => {
  const measure = (mean: number | null, half_width: number | null, unit = "s"): Estimate => ({
    mean,
    half_width,
    unit,
    n: 30,
  });
  const run = (metrics: Record<string, Estimate>, length = 3600): Summary => ({
    ...lineSummary(),
    length,
    scenarios: { default: { set: {}, metrics } },
  });
  const pairs = (one: Summary, two: Summary) => {
    const [first, second] = [scenariosOf(one)[0], scenariosOf(two)[0]];
    if (first === undefined || second === undefined) throw new Error("no option");
    return measurePairs([one, first], [two, second]);
  };

  it("gives both in the unit of the page, the difference, and whether the ranges are apart", () => {
    const [wait] = pairs(
      run({ "a.wait.mean": measure(50, 5) }),
      run({ "a.wait.mean": measure(120, 12) }),
    );
    expect(wait?.first).toMatchObject({ mean: "50 s", range: "± 5 s" });
    expect(wait?.second).toMatchObject({ mean: "120 s", range: "± 12 s" });
    expect(wait?.difference).toEqual({
      mean: "+70 s",
      range: "",
      note: "the likely ranges are apart",
    });
  });

  it("claims nothing where ranges overlap, are missing, or a run lacks the measure", () => {
    const rows = pairs(
      run({
        "a.wait.mean": measure(50, 5),
        "b.wait.mean": measure(50, null),
        "c.wait.mean": measure(50, 0),
        "d.wait.mean": measure(50, 1),
        "e.wait.mean": measure(null, null),
      }),
      run({
        "a.wait.mean": measure(58, 4),
        "b.wait.mean": measure(58, 4),
        "c.wait.mean": measure(50, 0),
        "e.wait.mean": measure(3, 1),
        "f.wait.mean": measure(3, 1),
      }),
    );
    expect(rows.map(({ difference }) => difference.note ?? difference.mean)).toEqual([
      "the likely ranges overlap",
      "no likely range to judge it by",
      "the same",
      "not defined",
      "not defined",
      "not defined",
    ]);
    expect(rows.at(-1)?.first.mean).toBe("not in this run");
  });

  it("says that ranges which touch meet", () => {
    expect(rangesMeet(measure(1, 1), measure(3, 1))).toBe(true);
    expect(rangesMeet(measure(1, 1), measure(3.1, 1))).toBe(false);
  });

  it("gives both rates as the page does, by the length of its run", () => {
    const short = run({ "a.throughput": measure(1 / 3600, 0, "1/s") });
    const long = run({ "a.throughput": measure(2 / 3600, 0, "1/s") }, 200_000);
    const read = ([rate]: ReturnType<typeof pairs>) => [rate?.first.mean, rate?.second.mean];
    expect(read(pairs(short, long))).toEqual(["1 per hour", "2 per hour"]);
    expect(read(pairs(long, short))).toEqual(["48 per day", "24 per day"]);
  });

  it("takes a smaller unit where the other would read as nothing (review)", () => {
    const [wait] = pairs(
      run({ "a.wait.mean": measure(7200, 60) }),
      run({ "a.wait.mean": measure(1, 0.1) }),
    );
    expect([wait?.first.mean, wait?.second.mean]).toEqual(["120 min", "0.0167 min"]);
  });

  it("gives the difference of two shares in points, and of two counts in full (review)", () => {
    const [share, count] = pairs(
      run({
        "a.utilization": measure(0.5, 0.01, "1"),
        "a.count": measure(52_490, 0, "1"),
      }),
      run({
        "a.utilization": measure(0.55, 0.01, "1"),
        "a.count": measure(50_001, 0, "1"),
      }),
    );
    expect(share?.difference.mean).toBe("+5 points");
    expect(count?.difference.mean).toBe("-2,489");
  });

  it("takes the last binary figures for no difference, and keeps the unit of the page (review)", () => {
    const [share, wait] = pairs(
      run({ "a.utilization": measure(0.3, 0, "1"), "b.wait.mean": measure(7200, 1) }),
      run({
        "a.utilization": measure(0.1 + 0.2, 0, "1"),
        "b.wait.mean": measure(7300, 1),
        "b.wait.p50": measure(10, 1),
      }),
    );
    expect(share?.difference.mean).toBe("the same");
    expect(wait?.first.mean).toBe("2 h");
  });

  it("tells no difference of rounding where the ranges are not alike either (review)", () => {
    const wait = (mean: number, half: number) => run({ "a.wait.mean": measure(mean, half) });
    const [close] = pairs(wait(300, 12), wait(300 + 1e-13 * 300, 12 + 1e-12));
    expect(close?.difference.mean).toBe("the same");
    const [wider] = pairs(wait(300, 12), wait(300 + 1e-13 * 300, 24));
    expect(wider?.difference).toMatchObject({ mean: "0 min", note: "the likely ranges overlap" });
  });

  it("judges no difference when a run hangs on its step (review)", () => {
    const warned = {
      ...run({ "a.wait.mean": measure(120, 1) }),
      warnings: [{ code: "W212", severity: "warning", message: "", path: "" }],
    };
    const [wait] = pairs(run({ "a.wait.mean": measure(50, 1) }), warned);
    expect(wait?.difference.note).toBe("not judged: see the warning");
  });

  it("says how the runs were set up unlike", () => {
    const side = (summary: Summary) => ({ summary, findings: [] });
    const one = { ...run({}), warmup: 0 };
    expect(setupText(side(one), side(one))).toBeNull();
    expect(setupText(side(one), side({ ...one, length: 7200 }))).toBe(
      "The runs differ in their run length (1 h and 2 h).",
    );
    const near = { ...one, length: 100_000, confidence: 0.95 };
    expect(setupText(side(near), side({ ...near, length: 100_100, confidence: 0.9 }))).toBe(
      "The runs differ in their run length (1.16 d, by a little), confidence level (95% and 90%).",
    );
  });
});

it("shows the waits first, then the time in the system, until measures are chosen", () => {
  const metrics = ["a.utilization", "a.wait.mean", "a.count", "b.wait.mean", "end.cycle_time.mean"];
  const first = firstMeasures([...metrics, ...metrics.map((metric) => `x.${metric}`)]);
  expect(first).toHaveLength(8);
  expect(first.slice(0, 3)).toEqual(["a.wait.mean", "b.wait.mean", "x.a.wait.mean"]);
  expect(first.at(4)).toBe("end.cycle_time.mean");
});

it("offers finished runs of the same kind", () => {
  const plan = aRun({ experiment_id: null });
  expect([comparable(plan, true), comparable(plan, false)]).toEqual([true, false]);
  expect(comparable(aRun(), false)).toBe(true);
  expect(comparable(aRun({ state: "failed" }), false)).toBe(false);
  expect(comparable({ ...plan, chain: { members: [] } }, true)).toBe(false);
});
