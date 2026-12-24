/**
 * The estimated time against real runs of the templates (issue 652). `scripts/run_estimates.py`
 * ran them and recorded the times and, for each pair of run counts, the band of the estimate
 * over the real time; the method and what the bands mean are in
 * `docs/research/m21-run-count.md`. Here the screen's own functions must give those bands on
 * those times, so nothing depends on the speed of the machine the test runs on.
 */
import { describe, expect, it } from "vitest";
import recorded from "../../../tests/fixtures/run_estimates.json";
import { aRun, lineSummary } from "../test/runs";
import { estimateSeconds, secondsPerRun } from "./runCount";

const TIMING = { length: 360_000, warmup: 0 };
const START = Date.parse("2026-12-24T10:00:00Z");

/** The estimate for `asked` runs, as the screen makes it from a finished run of `runs`. */
function estimated(seconds: number, runs: number, asked: number): number {
  const run = aRun({
    started: new Date(START).toISOString(),
    ended: new Date(START + Math.round(seconds * 1000)).toISOString(),
  });
  const summary = { ...lineSummary(), ...TIMING, replications: runs };
  const perRun = secondsPerRun(run, summary, recorded.workers, TIMING);
  if (perRun === null) throw new Error("the recorded run gives no pace");
  return estimateSeconds(perRun, asked, recorded.workers);
}

function band(ratios: number[]): number[] {
  return [Math.min(...ratios), Math.max(...ratios)];
}

/** Estimate over real time for each run of `pace` and each other run of `asked`. */
function ratios(seconds: Partial<Record<string, number[]>>, pace: string, asked: string): number[] {
  return (seconds[pace] ?? []).flatMap((made, i) =>
    (seconds[asked] ?? []).flatMap((real, j) =>
      pace === asked && i === j ? [] : [estimated(made, Number(pace), Number(asked)) / real],
    ),
  );
}

describe("the estimated time against real runs of the templates", () => {
  it.each(Object.entries(recorded.bands))("a pace from %s runs is in its band", (pair, limits) => {
    const [pace = "", asked = ""] = pair.split(" to ");
    const found = recorded.templates.flatMap((template) => ratios(template.seconds, pace, asked));
    expect(found.length).toBeGreaterThan(0);
    const [low = 0, high = 0] = band(found);
    expect(low).toBeCloseTo(limits[0] ?? 0, 2);
    expect(high).toBeCloseTo(limits[1] ?? 0, 2);
  });

  it.each(recorded.searches)("the search of $id is in its band", (search) => {
    const found = search.pace_seconds.flatMap((made) =>
      search.seconds.map((real) => estimated(made, search.pace_runs, search.planned_runs) / real),
    );
    const [low = 0, high = 0] = band(found);
    expect(low).toBeCloseTo(search.band[0] ?? 0, 2);
    expect(high).toBeCloseTo(search.band[1] ?? 0, 2);
  });
});
