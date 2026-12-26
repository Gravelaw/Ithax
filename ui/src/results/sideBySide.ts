/**
 * The key numbers as one table (issue 593): a row for each measure, a column for each option, and
 * what the options after the first differ from another by.
 */
import type { Estimate } from "../api/types";
import { counted } from "../components/counts";
import { UNDEFINED } from "./display";
import type { Units } from "./measureUnits";
import { type Difference, keyNumbersOf, type Scenario } from "./summary";

/** Where 0 is an answer, not the lack of something: a station that nothing reached. */
const TOLD_AT_ZERO = /\.(utilization|throughput|count)$/;
const FULL = /\.(availability|scheduled_fraction)$/;

export interface Cell {
  mean: string;
  /** "± 2.09 min", or "" without an estimate. */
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

function isTrivial(metric: string, { mean, half_width }: Estimate): boolean {
  if (half_width !== 0) return false;
  return FULL.test(metric) ? mean === 1 : mean === 0 && !TOLD_AT_ZERO.test(metric);
}

/** How sure a difference is: one that is exactly 0 in every repeat run is none at all. */
export function verdict({ mean, half_width }: Estimate, separated: boolean): string {
  if (mean === 0 && half_width === 0) return "the same";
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
          range: units.range(metric, estimate),
          note: isLess ? `from ${counted(estimate.n)} repeat runs` : null,
        };
      }),
      differences: compared.map((metrics) => {
        const item = metrics.get(metric);
        if (item === undefined || item.estimate.mean === null) return NONE;
        const note = verdict(item.estimate, item.separated);
        if (note === "the same") return { mean: note, range: "", note: null };
        return {
          mean: `${item.estimate.mean > 0 ? "+" : ""}${units.mean(metric, item.estimate)}`,
          range: units.range(metric, item.estimate),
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
