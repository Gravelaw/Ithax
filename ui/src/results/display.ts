/**
 * How the interface shows a result's numbers (spec 1 "Results": results are stored in SI
 * units and the interface chooses display units). The rules are spec 4's for a finding's
 * text ("Finding rules", Display units; `src/ithax/findings/display.py`), so a key number
 * reads as the finding that names it:
 *
 * - a time in the largest Phase 1 unit it reaches (`s`, `min`, `h`, `d`), a half-width in
 *   its mean's unit;
 * - a rate (`1/s`) per hour, or per day in a run longer than one, or per second when that figure is not a finite number;
 * - a share metric (`utilization`, `availability`, `scheduled_fraction` and the shares of time,
 *   `state.*`) as a percentage;
 * - three significant figures, never an exponent, a comma between thousands; a whole count
 *   with a likely range of ± 0, such as a deterministic model's, in full (issue 418).
 */

import { readNumber } from "../canvas/model";
import { hasOwn, own } from "../canvas/own";
import { counted } from "../components/counts";

/** Seconds in each Phase 1 time unit (spec 1 "Quantities"; `ithax.model.units.UNIT_SIZES`). */
const SECONDS: Readonly<Record<string, number>> = { s: 1, min: 60, h: 3_600, d: 86_400 };

/** Phase 1 time units above the second, largest first, with their length in seconds. */
export const TIME_UNITS: readonly (readonly [string, number])[] = (["d", "h", "min"] as const).map(
  (symbol) => [symbol, SECONDS[symbol] as number] as const,
);

/**
 * A value in SI units in a Phase 1 unit: a time in `s`, `min`, `h` or `d`, a rate per
 * second in `1/s`, `1/min`, `1/h` or `1/d`; `null` for another unit, or when the result
 * is not a finite number, as 1e308 per second is per hour (review of pull request 165). Every rate
 * shown per hour goes through here.
 */
export function inUnit(si: number, unit: string): number | null {
  const rate = unit.startsWith("1/");
  const seconds = own<number>(SECONDS, rate ? unit.slice(2) : unit);
  if (seconds === undefined) return null;
  const shown = rate ? si * seconds : si / seconds;
  return Number.isFinite(shown) ? shown : null;
}

/**
 * Seconds of a time as the model file writes it, a number and a Phase 1 time unit
 * ("210 h", "0 s"), or `null` for anything else.
 */
export function timeSeconds(value: unknown): number | null {
  if (typeof value !== "string") return null;
  const found = /^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-z]+)\s*$/.exec(value);
  if (found === null) return null;
  const size = own<number>(SECONDS, found[2] ?? "");
  const seconds = size === undefined ? Number.NaN : Number(found[1]) * size;
  return Number.isFinite(seconds) ? seconds : null;
}

/** Spec 1's quantity: a JSON number (sign, whole, decimals, power of ten), a space, a unit. */
const QUANTITY = /^(-?)(0|[1-9][0-9]*)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))? (1\/)?([a-z]+)$/;

/**
 * A time or a rate as the model file writes it, exactly, as text that is the same for equal
 * ones and no others: a float would tell 1.1 h from 66 min (as `exact_magnitude` of
 * `ithax.model.units`). `null` for anything else.
 */
export function exactQuantity(value: unknown): string | null {
  const found = typeof value === "string" ? QUANTITY.exec(value) : null;
  const [, sign, whole = "", part = "", power = "0", per, unit = ""] = found ?? [];
  const seconds = own<number>(SECONDS, unit);
  if (seconds === undefined) return null;
  // Whole seconds of a time, and whole events a day of a rate, so that nothing is divided.
  const size = per === undefined ? seconds : (SECONDS.d as number) / seconds;
  // The digits of digits × 10^exponent, with no 0 at their end.
  const all = String(BigInt(whole + part) * BigInt(size));
  const digits = all.replace(/0+$/, "");
  const kind = per === undefined ? "time" : "rate";
  if (digits === "") return `${kind} 0`;
  const exponent = BigInt(power) - BigInt(part.length) + BigInt(all.length - digits.length);
  return `${kind} ${sign}${digits}e${exponent}`;
}

/** The unit that a run's rates are shown in (issue 593; `rateUnitOf`). */
export type RateUnit = "1/h" | "1/d";

/** The start of the shares of its time that a station spends in each state (issue 820). */
export const STATE = "state.";
/** The share of its available time that a station works: only the bottleneck finding asks for it. */
const WORKING = ".utilization.working";

const FRACTIONS = [".utilization", ".availability", ".scheduled_fraction", ".within_target"];

/** Shown for a mean or half-width that `summary.json` gives as `null` (undefined). */
export const UNDEFINED = "not defined";

/** When one of a plan's numbers is a solver's noise (issue 693; `ithax.model.zero`). */
export const NOISE = { share: 1e-9, floor: 1e-11, most: 1e-6 };

/**
 * The size up to which one of `values`, a plan's decisions or its duals, reads as 0, as
 * `noise_among` of `ithax.model.zero` gives it: a billionth of the largest, at least 10⁻¹¹ and
 * at most 10⁻⁶. A real decision may be 10⁻⁷, so none is judged without the others.
 */
export function noiseAmong(values: Iterable<number | null>): number {
  let largest = 0;
  for (const value of values) {
    if (value !== null && Number.isFinite(value)) largest = Math.max(largest, Math.abs(value));
  }
  return Math.min(NOISE.most, Math.max(NOISE.floor, NOISE.share * largest));
}

/**
 * A number of a mathematical optimization, as `plan_number` of `ithax.findings.display` writes
 * it (issue 693): enough figures to check against a ledger or a published optimum, so
 * 1040444.375 is "1,040,444.375": three decimals, or six figures where that is more, and no
 * more than the 15 a float is sure of. One no larger than `noise` (`noiseAmong`) is "0".
 */
export function planNumber(value: number, noise = 0): string {
  if (!Number.isFinite(value)) return String(value);
  if (Math.abs(value) <= noise) return "0";
  const power = Number(value.toExponential().split("e")[1]);
  const digits = Math.min(Math.max(6, power + 4), 15);
  return Number(value.toPrecision(digits)).toLocaleString("en-US", {
    // `toLocaleString` takes no more than 100.
    maximumFractionDigits: Math.min(Math.max(digits - 1 - power, 0), 100),
    useGrouping: true,
  });
}

/** Whether a limit is used up; one that its decision switched off did not apply (issue 1158). */
export function usedText({ tight, applies }: { tight: boolean; applies?: boolean }): string {
  if (applies === false) return "Did not apply";
  return tight ? "Yes" : "No";
}

/**
 * A limit's room left: 0 for a fully used one, whose slack is within the solver's tolerance
 * (spec 2 "Slack and tight": |slack| ≤ 10⁻⁶), so SCIP's -0.000000795 is not shown (issue
 * 423); else the slack.
 */
export function roomText(limit: { tight: boolean; slack: number | null }): string {
  if (limit.slack === null) return UNDEFINED;
  return limit.tight ? "0" : planNumber(limit.slack);
}

/** Shown for a limit's `dual` that the solve does not give: an integer or nonlinear plan. */
export const NO_DUAL = "not given";

/** `value` to `digits` significant figures, without an exponent: 2200 is "2,200". */
export function figures(value: number, digits = 3): string {
  if (!Number.isFinite(value)) return String(value);
  const rounded = Number(value.toPrecision(digits));
  if (rounded === 0) return "0";
  const places = Math.max(digits - 1 - Math.floor(Math.log10(Math.abs(rounded))), 0);
  return rounded.toLocaleString("en-US", {
    maximumFractionDigits: Math.min(places, 100),
    useGrouping: true,
  });
}

/** A fraction as a whole percentage, a half rounding up: 0.900985 is "90%". */
export function percent(fraction: number): string {
  return `${Math.floor(fraction * 100 + 0.5)}%`;
}

/** The largest Phase 1 time unit `seconds` reaches, and its length in seconds. */
export function timeUnit(seconds: number): readonly [string, number] {
  for (const unit of TIME_UNITS) {
    if (Math.abs(seconds) >= unit[1]) return unit;
  }
  return ["s", 1];
}

/** Whether a metric is a share of time, shown as a percentage. */
export function isState(metric: string): boolean {
  // Not a measure of an item type called "state" (issue 1164).
  return (
    (metric.split(".")[1] === "state" && metric.split(".").length === 3) || metric.endsWith(WORKING)
  );
}

/** Whether a metric is read in a table of its own, so not among the key numbers: a share of time
 * (issue 820), or how far a wait or a time in the system spreads (issue 819). */
export function isDetail(metric: string): boolean {
  return (
    isState(metric) ||
    /\.(wait|cycle_time|time)\.(p50|p90|p95|max)$/.test(metric) ||
    metric === "model.wip.start"
  );
}

/** Whether a share is more than the rounding of a sum of shares. */
export function isShown(share: number): boolean {
  return Math.abs(share) > 1e-9;
}

export function isShare(metric: string, unit: string): boolean {
  const isFraction = FRACTIONS.some((ending) => metric.endsWith(ending)) || isState(metric);
  return unit === "1" && isFraction;
}

/**
 * A value in SI units as the interface shows it: a time in the largest unit `like` (by
 * default the value itself) reaches, a rate per hour or per day, anything else as a plain number.
 */
export function quantity(
  value: number,
  unit: string,
  like?: number,
  rate: RateUnit = "1/h",
): string {
  if (unit === "s") {
    const [symbol] = timeUnit(like ?? value);
    return `${figures(inUnit(value, symbol) ?? value)} ${symbol}`;
  }
  if (unit === "1/s") {
    const shown = inUnit(value, rate);
    return shown === null ? `${figures(value)} per second` : `${figures(shown)} ${unitWords(rate)}`;
  }
  return figures(value);
}

/** A metric's value: a share as a percentage to three figures, else as `quantity`. */
export function valueText(
  metric: string,
  value: number | null,
  unit: string,
  like?: number,
  rate?: RateUnit,
): string {
  if (value === null) return UNDEFINED;
  if (isShare(metric, unit)) return `${figures(value * 100)}%`;
  return quantity(value, unit, like, rate);
}

/**
 * A key number's average: a plain whole number whose likely range is ± 0 in full, as a
 * deterministic model's exact count 5,249 is not 5,250 (issue 418); anything else as `valueText`,
 * a time in the unit `like` reaches.
 */
export function meanText(
  metric: string,
  mean: number | null,
  unit: string,
  halfWidth: number | null,
  like?: number,
  rate?: RateUnit,
): string {
  if (mean !== null && halfWidth === 0 && unit === "1" && !isShare(metric, unit)) {
    if (Number.isSafeInteger(mean)) return mean.toLocaleString("en-US", { useGrouping: true });
  }
  return valueText(metric, mean, unit, like, rate);
}

/** A half-width as the likely range shows it, in its mean's unit: "± 2.09 min". */
export function rangeText(
  metric: string,
  halfWidth: number | null,
  unit: string,
  mean: number | null,
  rate?: RateUnit,
): string {
  if (halfWidth === null) return UNDEFINED;
  return `± ${valueText(metric, halfWidth, unit, mean ?? halfWidth, rate)}`;
}

/** A confidence level as a percentage, without a trailing ".0": 0.975 is "97.5%". */
export function confidenceText(confidence: number): string {
  return `${Number((confidence * 100).toPrecision(12))}%`;
}

const UNIT_WORDS: Readonly<Record<string, string>> = {
  s: "seconds",
  min: "minutes",
  h: "hours",
  d: "days",
  "1": "no unit",
};

/** A unit symbol in words (#96): `min` is "minutes", `1/h` "per hour", `1` "no unit". */
export function unitWords(symbol: string): string {
  const words = own<string>(UNIT_WORDS, symbol);
  if (words !== undefined) return words;
  const per = symbol.startsWith("1/") ? own<string>(UNIT_WORDS, symbol.slice(2)) : undefined;
  return per === undefined ? symbol : `per ${per.replace(/s$/, "")}`;
}

/** An ISO 8601 moment as a date, in local time: "8 Nov 2026"; other text as it is (#96). */
export function dateText(iso: string): string {
  const date = new Date(iso);
  if (iso === "" || Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** An ISO 8601 moment as a date and a time, in local time: "8 Nov 2026, 10:15" (#96). */
export function whenText(iso: string): string {
  const date = new Date(iso);
  if (iso === "" || Number.isNaN(date.getTime())) return iso;
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return `${dateText(iso)}, ${time}`;
}

/** Each statistic of spec 2 "Statistic definitions" in words. */
const STATISTICS: Readonly<Record<string, string>> = {
  "wait.mean": "average wait",
  utilization: "busy share",
  "utilization.working": "share of available time working",
  throughput: "throughput",
  "wait.p50": "median wait",
  "wait.p90": "wait that 90% are within",
  "wait.p95": "wait that 95% are within",
  "wait.max": "longest wait",
  "wait.within_target": "share of waits within the target",
  "cycle_time.mean": "average time in the system",
  "cycle_time.p50": "median time in the system",
  "cycle_time.p90": "time in the system that 90% are within",
  "cycle_time.p95": "time in the system that 95% are within",
  "cycle_time.max": "longest time in the system",
  "cycle_time.within_target": "share of times in the system within the target",
  "time.mean": "average time between the two places",
  "time.p50": "median time between the two places",
  "time.p90": "time between the two places that 90% are within",
  "time.p95": "time between the two places that 95% are within",
  "time.max": "longest time between the two places",
  "time.within_target": "share of times between the two places within the target",
  "value.mean": "average value",
  "value.min": "smallest value",
  "value.max": "largest value",
  "value.total": "total of the values",
  "value.final": "last value",
  "value.time_of_max": "time of the largest value",
  passed: "items that passed",
  rate: "rate of items passing",
  availability: "availability",
  scheduled_fraction: "scheduled share",
  "state.working": "share of time working",
  "state.setup": "share of time in set-up",
  "state.blocked": "share of time blocked",
  "state.waiting": "share of time waiting for the pool",
  "state.down": "share of time down",
  "state.off_shift": "share of time off shift",
  "state.idle": "share of time idle",
  "queue_length.mean": "average queue length",
  "queue_length.max": "longest queue",
  "stock.mean": "average stock",
  stockouts: "stockouts",
  orders: "orders placed",
  reneged: "left the queue",
  interrupted: "interruptions",
  created: "items created",
  count: "items finished",
  items: "items finished, inside batches too",
  discarded: "items discarded",
  "wip.mean": "average items in the system",
  "wip.start": "items in the system at the start",
  "wip.end": "items in the system at the end",
  // The time series' (spec 1 "Tables for the `process` domain").
  queue_length: "queue length",
  stock: "stock",
  wip: "items in the system",
};

/** Whether a metric is that of one item type of a block, `oven.bread.wait.mean`, so a part of the
 * block's own (issue 1164). */
export function isOfItemType(metric: string): boolean {
  const [, type = "", ...measure] = metric.split(".");
  const isMeasure = hasOwn(STATISTICS, [type, ...measure].join("."));
  return !isMeasure && hasOwn(STATISTICS, measure.join("."));
}

/** What a metric is of, in words: a block, or an item type of it, as in "oven (bread)". */
export function ownerWords(owner: string): string {
  const dot = owner.indexOf(".");
  return dot < 0 ? owner : `${owner.slice(0, dot)} (${owner.slice(dot + 1)})`;
}

/** A statistic in words; one of an item type's has the type after it, as in "average wait
 * (bread)" (issue 1164). */
function statisticWords(statistic: string): string {
  const words = own<string>(STATISTICS, statistic);
  if (words !== undefined) return words;
  const dot = statistic.indexOf(".");
  const ofType = dot < 0 ? undefined : own<string>(STATISTICS, statistic.slice(dot + 1));
  return ofType === undefined
    ? statistic.replace(/[._]/g, " ")
    : `${ofType} (${statistic.slice(0, dot)})`;
}

/**
 * A metric's name in words (#91): the component's id, which the user chose, then its
 * statistic, so `till.wait.mean` is "till: average wait" and `model.wip.mean` "whole model:
 * average items in the system". A statistic not in spec 2's table is its parts in words.
 */
export function metricWords(metric: string): string {
  const dot = metric.indexOf(".");
  if (dot < 0) return metric;
  const component = metric.slice(0, dot);
  const words = statisticWords(metric.slice(dot + 1));
  return `${component === "model" ? "whole model" : component}: ${words}`;
}

/**
 * A value in the base unit shown in a unit of `size` base units, or `null` when that is
 * not a finite number. Every display of a setting in a chosen unit goes through here
 * (review of pull request 196; `units.test.ts` checks no other code scales by a unit's size).
 */
export function inSize(value: number, size: number): number | null {
  const shown = value / size;
  return Number.isFinite(shown) ? shown : null;
}

/**
 * Typed text in a unit of `size` base units, as the value to send (review of pull request 196, two
 * findings): it never means something else than what was typed.
 *
 * - Empty is `null`, the default; text that is not a number is sent as typed.
 * - A result that is not a finite number is sent as typed, never as `null` (which the
 *   service takes as "use the default"), so the service refuses it with E184.
 * - A result within a float's noise of a whole number is that number (0.1 h is 6 min);
 *   otherwise it is sent as it is, and a whole-number setting refuses it.
 * - A non-zero entry is never sent as 0, which for the idle timeout means "never".
 */
export function typedInBase(text: string, size: number): unknown {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  const read = readNumber(trimmed);
  if (typeof read !== "number") return read;
  const value = read * size;
  if (!Number.isFinite(value)) return trimmed;
  const rounded = Math.round(value);
  if (rounded === 0 && read !== 0) return value === 0 ? trimmed : value;
  return Math.abs(value - rounded) <= 1e-9 * Math.max(1, Math.abs(value)) ? rounded : value;
}

/**
 * A metric in a sentence (#94): its statistic, then "at" its component, as in "the
 * average wait at weld"; a whole-model metric has no place ("the average items in the
 * system"); a name with no statistic as it is.
 */
export function metricPhrase(metric: string): string {
  const dot = metric.indexOf(".");
  if (dot < 0) return metric;
  const component = metric.slice(0, dot);
  const words = statisticWords(metric.slice(dot + 1));
  return component === "model" ? `the ${words}` : `the ${words} at ${component}`;
}

/** Seconds as a clock tells them: "42 s", "1 min 5 s", "2 h 3 min". */
export function clockText(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  if (whole < 60) return `${whole} s`;
  const [large, small, ...units] =
    whole < 3600
      ? ([Math.floor(whole / 60), whole % 60, "min", "s"] as const)
      : ([Math.floor(whole / 3600), Math.floor((whole % 3600) / 60), "h", "min"] as const);
  return `${counted(large)} ${units[0]}${small === 0 ? "" : ` ${small} ${units[1]}`}`;
}

/** A number of a plan that its model does not say enough for. */
export const NOT_KNOWN = "not known";

/** A time of day, "8:05", in hours that go on past 24; with seconds when `isFine`. A routing
 * model may not say it (issue 627). */
export function dayTime(seconds: number | null, isFine = false): string {
  if (seconds === null) return NOT_KNOWN;
  const step = isFine ? 1 : 60;
  const whole = Math.round(Math.abs(seconds) / step) * step;
  const two = (value: number) => String(value).padStart(2, "0");
  const minutes = Math.floor(whole / 60) % 60;
  const sign = seconds < 0 && whole > 0 ? "-" : "";
  const fine = isFine ? `:${two(whole % 60)}` : "";
  return `${sign}${Math.floor(whole / 3600)}:${two(minutes)}${fine}`;
}

/** A time as a model file writes it: one space, and no zeros in front. */
const WRITTEN_TIME = /^(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)? (?:s|min|h|d)$/;

/** A time of day as a model file writes it, "8:05" for "485 min"; as written when it is no
 * time, or no whole number of minutes. */
export function dayTimeText(written: string): string {
  const seconds = WRITTEN_TIME.test(written) ? timeSeconds(written) : null;
  return seconds !== null && isWholeMinutes(seconds) ? dayTime(seconds) : written;
}

/** Whether a time is whole minutes, as 8.2 h is, though a float holds it a little off. */
export function isWholeMinutes(seconds: number): boolean {
  return Math.abs(seconds - Math.round(seconds / 60) * 60) < 1e-6;
}

/** What the model file takes for a typed time of day: "485 min" for "8:05", and "8 h" for "8".
 * Anything else stays as typed, "0830" too, so that the service says what is wrong with it. */
export function dayTimeValue(typed: string): string {
  if (/^\d{1,2}$/.test(typed)) return `${Number(typed)} h`;
  const [, hours, minutes] = /^(\d{1,9}):([0-5]\d)$/.exec(typed) ?? [];
  return hours === undefined ? typed : `${Number(hours) * 60 + Number(minutes)} min`;
}

/** Seconds of a day. */
export const DAY = 86_400;

/** A time of a run on the clock, "day 2, 8:00". One that `ends` something at midnight ends the
 * day before it, "day 1, 24:00". */
export function onDay(seconds: number, ends = false): string {
  const isMidnight = ends && seconds > 0 && seconds % DAY === 0;
  const day = Math.floor(seconds / DAY) - (isMidnight ? 1 : 0);
  return `day ${day + 1}, ${dayTime(seconds - day * DAY)}`;
}

/** What the model file takes for a typed time of day: "8 h" for "8:00" or "8", "510 min" for
 * "8:30", "32 h" for "day 2, 8:00". Anything else stays as typed. */
export function clockValue(typed: string): string {
  const [, day = "1", hours, minutes = "00"] =
    /^(?:day ([1-9]\d{0,3}),? )?(\d{1,3})(?::([0-5]\d))?$/i.exec(typed.trim()) ?? [];
  if (hours === undefined) return typed;
  const whole = (Number(day) - 1) * 24 + Number(hours);
  return minutes === "00" ? `${whole} h` : `${whole * 60 + Number(minutes)} min`;
}
