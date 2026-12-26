/** What "Waits and times in the system" shows (issue 819): how far each wait and each time in the
 * system spreads, from the run's percentiles. */
import { meanText, rangeText, UNDEFINED } from "./display";
import type { Scenario } from "./summary";

/** Its columns: spec 2 "Percentiles", each statistic's name and heading. */
export const SPREAD = [
  { key: "mean", title: "Average" },
  { key: "p50", title: "Half within" },
  { key: "p90", title: "90% within" },
  { key: "p95", title: "95% within" },
  { key: "max", title: "Longest" },
] as const;

const WHAT = { wait: "wait", cycle_time: "time in the system" } as const;

export interface SpreadRow {
  /** Which wait or time: "till: wait". */
  what: string;
  scenario: string;
  /** Each value with its likely range, in the order of `SPREAD`. */
  cells: string[];
}

/** A row for each wait and time of each option, the options of one measure together; none for a
 * run from before the percentiles were kept. */
export function spreadRows(scenarios: readonly Scenario[]): SpreadRow[] {
  const found = new Map<string, SpreadRow[]>();
  for (const scenario of scenarios) {
    const metrics = new Map(scenario.metrics);
    for (const name of metrics.keys()) {
      const [, block, measure] = /^(.+)\.(wait|cycle_time)\.p50$/.exec(name) ?? [];
      if (block === undefined || measure === undefined) continue;
      const cells = SPREAD.map(({ key }) => {
        const each = `${block}.${measure}.${key}`;
        const estimate = metrics.get(each);
        if (estimate === undefined || estimate.mean === null) return UNDEFINED;
        const { mean, half_width, unit } = estimate;
        const value = meanText(each, mean, unit, half_width);
        return half_width === null ? value : `${value} ${rangeText(each, half_width, unit, mean)}`;
      });
      const what = `${block}: ${WHAT[measure as keyof typeof WHAT]}`;
      found.set(what, [...(found.get(what) ?? []), { what, scenario: scenario.id, cells }]);
    }
  }
  return [...found.values()].flat();
}
