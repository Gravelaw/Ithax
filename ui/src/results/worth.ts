/**
 * What a limit of a plan is worth, and between which of its numbers, in words (issue 1157; spec 2
 * "What a limit is worth").
 */
import { NO_DUAL, planNumber } from "./display";
import type { LimitWorth, PlanLimit } from "./summary";

/** The most limits told in a sentence; the table has them all. */
export const MOST_TOLD = 5;

/** What one more of a limit changes the goal by: of its two worths the one for more. */
export function worthOfMore({ dual, worth }: PlanLimit): number | null {
  return worth?.sides != null ? worth.sides.more : dual;
}

/** "between 300 and 800", "from 225 up", "up to 600"; empty for no end on either side. */
function between({ from, to }: LimitWorth): string {
  if (from !== null && to !== null) return `between ${planNumber(from)} and ${planNumber(to)}`;
  if (from !== null) return `from ${planNumber(from)} up`;
  return to === null ? "" : `up to ${planNumber(to)}`;
}

/** The numbers of a limit over which its worth holds, for the table. */
export function rangeText({ worth }: PlanLimit): string {
  if (worth === undefined || worth.oneMore !== undefined) return "not given";
  const words = between(worth) || "always";
  return worth.sides === null ? words : `${words}, more and less differ`;
}

/** "adds 4 to the goal", "takes 4 off the goal", "changes nothing"; `each` for a rate, which a
 * range shorter than one unit does not reach. */
function change(value: number, noise: number, each = ""): string {
  if (Math.abs(value) <= noise) return "changes nothing";
  const size = planNumber(Math.abs(value));
  return value > 0 ? `adds ${size} to the goal${each}` : `takes ${size} off the goal${each}`;
}

const EACH = " for each unit";

function sentence({ name, dual, worth }: PlanLimit, noise: number): string | null {
  if (worth === undefined) return null;
  if (worth.oneMore === null) return `One more of ${name} leaves no plan.`;
  if (worth.oneMore !== undefined) {
    return `One more of ${name} ${change(worth.oneMore, noise)}, with the plan made again for it.`;
  }
  if (worth.sides !== null) {
    const { more, less } = worth.sides;
    const up = worth.to === null ? "" : `, up to ${planNumber(worth.to)}`;
    const down = worth.from === null ? "" : `, down to ${planNumber(worth.from)}`;
    const first = more === null ? "leaves no plan" : `${change(more, noise, EACH)}${up}`;
    // What one less changes is the other way round.
    const second = less === null ? "leaves no plan" : `${change(-less, noise, EACH)}${down}`;
    return `${name} is not worth one number here, as more limits meet at this plan than fix it: raising it ${first}; lowering it ${second}.`;
  }
  if (dual === null) return null;
  const range = between(worth);
  return `Raising ${name} ${change(dual, noise, EACH)}${range === "" ? "" : `, while the limit is ${range}`}.`;
}

/** What one more of a limit changes the goal by, for a table or the report. */
export function worthText(limit: PlanLimit, noise: number): string {
  const worth = worthOfMore(limit);
  if (worth !== null) return planNumber(worth, noise);
  return limit.dual === null ? NO_DUAL : "no plan";
}

/** The limits that hold the plan back, those worth most first, each in a sentence. */
export function worthSentences(limits: readonly PlanLimit[], noise: number): string[] {
  const noPlan = ({ worth }: PlanLimit) =>
    worth?.oneMore === null || worth?.sides?.more === null || worth?.sides?.less === null;
  const size = ({ dual, worth }: PlanLimit) =>
    Math.max(
      ...[worth?.oneMore, worth?.sides?.more, worth?.sides?.less, worth?.sides ? null : dual].map(
        (value) => Math.abs(value ?? 0),
      ),
    );
  return limits
    .filter(
      (limit) =>
        limit.tight && (size(limit) > noise || limit.worth?.oneMore === 0 || noPlan(limit)),
    )
    .sort((one, other) => size(other) - size(one))
    .flatMap((limit) => sentence(limit, noise) ?? [])
    .slice(0, MOST_TOLD);
}
