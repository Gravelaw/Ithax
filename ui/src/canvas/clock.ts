/**
 * Times of day in place of times from the start of a run, which starts at midnight (issue 823):
 * a shift from "8 h" to "16 h" reads and is typed "8:00" to "16:00".
 */
import type { Component, Model } from "../api/types";
import { clockValue, DAY, dayTime, isWholeMinutes, onDay, timeSeconds } from "../results/display";
import { components, valueAt } from "./model";
import { own } from "./own";

type Segments = readonly (string | number)[];

/** The two times of a list's entry that say from when to when it holds. */
const ENDS: readonly unknown[] = ["start", "end"];

/** How a start or an end is shown and typed: as a time of day, or on a numbered day where the
 * list repeats after several. */
export interface Clock {
  text: (written: string) => string;
  /** Shown while it is empty. */
  example: string;
  value: (typed: string) => string;
}

function clockOf(days: number, ends: boolean): Clock {
  return {
    example: days > 1 ? "day 1, 8:00" : "8:00",
    text: (written) => {
      const seconds = timeSeconds(written);
      if (seconds === null || seconds < 0 || !isWholeMinutes(seconds)) return written;
      return days > 1 ? onDay(seconds, ends) : dayTime(seconds);
    },
    value: clockValue,
  };
}

/**
 * The clock of the setting at `segments`: that of a start or an end in a list which repeats after
 * whole days, such as a schedule's shifts, and `null` for any other. A list that repeats after
 * something else, or after a parameter, goes by the time from its own start.
 */
export function clockAt(component: Component, segments: Segments): Clock | null {
  const name = segments.at(-1);
  if (!ENDS.includes(name) || typeof segments.at(-2) !== "number") return null;
  const period = valueAt(component.params, [...segments.slice(0, -3), "period"]);
  const days = period === undefined ? 1 : (timeSeconds(period) ?? 0) / DAY;
  return days >= 1 && Number.isInteger(days) ? clockOf(days, name === "end") : null;
}

/** Whether something in the model goes by the hour of the day: a schedule, or arrivals that
 * change. */
function hasHours(model: Model): boolean {
  return components(model).some(
    ({ type, params }) =>
      type === "schedule" ||
      type === "opening_hours" ||
      valueAt(params, ["arrival_rate"]) !== undefined,
  );
}

/** What an experiment's results cover on the clock, where the model goes by the hour of the day:
 * "On the clock: results from day 1, 6:00 to day 2, 6:00". */
export function clockSpan(model: Model, experiment: Record<string, unknown>): string | null {
  const end = timeSeconds(own(experiment, "length"));
  const start = timeSeconds(own(experiment, "warmup") ?? "0 s");
  if (end === null || start === null || start < 0 || start >= end || !hasHours(model)) return null;
  return `On the clock: results from ${onDay(start)} to ${onDay(end, true)}`;
}
