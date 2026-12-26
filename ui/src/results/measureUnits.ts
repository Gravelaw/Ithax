/**
 * The units of a run's measures (issue 593): each keeps one unit all over Results and the report,
 * a time the largest one that any option's average reaches, a rate by the length of the run.
 */
import type { Estimate, Summary } from "../api/types";
import { meanText, type RateUnit, rangeText, valueText } from "./display";
import { rateUnitOf, type Scenario, scenariosOf } from "./summary";

type Average = Pick<Estimate, "mean" | "half_width" | "unit">;

export interface Units {
  /** An average: "15.7 min". */
  mean: (metric: string, estimate: Average) => string;
  /** Its likely range: "± 2.09 min". */
  range: (metric: string, estimate: Average) => string;
  /** Any other value of the measure, such as the end of its range. */
  value: (metric: string, value: number | null, unit: string) => string;
}

export function unitsIn(scenarios: readonly Scenario[], rate: RateUnit = "1/h"): Units {
  const reached = new Map<string, number>();
  for (const [metric, { mean }] of scenarios.flatMap(({ metrics }) => metrics)) {
    if (mean !== null) reached.set(metric, Math.max(reached.get(metric) ?? 0, Math.abs(mean)));
  }
  const like = (metric: string, value: number | null) => reached.get(metric) ?? value ?? undefined;
  return {
    mean: (metric, { mean, half_width, unit }) =>
      meanText(metric, mean, unit, half_width, like(metric, mean), rate),
    range: (metric, { mean, half_width, unit }) =>
      rangeText(metric, half_width, unit, like(metric, mean) ?? null, rate),
    value: (metric, value, unit) => valueText(metric, value, unit, like(metric, value), rate),
  };
}

export function unitsOf(summary: Summary): Units {
  return unitsIn(scenariosOf(summary), rateUnitOf(summary));
}
