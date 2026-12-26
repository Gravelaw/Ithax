/** How far waits and times in the system spread, from the run's percentiles (issue 819). */
import { describe, expect, it } from "vitest";
import type { Estimate } from "../api/types";
import { spreadRows } from "./spread";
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

describe("how far waits and times spread", () => {
  it("has a row for each measure and option, each value with its range", () => {
    const rows = spreadRows([option("today", seconds(1800, null)), option("more", seconds(600))]);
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
    expect(new Set(rows[2]?.cells)).toEqual(new Set(["not defined"]));
  });

  it("is empty for a run from before the percentiles were kept", () => {
    const metrics: Scenario["metrics"] = [["till.wait.mean", seconds(270)]];
    expect(spreadRows([{ id: "default", metrics }])).toEqual([]);
  });
});
