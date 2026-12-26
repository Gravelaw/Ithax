/**
 * How long a run has run and how much longer it takes (spec 3 "Run monitor"; issue 592).
 */
import type { Run } from "../api/types";
import { clockText } from "../results/display";

/** A run's share done and its time so far from which an estimate is told. */
export const LEAST_SHARE = 0.05;
export const LEAST_SECONDS = 5;

/** Whether a run's share done moves evenly with time: its repeat runs are alike. A search checks its
 * best settings with more of them, a chain counts models, and a plan says nothing until solved. */
export function isEven(run: Run): boolean {
  return run.experiment_id !== null && !run.chain && run.size?.search === false;
}

/** The seconds left of a run that has run for `seconds` and had done `share` when it last said so,
 * `ago` seconds before: it counts down between two reports. `null` while it is too early. */
export function secondsLeft(seconds: number, share: number, ago = 0): number | null {
  if (!(share >= LEAST_SHARE && share < 1 && seconds >= LEAST_SECONDS)) return null;
  const left = (seconds - ago) / share - seconds;
  // Past the end it was to have, all that is known is that it was slower than its share said.
  return left > 0 ? left : seconds / share - seconds;
}

/** "About 35 s left": to 5 s below a minute, and to the minute above. */
export function leftText(seconds: number): string {
  const step = seconds < 57.5 ? 5 : 60;
  return `About ${clockText(Math.max(step, Math.round(seconds / step) * step))} left`;
}

/** How long a run that ended took, in seconds; `null` for one that never started. */
export function tookSeconds({ started, ended }: Run): number | null {
  const took = started === null || ended === null ? null : Date.parse(ended) - Date.parse(started);
  return took === null || !(took >= 0) ? null : took / 1000;
}
