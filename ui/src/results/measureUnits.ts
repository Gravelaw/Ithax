/**
 * The units of a run's measures (issue 593): each keeps one unit all over Results and the report,
 * a time the largest one that any option's average reaches, or any trial of a search, a rate by the
 * length of the run.
 */
import type { Estimate, Summary } from "../api/types";
import { isShare, meanText, type RateUnit, rangeText, valueText } from "./display";
import { largestOf, rateUnitOf, reachesOf, type Scenario } from "./summary";

type Average = Pick<Estimate, "mean" | "half_width" | "unit">;

export interface Units {
  /** An average: "15.7 min". */
  mean: (metric: string, estimate: Average) => string;
  /** Its likely range: "± 2.09 min". */
  range: (metric: string, estimate: Average) => string;
  /** A difference of averages with its sign, a share's in points: "+5 points" from 50% to 55%. */
  difference: (metric: string, estimate: Average) => string;
  /** A difference's likely range. */
  differenceRange: (metric: string, estimate: Average) => string;
  /** Any other value of the measure, such as the end of its range. */
  value: (metric: string, value: number | null, unit: string) => string;
}

export function unitsIn(scenarios: readonly Scenario[], rate: RateUnit = "1/h"): Units {
  return unitsFor(largestOf(scenarios.flatMap(({ metrics }) => metrics)), rate);
}

function unitsFor(reached: ReadonlyMap<string, number>, rate: RateUnit): Units {
  const like = (metric: string, value: number | null) => reached.get(metric) ?? value ?? undefined;
  const mean: Units["mean"] = (metric, { mean, half_width, unit }) =>
    meanText(metric, mean, unit, half_width, like(metric, mean), rate);
  const range: Units["range"] = (metric, { mean, half_width, unit }) =>
    rangeText(metric, half_width, unit, like(metric, mean) ?? null, rate);
  // A share that went from 50% to 55% rose by 5 points, not by 5%.
  const inPoints = (metric: string, unit: string, text: string) =>
    isShare(metric, unit)
      ? text.replace(/%$/, " points").replace(/^(\D*1) points$/, "$1 point")
      : text;
  return {
    mean,
    range,
    difference: (metric, item) =>
      `${(item.mean ?? 0) > 0 ? "+" : ""}${inPoints(metric, item.unit, mean(metric, item))}`,
    differenceRange: (metric, item) => inPoints(metric, item.unit, range(metric, item)),
    value: (metric, value, unit) => valueText(metric, value, unit, like(metric, value), rate),
  };
}

export function unitsOf(summary: Summary): Units {
  return unitsFor(reachesOf(summary), rateUnitOf(summary));
}
