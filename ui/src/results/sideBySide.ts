/**
 * The key numbers as one table (issue 593): a row for each measure, a column for each option, and
 * what the options after the first differ from another by.
 */
import type { Estimate } from "../api/types";
import { plural } from "../components/counts";
import { UNDEFINED } from "./display";
import type { Units } from "./measureUnits";
import { type Difference, keyNumbersOf, type Scenario } from "./summary";

/** Where 0 says only that nothing happened: nobody waited or left, nothing was thrown away. Any
 * other 0 is an answer, as no stockouts, or nobody infected at the end, are. */
const NOTHING = /\.(wait\.mean|queue_length\.(mean|max)|reneged|discarded)$/;
const FULL = /\.(availability|scheduled_fraction)$/;

export interface Cell {
  mean: string;
  /** "± 2.09 min", or "" without one: no estimate, or a single repeat run. */
  range: string;
  /** What else is to be said: fewer repeat runs than the option's, or how sure a difference is. */
  note: string | null;
}

export interface Row {
  metric: string;
  words: string;
  cells: Cell[];
  differences: Cell[];
  /** Whether it is the same in every option and says only that nothing happened. */
  isTrivial: boolean;
}

const NONE: Cell = { mean: UNDEFINED, range: "", note: null };

/** Whether every repeat run gave the same: a single one has no range to say so. */
function isExact({ half_width, n }: Estimate): boolean {
  return half_width === 0 || n === 1;
}

function isTrivial(metric: string, estimate: Estimate): boolean {
  if (!isExact(estimate)) return false;
  return FULL.test(metric) ? estimate.mean === 1 : estimate.mean === 0 && NOTHING.test(metric);
}

/** How sure a difference is: one that is exactly 0 in every repeat run is none at all. */
export function verdict(estimate: Estimate, separated: boolean): string {
  if (estimate.mean === 0 && isExact(estimate)) return "the same";
  return separated ? "told apart" : "not told apart yet";
}

/** The repeat runs behind an option's numbers: the most that any of them has. */
export function repeatsOf({ metrics }: Scenario): number {
  return Math.max(0, ...metrics.map(([, { n }]) => n));
}

export function comparisonOf(
  scenarios: readonly Scenario[],
  differences: readonly Difference[],
  units: Units,
): Row[] {
  const options = scenarios.map((scenario) => ({
    repeats: repeatsOf(scenario),
    found: new Map(keyNumbersOf(scenario).map(([metric, , estimate]) => [metric, estimate])),
  }));
  const measures = new Map(
    scenarios.flatMap((scenario) =>
      keyNumbersOf(scenario).map(([metric, words]) => [metric, words]),
    ),
  );
  const compared = differences.map(
    ({ metrics }) => new Map(metrics.map((item) => [item.name, item])),
  );
  return [...measures].map(([metric, words]): Row => {
    const estimates = options.map(({ found }) => found.get(metric));
    return {
      metric,
      words,
      cells: options.map(({ found, repeats }) => {
        const estimate = found.get(metric);
        if (estimate === undefined) return NONE;
        const isLess = estimate.n < repeats;
        return {
          mean: units.mean(metric, estimate),
          range: estimate.half_width === null ? "" : units.range(metric, estimate),
          note: isLess ? `from ${plural(estimate.n, "repeat run")}` : null,
        };
      }),
      differences: compared.map((metrics) => {
        const item = metrics.get(metric);
        if (item === undefined || item.estimate.mean === null) return NONE;
        const note = verdict(item.estimate, item.separated);
        if (note === "the same") return { mean: note, range: "", note: null };
        return {
          mean: units.difference(metric, item.estimate),
          range:
            item.estimate.half_width === null ? "" : units.differenceRange(metric, item.estimate),
          note,
        };
      }),
      isTrivial: estimates.every((each) => each === undefined || isTrivial(metric, each)),
    };
  });
}

/** The differences of the other options from the option `against`, in the options' order: a pair
 * that the run holds the other way round is turned. */
export function differencesFrom(differences: readonly Difference[], against: string): Difference[] {
  return differences.flatMap((pair) => {
    if (pair.against === against) return [pair];
    if (pair.scenario !== against) return [];
    const metrics = pair.metrics.map(({ estimate, ...item }) => {
      const { mean } = estimate;
      return { ...item, estimate: { ...estimate, mean: mean === null ? null : 0 - mean } };
    });
    return [{ scenario: pair.against, against, metrics }];
  });
}
