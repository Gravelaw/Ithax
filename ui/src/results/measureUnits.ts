/**
 * The units of a run's measures (issue 593): each keeps one unit all over Results and the report,
 * a time the largest one that its averages reach and in which none is too small to read, a rate by
 * the length of the run.
 */
import type { Estimate, Summary } from "../api/types";
import { isShare, meanText, type RateUnit, rangeText, valueText } from "./display";
import { familyOf, keyNumbersOf, likesAmong, likesOf, rateUnitOf, type Scenario } from "./summary";

type Average = Pick<Estimate, "mean" | "half_width" | "unit">;

export interface Units {
  /** The size that picks a measure's unit, or the value's own where the run has none. */
  like: (metric: string, value: number | null) => number | undefined;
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
  return unitsFor(likesAmong(scenarios.flatMap(({ metrics }) => metrics)), rate);
}

function unitsFor(likes: ReadonlyMap<string, number>, rate: RateUnit): Units {
  const like = (metric: string, value: number | null) =>
    likes.get(familyOf(metric)) ?? value ?? undefined;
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
    like,
    mean,
    range,
    difference: (metric, item) =>
      `${(item.mean ?? 0) > 0 ? "+" : ""}${inPoints(metric, item.unit, mean(metric, item))}`,
    differenceRange: (metric, item) => inPoints(metric, item.unit, range(metric, item)),
    value: (metric, value, unit) => valueText(metric, value, unit, like(metric, value), rate),
  };
}

/** The units of a run's page for an option of another run beside it (issue 800), smaller only for
 * a measure of which the other would read below 0.01. */
export function unitsBeside(summary: Summary, other: Scenario): Units {
  const likes = likesOf(summary);
  const others = likesAmong(other.metrics);
  // Of what the comparison shows, not of the percentiles that it leaves out.
  for (const [metric, , { mean }] of keyNumbersOf(other)) {
    if (mean === null || mean === 0) continue;
    const family = familyOf(metric);
    const like = likes.get(family) ?? others.get(family) ?? Number.POSITIVE_INFINITY;
    likes.set(family, Math.min(like, 100 * Math.abs(mean)));
  }
  return unitsFor(likes, rateUnitOf(summary));
}

export function unitsOf(summary: Summary): Units {
  return unitsFor(likesOf(summary), rateUnitOf(summary));
}
