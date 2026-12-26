/**
 * Two runs beside each other (spec 3 "Results", Compare with another run; issue 800): two plans by
 * their goal and the decisions that differ, two simulations by chosen measures. They are two runs,
 * not the options of one, so a difference has no likely range of its own.
 */
import type { Estimate, Finding, Summary } from "../api/types";
import { NOISE, planNumber, UNDEFINED } from "./display";
import { type Units, unitsBeside } from "./measureUnits";
import { goalOf } from "./Plan";
import type { Cell } from "./sideBySide";
import {
  dependsOnStep,
  hasWarning,
  keyNumbersOf,
  noiseOf,
  type Scenario,
  type Solution,
  solutionOf,
} from "./summary";

export interface Results {
  summary: Summary;
  findings: readonly Finding[];
}

export interface ChangedDecision {
  name: string;
  /** `null` where the plan does not have the decision. */
  before: number | null;
  after: number | null;
}

export interface PlanPair {
  first: Solution;
  second: Solution;
  /** What each plan is the best at, where its run told it. */
  goals: [string | null, string | null];
  /** Whether the two goals are the same, so that their values can be set against each other;
   * `null` where a run did not tell its goal, or not in full. */
  sameGoal: boolean | null;
  /** Whether each run has a plan: one that is infeasible or unbounded has none. */
  found: [boolean, boolean];
  /** The largest change first; empty unless both runs have a plan. */
  changed: ChangedDecision[];
  /** How many decisions the two plans have alike. */
  same: number;
  /** The size up to which a decision, or a change of one, reads as 0. */
  noise: number;
  /** The same for a change of the goal: a billionth of it, as solvers round the same goal. */
  goalNoise: number;
  /** Whether other plans reach the goal of either run too (W211), so that their decisions can
   * differ though nothing was gained. */
  isOneOfMany: boolean;
}

/** Goals told by their size or a table's name (`_goal_text` in `findings/rules.py`): the same words
 * can stand for other numbers. */
const NOT_IN_FULL = / of the objective in the model$|\S times \S/;

function sameGoal([one, two]: PlanPair["goals"]): boolean | null {
  if (one === null || two === null) return null;
  if (one !== two) return false;
  return NOT_IN_FULL.test(one) ? null : true;
}

/** The plans of two runs, each its best for the main goal. */
export function planPair(one: Results, two: Results): PlanPair {
  const [first, second] = [solutionOf(one.summary), solutionOf(two.summary)];
  const goals: PlanPair["goals"] = [goalOf(one.findings), goalOf(two.findings)];
  const noise = Math.max(noiseOf(first).decisions, noiseOf(second).decisions);
  const [before, after] = [new Map(first.variables), new Map(second.variables)];
  const found: PlanPair["found"] = [hasPlan(first), hasPlan(second)];
  const names = found.includes(false) ? [] : [...new Set([...before.keys(), ...after.keys()])];
  const all = names.map(
    (name): ChangedDecision => ({
      name,
      before: before.get(name) ?? null,
      after: after.get(name) ?? null,
    }),
  );
  const changed = all.filter(
    ({ before, after }) =>
      before === null ||
      after === null ||
      // Two that read alike would be listed for a solver's rounding.
      (Math.abs(after - before) > noise && planNumber(before) !== planNumber(after)),
  );
  const size = (row: ChangedDecision) => Math.abs(changeOf(row) ?? row.after ?? row.before ?? 0);
  return {
    first,
    second,
    goals,
    sameGoal: sameGoal(goals),
    found,
    changed: changed.sort((a, b) => size(b) - size(a)),
    same: all.length - changed.length,
    noise,
    goalNoise: Math.max(
      NOISE.floor,
      NOISE.share * Math.max(Math.abs(first.objective ?? 0), Math.abs(second.objective ?? 0)),
    ),
    isOneOfMany: [one, two].some(({ summary }) => hasWarning(summary, "W211")),
  };
}

const hasPlan = ({ objective, variables }: Solution) => objective !== null || variables.length > 0;

/** What a decision changed by; `null` where one of the plans does not have it. */
export function changeOf({ before, after }: ChangedDecision): number | null {
  return before === null || after === null ? null : after - before;
}

export interface MeasurePair {
  metric: string;
  words: string;
  first: Cell;
  second: Cell;
  difference: Cell;
}

/** The share of a number that its last binary figures can take. */
const ROUNDING = 1e-12;

/** Whether two numbers differ by no more than their last binary figures. */
export function isRounding(one: number | null, two: number | null): boolean {
  if (one === null || two === null) return one === two;
  return Math.abs(one - two) <= ROUNDING * Math.max(Math.abs(one), Math.abs(two));
}

const NONE: Cell = { mean: UNDEFINED, range: "", note: null };

/** Whether two likely ranges share a value; `null` where one of them is not known. */
export function rangesMeet(one: Estimate, two: Estimate): boolean | null {
  if (one.mean === null || two.mean === null) return null;
  if (one.half_width === null || two.half_width === null) return null;
  return Math.abs(one.mean - two.mean) <= one.half_width + two.half_width;
}

/** The measures of an option of each of two runs, in the first's order; one that only the second
 * has comes last. They are in the units of the first's page. */
export function measurePairs(
  [one, first]: [Summary, Scenario],
  [two, second]: [Summary, Scenario],
): MeasurePair[] {
  const units = unitsBeside(one, second);
  const isJudged = !dependsOnStep(one) && !dependsOnStep(two);
  const sides = [first, second].map(
    (option) =>
      new Map(keyNumbersOf(option).map(([name, words, found]) => [name, { words, found }])),
  );
  const names = new Set(sides.flatMap((side) => [...side.keys()]));
  return [...names].map((metric) => {
    const [before, after] = sides.map((side) => side.get(metric));
    return {
      metric,
      words: before?.words ?? after?.words ?? metric,
      first: cellOf(metric, before?.found, units),
      second: cellOf(metric, after?.found, units),
      difference: differenceOf(metric, before?.found, after?.found, { units, isJudged }),
    };
  });
}

function cellOf(metric: string, estimate: Estimate | undefined, units: Units): Cell {
  if (estimate === undefined) return { ...NONE, mean: "not in this run" };
  return {
    mean: units.mean(metric, estimate),
    range: estimate.half_width === null ? "" : units.range(metric, estimate),
    note: null,
  };
}

function differenceOf(
  metric: string,
  one: Estimate | undefined,
  two: Estimate | undefined,
  { units, isJudged }: { units: Units; isJudged: boolean },
): Cell {
  if (one === undefined || two === undefined) return NONE;
  if (one.mean === null || two.mean === null || one.unit !== two.unit) return NONE;
  const meet = rangesMeet(one, two);
  const isNoise = isRounding(one.mean, two.mean);
  if (isNoise && isRounding(one.half_width, two.half_width)) return { ...NONE, mean: "the same" };
  const mean = isNoise ? 0 : two.mean - one.mean;
  const note = !isJudged
    ? "not judged: see the warning"
    : meet === null
      ? "no likely range to judge it by"
      : meet
        ? "the likely ranges overlap"
        : "the likely ranges are apart";
  // Of two exact counts the difference is one too, so it is told in full (`meanText`).
  const half_width = one.half_width === 0 && two.half_width === 0 ? 0 : null;
  return { mean: units.difference(metric, { mean, half_width, unit: one.unit }), range: "", note };
}
