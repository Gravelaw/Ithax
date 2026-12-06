/**
 * A trade-off front in the words and units the rest of Results uses (issue 419): a search's
 * objectives by their metrics' names, each column in one display unit, the largest its
 * values reach, as Key numbers choose it; a plan's goals by their ids, the objective as
 * "main goal", its values to four figures.
 */
import { figures, inUnit, isShare, meanText, metricWords, rangeText, timeUnit } from "./display";
import type { FrontPoint, TradeOff } from "./summary";

/** The largest absolute value in a column, which picks the column's time unit. */
function reach(tradeOff: TradeOff, column: number): number {
  return Math.max(0, ...tradeOff.points.map((point) => Math.abs(point.values[column] ?? 0)));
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
  if (unit === null || unit === undefined) return figures(value, 4);
  const metric = tradeOff.objectives[column] ?? "";
  const like = reach(tradeOff, column);
  const half = point.halfWidths[column] ?? null;
  // A whole count with a range of ± 0 in full, as Key numbers show it (issue 418).
  const shown = meanText(metric, value, unit, half, like);
  return half === null ? shown : `${shown} ${rangeText(metric, half, unit, like)}`;
}

/** A chart axis for a column: its name with the display unit, and a value in that unit. */
export function frontAxis(
  tradeOff: TradeOff,
  column: number,
): { name: string; shown: (value: number) => number } {
  const name = frontName(tradeOff, column);
  const unit = tradeOff.units[column];
  const metric = tradeOff.objectives[column] ?? "";
  if (unit === "s") {
    const [symbol] = timeUnit(reach(tradeOff, column));
    return { name: `${name} (${symbol})`, shown: (value) => inUnit(value, symbol) ?? value };
  }
  if (unit === "1/s") {
    const hourly = tradeOff.points.every(
      (point) => inUnit(point.values[column] ?? 0, "1/h") !== null,
    );
    return hourly
      ? { name: `${name} (per hour)`, shown: (value) => inUnit(value, "1/h") ?? value }
      : { name: `${name} (per second)`, shown: (value) => value };
  }
  if (unit !== null && unit !== undefined && isShare(metric, unit)) {
    return { name: `${name} (%)`, shown: (value) => value * 100 };
  }
  return { name, shown: (value) => value };
}
