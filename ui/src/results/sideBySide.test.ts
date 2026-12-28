/** The key numbers of the options side by side (issue 593). */
import { describe, expect, it } from "vitest";
import type { Estimate } from "../api/types";
import { unitsIn, unitsOf } from "./measureUnits";
import { comparisonOf, differencesFrom, repeatsOf, verdict } from "./sideBySide";
import type { Difference, Scenario } from "./summary";

const estimate = (
  mean: number | null,
  half_width: number | null,
  unit = "1",
  n = 30,
): Estimate => ({
  mean,
  half_width,
  unit,
  n,
});
const option = (id: string, metrics: Record<string, Estimate>): Scenario => ({
  id,
  metrics: Object.entries(metrics),
});
const compared = (scenarios: Scenario[], differences: Difference[] = []) =>
  comparisonOf(scenarios, differences, unitsIn(scenarios));

describe("the comparison of a run's options", () => {
  it("has a row for each measure, its options in one unit and their difference", () => {
    const today = option("today", { "till.wait.mean": estimate(3000, 60, "s") });
    const faster = option("faster", { "till.wait.mean": estimate(4200, 60, "s", 28) });
    faster.metrics.push(["till.utilization", estimate(0.5, 0.01)]);
    const [wait, busy] = compared(
      [today, faster],
      [
        {
          scenario: "faster",
          against: "today",
          metrics: [{ name: "till.wait.mean", estimate: estimate(1200, 90, "s"), separated: true }],
        },
      ],
    );
    expect(wait).toMatchObject({
      words: "till: average wait",
      cells: [
        { mean: "0.833 h", range: "± 0.0167 h", note: null },
        { mean: "1.17 h", range: "± 0.0167 h", note: "from 28 repeat runs" },
      ],
      differences: [{ mean: "+0.333 h", range: "± 0.025 h", note: "told apart" }],
    });
    // One option has no such measure, and no difference of it is known.
    expect(busy?.cells.map(({ mean }) => mean)).toEqual(["not defined", "50%"]);
    expect(busy?.differences.map(({ mean }) => mean)).toEqual(["not defined"]);
    expect(repeatsOf(faster)).toBe(30);
  });

  it.each([
    [0, 0, false, "the same"],
    [0, 0.1, false, "not told apart yet"],
    [0.2, null, false, "not told apart yet"],
    [0.2, 0.1, true, "told apart"],
  ])("says of a difference of %s ± %s how sure it is", (mean, half, separated, words) => {
    expect(verdict(estimate(mean, half), separated)).toBe(words);
  });

  it("marks what says only that nothing happened, in every option", () => {
    const none = {
      "till.reneged": estimate(0, 0),
      "till.availability": estimate(1, 0),
      "till.utilization": estimate(0, 0),
      "exit.count": estimate(0, 0),
      "till.queue_length.mean": estimate(0, 0.1),
    };
    const trivial = (...scenarios: Scenario[]) =>
      compared(scenarios).flatMap(({ metric, isTrivial }) => (isTrivial ? [metric] : []));
    // A station that nothing reached and a sink that nothing left by are news, and so is any
    // other 0: no wait within its target, nobody infected at the end, no stockouts (review).
    const news = {
      "till.wait.within_target": estimate(0, 0),
      "people.infected.final": estimate(0, 0),
      "store.stockouts": estimate(0, 0),
      "door.created": estimate(0, 0),
    };
    expect(trivial(option("a", news))).toEqual([]);
    expect(trivial(option("a", none))).toEqual(["till.reneged", "till.availability"]);
    const some = { ...none, "till.reneged": estimate(2, 0) };
    expect(trivial(option("a", none), option("b", some))).toEqual(["till.availability"]);
  });

  it("leaves out the range that one repeat run has not, and says of equal options so", () => {
    const one = (id: string, high: number) =>
      option(id, {
        "bag.value.max": estimate(high, null, "1", 1),
        "till.reneged": estimate(0, null, "1", 1),
      });
    const [bag, left] = compared(
      [one("slow", 1000), one("fast", 520)],
      [
        {
          scenario: "fast",
          against: "slow",
          metrics: [
            { name: "bag.value.max", estimate: estimate(-480, null, "1", 1), separated: false },
            { name: "till.reneged", estimate: estimate(0, null, "1", 1), separated: false },
          ],
        },
      ],
    );
    expect(bag?.cells).toEqual([
      { mean: "1,000", range: "", note: null },
      { mean: "520", range: "", note: null },
    ]);
    expect(bag?.differences).toEqual([{ mean: "-480", range: "", note: "not told apart yet" }]);
    expect(left).toMatchObject({ isTrivial: true, differences: [{ mean: "the same" }] });
  });

  it("says one repeat run, and gives a share's difference in points", () => {
    const today = option("today", { "till.utilization": estimate(0.5, 0.01) });
    today.metrics.push(["till.wait.mean", estimate(60, null, "s", 1)]);
    const difference = (mean: number, half: number) =>
      compared(
        [today],
        [
          {
            scenario: "faster",
            against: "today",
            metrics: [
              { name: "till.utilization", estimate: estimate(mean, half), separated: true },
            ],
          },
        ],
      )[0]?.differences[0];
    expect(compared([today])[1]?.cells[0]?.note).toBe("from 1 repeat run");
    expect(difference(0.05, 0.01)).toMatchObject({ mean: "+5 points", range: "± 1 point" });
    expect(difference(-0.01, 0.11)).toMatchObject({ mean: "-1 point", range: "± 11 points" });
  });

  it("turns a pair round to compare with any option", () => {
    const pair = (scenario: string, against: string, mean: number | null): Difference => ({
      scenario,
      against,
      metrics: [{ name: "till.wait.mean", estimate: estimate(mean, 1, "s"), separated: true }],
    });
    const pairs = [pair("b", "a", 5), pair("c", "a", 0), pair("c", "b", null)];
    const from = (id: string) =>
      differencesFrom(pairs, id).map(({ scenario, against, metrics }) => [
        scenario,
        against,
        metrics[0]?.estimate.mean,
      ]);
    expect(from("a")).toEqual([
      ["b", "a", 5],
      ["c", "a", 0],
    ]);
    expect(from("b")).toEqual([
      ["a", "b", -5],
      ["c", "b", null],
    ]);
    expect(from("c")).toEqual([
      ["a", "c", 0],
      ["b", "c", null],
    ]);
  });
});

describe("the unit of a time", () => {
  it.each([
    [
      [3000, 4200],
      ["0.833 h", "1.17 h"],
    ],
    [
      [4540, 0, 40],
      ["1.26 h", "0 h", "0.0111 h"],
    ],
    // In hours the last would be 0.0000308 (review).
    [
      [4540, 0.111],
      ["4,540 s", "0.111 s"],
    ],
  ])("is one in which no average of %j is too small to read", (means, shown) => {
    const options = means.map((mean, at) =>
      option(`${at}`, { "till.wait.mean": estimate(mean, 1, "s") }),
    );
    expect(compared(options)[0]?.cells.map(({ mean }) => mean)).toEqual(shown);
  });
});

describe("the unit of a wait and its percentiles", () => {
  it("is the average's, or a smaller one in which each can be read (review)", () => {
    const shown = (...waits: number[]) => {
      const names = ["mean", "p50", "p95", "max"].map((name) => `till.wait.${name}`);
      const units = unitsIn([
        option(
          "today",
          Object.fromEntries(names.map((name, at) => [name, estimate(waits[at] ?? 0, 1, "s")])),
        ),
      ]);
      return names.map((name, at) => units.mean(name, estimate(waits[at] ?? 0, 1, "s")));
    };
    expect(shown(4240, 3920, 9120, 11_100)).toEqual(["1.18 h", "1.09 h", "2.53 h", "3.08 h"]);
    expect(shown(2400, 0, 90_000, 260_000)).toEqual(["40 min", "0 min", "1,500 min", "4,330 min"]);
    expect(shown(4240, 12, 9120, 11_100)).toEqual(["70.7 min", "0.2 min", "152 min", "185 min"]);
  });
});

describe("the unit of a rate", () => {
  it.each([
    [undefined, "30 per hour", "± 1.2 per hour"],
    [86_400, "30 per hour", "± 1.2 per hour"],
    [86_401, "720 per day", "± 28.8 per day"],
  ])("follows the run's length of %s s", (length, mean, range) => {
    const units = unitsOf({ length, scenarios: {} });
    const rate = estimate(30 / 3600, 1.2 / 3600, "1/s");
    expect(units.mean("exit.throughput", rate)).toBe(mean);
    expect(units.range("exit.throughput", rate)).toBe(range);
  });

  it("is per day from one observed day where the load comes and goes (issue 1141)", () => {
    const rate = estimate(30 / 3600, 1.2 / 3600, "1/s");
    const read = (length: number, warmup: number) =>
      unitsOf({ length, warmup, load_period: 86_400, scenarios: {} }).mean("exit.throughput", rate);
    expect(read(86_400, 0)).toBe("720 per day");
    expect(read(86_400, 3600)).toBe("30 per hour");
  });
});
