/**
 * A trade-off front in the words and units the rest of Results uses (issue 419): a search's
 * objectives by their metrics' names, each column in one display unit, the largest its
 * values reach, as Key numbers choose it; a plan's goals by their ids, the objective as
 * "main goal", its values as a plan's numbers are shown (`planNumber`).
 */

import type { Summary } from "../api/types";
import {
  figures,
  inUnit,
  isShare,
  meanText,
  metricWords,
  planNumber,
  rangeText,
  timeUnit,
  unitWords,
} from "./display";
import { type FrontPoint, solutionOf, type TradeOff, tradeOffOf } from "./summary";

/** The size that picks a column's time unit: its measure's in the run, or its largest value. */
function sizeOf(tradeOff: TradeOff, column: number): number {
  const values = tradeOff.points.map((point) => Math.abs(point.values[column] ?? 0));
  return tradeOff.likes[column] ?? Math.max(0, ...values);
}

/** An objective's name: a metric in words, `main goal` for a plan's objective. */
export function frontName(tradeOff: TradeOff, column: number): string {
  const name = tradeOff.objectives[column] ?? "";
  if (tradeOff.units[column] !== null && tradeOff.units[column] !== undefined) {
    return metricWords(name);
  }
  return name === "objective" ? "main goal" : name;
}

/** A point's value in a column, with its likely range when it is an estimate. */
export function frontCell(tradeOff: TradeOff, point: FrontPoint, column: number): string {
  const value = point.values[column] ?? 0;
  const unit = tradeOff.units[column];
  if (unit === null || unit === undefined) return planNumber(value);
  const metric = tradeOff.objectives[column] ?? "";
  const like = sizeOf(tradeOff, column);
  const half = point.halfWidths[column] ?? null;
  // A whole count with a range of ± 0 in full, as Key numbers show it (issue 418).
  const shown = meanText(metric, value, unit, half, like, tradeOff.rate);
  return half === null ? shown : `${shown} ${rangeText(metric, half, unit, like, tradeOff.rate)}`;
}

/** An optimization's trade-off, or `null` without one; one with no plan counts unless the model
 * itself has none, which the run then says. */
export function shownTradeOff(summary: Summary): TradeOff | null {
  const tradeOff = tradeOffOf(summary);
  if (tradeOff === null || tradeOff.points.length > 0 || tradeOff.stopped > 0) return tradeOff;
  return solutionOf(summary).objective === null ? null : tradeOff;
}

/** Why a plan's front is empty: every solve ended early, or no goal could be held at its best
 * while the others were solved (spec 2 "Payoff table"). */
export function emptyText(tradeOff: TradeOff): string {
  const why =
    tradeOff.stopped > 0
      ? ""
      : " A goal that nothing stops from getting better without end leaves none: add the limit or the bound that is missing.";
  return `No plan of the trade-off was found.${why}`;
}

/** How much of a plan's front is not proven, in words; `null` when all of it is (issue 814). */
export function unprovenText(tradeOff: TradeOff): string | null {
  const unproven = tradeOff.points.filter((point) => !point.proven).length;
  const sentences: string[] = [];
  if (unproven > 0) {
    sentences.push(
      `${unproven.toLocaleString("en-US")} of these plans came from a solve that ended before it proved its plan the best, so a better plan may exist.`,
    );
  }
  if (tradeOff.stopped > 0) {
    const solves =
      tradeOff.stopped === 1 ? "1 solve" : `${tradeOff.stopped.toLocaleString("en-US")} solves`;
    sentences.push(`${solves} ended early, so the trade-off may miss plans.`);
  }
  return sentences.length === 0 ? null : sentences.join(" ");
}

/** A setting as its variables and values: "tills 2, staff 3". */
export function settingText(variables: readonly (readonly [string, number])[]): string {
  return variables.map(([name, value]) => `${name} ${figures(value, 4)}`).join(", ");
}

/** A point's name: a search's setting, or a plan's number in the table. */
export function pointName(tradeOff: TradeOff, row: number): string {
  const point = tradeOff.points[row];
  return tradeOff.basis !== null && point !== undefined
    ? settingText(point.variables)
    : `Plan ${row + 1}`;
}

/**
 * A chart axis for a column: its name, the display unit its ticks carry (`""` for none, or
 * for a rate, whose name says "per hour" or "per day"), and a value in that unit.
 */
export function frontAxis(
  tradeOff: TradeOff,
  column: number,
): { name: string; unit: string; shown: (value: number) => number } {
  const name = frontName(tradeOff, column);
  const unit = tradeOff.units[column];
  const metric = tradeOff.objectives[column] ?? "";
  if (unit === "s") {
    const [symbol] = timeUnit(sizeOf(tradeOff, column));
    return { name, unit: symbol, shown: (value) => inUnit(value, symbol) ?? value };
  }
  if (unit === "1/s") {
    const { points, rate } = tradeOff;
    return points.every((point) => inUnit(point.values[column] ?? 0, rate) !== null)
      ? {
          name: `${name} (${unitWords(rate)})`,
          unit: "",
          shown: (value) => inUnit(value, rate) ?? value,
        }
      : { name: `${name} (per second)`, unit: "", shown: (value) => value };
  }
  if (unit !== null && unit !== undefined && isShare(metric, unit)) {
    return { name, unit: "%", shown: (value) => value * 100 };
  }
  return { name, unit: "", shown: (value) => value };
}
