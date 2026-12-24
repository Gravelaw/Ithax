/**
 * The estimated time against real runs of the templates (issues 652 and 739).
 * `scripts/run_estimates.py` ran them and recorded their times and, for each pair of run counts,
 * the band of the estimate over the real time; the method and what the bands mean are in
 * `docs/research/m21-run-count.md`. Here the screen's own functions must give those bands on
 * those times, so nothing depends on the speed of the machine the test runs on.
 */
import { describe, expect, it } from "vitest";
import recorded from "../../../tests/fixtures/run_estimates.json";
import { aRun, lineSummary } from "../test/runs";
import { type Batch, estimateSeconds, paceOf } from "./runCount";

const TIMING = { length: 360_000, warmup: 0 };
const START = Date.parse("2026-12-24T10:00:00Z");

/** The recorded runs of a template, by their count of replications. */
interface Times {
  seconds: Partial<Record<string, number[]>>;
  replicating: Partial<Record<string, number[]>>;
  at_once: Partial<Record<string, number>>;
}

function at(seconds: number): string {
  return new Date(START + Math.round(seconds * 1000)).toISOString();
}

/** The estimate for `batches`, as the screen makes it from the `index`th finished run of `runs`. */
function estimated(times: Times, runs: string, index: number, batches: Batch[]): number {
  const seconds = times.seconds[runs]?.[index] ?? Number.NaN;
  const replicating = times.replicating[runs]?.[index] ?? Number.NaN;
  const run = aRun({
    started: at(0),
    ended: at(seconds),
    replicating: {
      started: at(seconds - replicating),
      ended: at(seconds),
      at_once: times.at_once[runs] ?? 0,
    },
  });
  const summary = { ...lineSummary(), ...TIMING, replications: Number(runs) };
  const pace = paceOf(run, summary, recorded.workers, TIMING);
  if (pace === null || pace.start === null) throw new Error("the recorded run gives no pace");
  return estimateSeconds(pace, batches, recorded.workers);
}

function band(ratios: number[]): [number, number] {
  return [Math.min(...ratios), Math.max(...ratios)];
}

/** Estimate over real time for each run of `pace` and each other run of `asked`. */
function ratios(times: Times, pace: string, asked: string): number[] {
  const batches = [{ starts: 1, runs: Number(asked) }];
  return (times.seconds[pace] ?? []).flatMap((_, i) =>
    (times.seconds[asked] ?? []).flatMap((real, j) =>
      pace === asked && i === j ? [] : [estimated(times, pace, i, batches) / real],
    ),
  );
}

describe("the estimated time against real runs of the templates", () => {
  it.each(Object.entries(recorded.bands))("a pace from %s runs is in its band", (pair, limits) => {
    const [pace = "", asked = ""] = pair.split(" to ");
    const found = recorded.templates.flatMap((template) => ratios(template, pace, asked));
    expect(found.length).toBeGreaterThan(0);
    const [low, high] = band(found);
    expect(low).toBeCloseTo(limits[0] ?? 0, 2);
    expect(high).toBeCloseTo(limits[1] ?? 0, 2);
  });

  it("is within a factor of two for every pair of counts and the search (issue 739)", () => {
    for (const [low = 0, high = 0] of [
      ...Object.values(recorded.bands),
      ...recorded.searches.map((search) => search.band),
    ]) {
      expect(low).toBeGreaterThanOrEqual(0.5);
      expect(high).toBeLessThanOrEqual(2);
    }
  });

  it.each(recorded.searches)("the search of $id is in its band", (search) => {
    const batches = search.batches.map(([starts = 0, runs = 0]) => ({ starts, runs }));
    const runs = String(search.pace_runs);
    const times: Times = search.pace;
    const found = (times.seconds[runs] ?? []).flatMap((_, i) =>
      search.seconds.map((real) => estimated(times, runs, i, batches) / real),
    );
    const [low, high] = band(found);
    expect(low).toBeCloseTo(search.band[0] ?? 0, 2);
    expect(high).toBeCloseTo(search.band[1] ?? 0, 2);
  });
});
