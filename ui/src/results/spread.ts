/** What "Waits and times in the system" shows (issue 819): how far each wait and each time in the
 * system spreads, from the run's percentiles. */
import type { Estimate } from "../api/types";
import { ownerWords, UNDEFINED } from "./display";
import type { Units } from "./measureUnits";
import type { Scenario } from "./summary";

/** Its columns: spec 2 "Percentiles", each statistic's name and heading. */
export const SPREAD = [
  { key: "mean", title: "Average" },
  { key: "p50", title: "Half within" },
  { key: "p90", title: "90% within" },
  { key: "p95", title: "95% within" },
  { key: "max", title: "Longest" },
  { key: "within_target", title: "Within the target" },
] as const;

const WHAT = {
  wait: "wait",
  cycle_time: "time in the system",
  time: "time between the two places",
} as const;

type Column = (typeof SPREAD)[number];

export interface SpreadRow {
  /** Which wait or time: "till: wait". */
  what: string;
  scenario: string;
  /** Each value with its likely range, in the order of the columns; a dash where the measure has
   * no such value, as without a target. */
  cells: string[];
}

/** A row for each wait and time of each option, the options of one measure together, and the
 * columns that any of them has; no row for a run from before the percentiles were kept. */
export function spreadOf(
  scenarios: readonly Scenario[],
  units: Units,
): {
  rows: SpreadRow[];
  columns: Column[];
} {
  const names = new Set(scenarios.flatMap(({ metrics }) => metrics.map(([name]) => name)));
  const columns = SPREAD.filter(({ key }) => [...names].some((name) => name.endsWith(`.${key}`)));
  const found = new Map<string, SpreadRow[]>();
  for (const scenario of scenarios) {
    const metrics = new Map(scenario.metrics);
    for (const name of metrics.keys()) {
      const [, block, measure] = /^(.+)\.(wait|cycle_time|time)\.p50$/.exec(name) ?? [];
      if (block === undefined || measure === undefined) continue;
      const cells = columns.map(({ key }) => {
        const each = `${block}.${measure}.${key}`;
        return cellText(each, metrics.get(each), units);
      });
      const what = `${ownerWords(block)}: ${WHAT[measure as keyof typeof WHAT]}`;
      found.set(what, [...(found.get(what) ?? []), { what, scenario: scenario.id, cells }]);
    }
  }
  return { rows: [...found.values()].flat(), columns };
}

function cellText(name: string, estimate: Estimate | undefined, units: Units): string {
  if (estimate === undefined) return "–";
  if (estimate.mean === null) return UNDEFINED;
  const value = units.mean(name, estimate);
  return estimate.half_width === null ? value : `${value} ${units.range(name, estimate)}`;
}
