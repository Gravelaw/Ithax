/** How far waits and times in the system spread, from the run's percentiles (issue 819). */
import { describe, expect, it } from "vitest";
import type { Estimate } from "../api/types";
import { unitsIn } from "./measureUnits";
import { spreadOf } from "./spread";
import type { Scenario } from "./summary";

const seconds = (mean: number | null, half: number | null = 6): Estimate => ({
  mean,
  half_width: half,
  unit: "s",
  n: 30,
});
const option = (id: string, longest: Estimate): Scenario => ({
  id,
  metrics: [
    ["till.wait.mean", seconds(270)],
    ["till.wait.p50", seconds(146)],
    ["till.wait.p90", seconds(725)],
    ["till.wait.p95", seconds(975)],
    ["till.wait.max", longest],
    ["exit.cycle_time.p50", seconds(null, null)],
  ],
});

const spreads = (scenarios: Scenario[]) => spreadOf(scenarios, unitsIn(scenarios));

describe("how far waits and times spread", () => {
  it("has a row for each measure and option, each value with its range", () => {
    const { rows, columns } = spreads([
      option("today", seconds(1800, null)),
      option("more", seconds(600)),
    ]);
    expect(rows.map(({ what, scenario }) => [what, scenario])).toEqual([
      ["till: wait", "today"],
      ["till: wait", "more"],
      ["exit: time in the system", "today"],
      ["exit: time in the system", "more"],
    ]);
    expect(rows[0]?.cells).toEqual([
      "4.5 min ± 0.1 min",
      "2.43 min ± 0.1 min",
      "12.1 min ± 0.1 min",
      "16.3 min ± 0.1 min",
      "30 min",
    ]);
    expect(rows[2]?.cells).toEqual(["–", "not defined", "–", "–", "–"]);
    expect(columns).toHaveLength(5);
  });

  it("has the share within a target where a measure has one", () => {
    const today = option("today", seconds(600));
    today.metrics.push(["till.wait.within_target", { ...seconds(0.8, 0.02), unit: "1" }]);
    const { rows, columns } = spreads([today]);
    expect(columns.at(-1)?.title).toBe("Within the target");
    expect(rows.map(({ cells }) => cells.at(-1))).toEqual(["80% ± 2%", "–"]);
  });

  it("has the time between two places that a block measures (issue 1172)", () => {
    const metrics: Scenario["metrics"] = [["served.time.p50", seconds(270)]];
    expect(spreads([{ id: "default", metrics }]).rows.map(({ what }) => what)).toEqual([
      "served: time between the two places",
    ]);
  });

  it("is empty for a run from before the percentiles were kept", () => {
    const metrics: Scenario["metrics"] = [["till.wait.mean", seconds(270)]];
    expect(spreads([{ id: "default", metrics }]).rows).toEqual([]);
  });
});
