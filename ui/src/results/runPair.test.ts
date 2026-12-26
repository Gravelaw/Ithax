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

  it("does not set the values of two goals against each other", () => {
    expect(planPair(one, planned({ a: 10 }, 7, "the least y")).sameGoal).toBe(false);
    expect(planPair(one, { ...one, findings: [] }).sameGoal).toBeNull();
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

  it("gives both a unit in common, the difference, and whether the ranges are apart", () => {
    const [wait] = pairs(
      run({ "a.wait.mean": measure(50, 5) }),
      run({ "a.wait.mean": measure(120, 12) }),
    );
    expect(wait?.first).toMatchObject({ mean: "0.833 min", range: "± 0.0833 min" });
    expect(wait?.second).toMatchObject({ mean: "2 min", range: "± 0.2 min" });
    expect(wait?.difference).toEqual({
      mean: "+1.17 min",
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

  it("gives both rates per day when one of the runs is longer than one", () => {
    const [rate] = pairs(
      run({ "a.throughput": measure(1 / 3600, 0, "1/s") }),
      run({ "a.throughput": measure(2 / 3600, 0, "1/s") }, 200_000),
    );
    expect([rate?.first.mean, rate?.second.mean]).toEqual(["24 per day", "48 per day"]);
  });

  it("says how the runs were set up unlike", () => {
    const side = (summary: Summary) => ({ summary, findings: [] });
    const one = { ...run({}), warmup: 0 };
    expect(setupText(side(one), side(one))).toBeNull();
    expect(setupText(side(one), side({ ...one, length: 7200 }))).toBe(
      "The runs differ in their run length (1 h and 2 h).",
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
