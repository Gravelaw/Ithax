/**
 * How long a run has run and how much longer it takes (spec 3 "Run monitor"; issue 592).
 */
import type { Run } from "../api/types";
import { clockText } from "../results/display";

/** A run's share done and its time so far from which an estimate is told. */
export const LEAST_SHARE = 0.05;
export const LEAST_SECONDS = 5;

/** Whether a run's share done moves evenly with time: it has only repeat runs, or
 * the steps of a deterministic model. A search checks its best settings with more of them, a chain counts models, and a plan says nothing until solved. */
export function isEven(run: Run): boolean {
  return run.experiment_id !== null && !run.chain && run.size?.search === false;
}

/** What a run's share done says of the time: `steady`, that the two go together, or how many
 * repeat runs it has over all its options, and how many of them go on at once. */
export type Pace =
  { kind: "steady" } | { kind: "rounds"; count: number; atOnce: number; hasOptions: boolean };

/** The pace of `run`, or `null` while it is not known how many repeat runs go on at once. */
export function paceOf({ size, replicating }: Run): Pace | null {
  if (!size || !replicating) return null;
  const { scenarios, replications } = size;
  const atOnce = replicating.at_once ?? 1;
  if (replications === null || atOnce === 1) return { kind: "steady" };
  return { kind: "rounds", count: scenarios * replications, atOnce, hasOptions: scenarios > 1 };
}

/** What is left after `seconds` when `share` was done `at` seconds. Repeat runs go in rounds of
 * `atOnce`, which begin together and drift apart, so the last round ends over a while. Those of
 * another option may take longer, so with options it is no less than the share alone says. */
function leftAt(seconds: number, at: number, share: number, pace: Pace): number {
  const even = at / share - seconds;
  if (pace.kind === "steady") return even;
  const { count, atOnce } = pace;
  const finished = Math.max(1, Math.round(share * count));
  const rounds = Math.ceil(finished / atOnce);
  const each = at / rounds;
  const drifting = ((count - finished) / atOnce) * each * (1 - 1 / rounds);
  const left = Math.max(Math.ceil(count / atOnce) * each, at + drifting) - seconds;
  return pace.hasOptions && rounds > 1 ? Math.max(left, even) : left;
}

/** The seconds left of a run that has run for `seconds` and had done `share` when it last said so,
 * `ago` seconds before: it counts down between two reports. `null` while it is too early, and when
 * nothing is known of the end but that it is near. */
export function secondsLeft(
  seconds: number,
  share: number,
  ago: number,
  pace: Pace,
): number | null {
  if (!(share >= LEAST_SHARE && share < 1 && seconds >= LEAST_SECONDS)) return null;
  const left = leftAt(seconds, Math.max(0, seconds - ago), share, pace);
  if (left > 0) return left;
  // Past the end it was to have, all that is known is that it was slower than its share said.
  const slower = leftAt(seconds, seconds, share, pace);
  return slower > 0 ? slower : null;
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
