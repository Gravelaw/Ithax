/**
 * How many runs an experiment asks for, and how long they may take here, before it is run
 * (issue 111; research note `docs/research/m21-run-count.md`, spec 3 "Experiment").
 *
 * The count is the experiment's scenarios (one when it lists none) times its repeat runs.
 * The time is not guessed: it is read from the last finished run of the same experiment,
 * as that run's time per run on this machine times the runs asked for, over the workers.
 */
import type { Experiment, Model, Run, Summary } from "../api/types";
import { own } from "../canvas/own";
import { scenariosOf, searchable } from "./experiment";

/** Spec 1's defaults: an experiment's `replications`, a search's `budget` and `replications`. */
export const DEFAULT_REPLICATIONS = 30;
export const DEFAULT_BUDGET = 50;
export const DEFAULT_SEARCH_REPLICATIONS = 10;
/** Past this many scenarios a search is suggested (owner decision B6's threshold). */
export const MANY_SCENARIOS = 20;

/** `value` as an object's fields, or `null` when it is not a plain object. */
function fields(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

/** A whole number at least `low`, else `fallback` (the service reports a bad value). */
function whole(value: unknown, low: number, fallback: number): number {
  return typeof value === "number" && Number.isInteger(value) && value >= low ? value : fallback;
}

export interface RunCount {
  scenarios: number;
  replications: number;
  runs: number;
}

/** The runs a plain experiment asks for: scenarios (at least one) × repeat runs. */
export function runCountOf(experiment: Experiment): RunCount {
  const scenarios = Math.max(1, scenariosOf(experiment).length);
  const replications = whole(own(experiment, "replications"), 2, DEFAULT_REPLICATIONS);
  return { scenarios, replications, runs: scenarios * replications };
}

export interface SearchCount {
  /** The settings the parameters searched can take, or `null` for a continuous range. */
  combinations: number | null;
  budget: number;
  replications: number;
}

/** The variables a search varies: those it lists, else every parameter with a range. */
function variablesOf(model: Model, search: Record<string, unknown>): string[] {
  const listed = search.variables;
  if (Array.isArray(listed)) return listed.filter((item) => typeof item === "string");
  return searchable(model);
}

/**
 * The number of settings an integer variable's `min`..`max` holds, or `null` when the
 * variable is not an integer parameter with whole bounds (a continuous range).
 */
function settingsOf(model: Model, name: string): number | null {
  const parameter = model.parameters?.[name];
  if (parameter === undefined || parameter.type !== "integer") return null;
  const { min, max } = parameter;
  if (typeof min !== "number" || typeof max !== "number") return null;
  if (!Number.isInteger(min) || !Number.isInteger(max) || max < min) return null;
  return max - min + 1;
}

/** What a search set on the experiment covers, or `null` when it has none. */
export function searchCountOf(model: Model, experiment: Experiment): SearchCount | null {
  const search = fields(own(experiment, "search"));
  if (search === null) return null;
  let combinations: number | null = 1;
  for (const name of variablesOf(model, search)) {
    const settings = settingsOf(model, name);
    combinations = settings === null || combinations === null ? null : combinations * settings;
  }
  return {
    combinations,
    budget: whole(search.budget, 1, DEFAULT_BUDGET),
    replications: whole(search.replications, 2, DEFAULT_SEARCH_REPLICATIONS),
  };
}

/** The last finished run of `experimentId`, newest by its end, among `runs`. */
export function lastFinished(runs: readonly Run[], experimentId: string): Run | null {
  let found: Run | null = null;
  for (const run of runs) {
    if (run.state !== "done" || run.experiment_id !== experimentId) continue;
    if (run.started === null || run.ended === null) continue;
    if (found === null || (found.ended ?? "") < run.ended) found = run;
  }
  return found;
}

/**
 * Seconds per run on this machine from a finished run and its summary: its duration ×
 * `workers` ÷ its runs. `null` for a search's run, whose runs are not its summary's
 * scenarios × replications, or when a time or a count cannot be read.
 */
export function secondsPerRun(run: Run, summary: Summary, workers: number): number | null {
  if (run.started === null || run.ended === null || "search" in summary) return null;
  const seconds = (Date.parse(run.ended) - Date.parse(run.started)) / 1000;
  const replications = summary.replications;
  const scenarios = fields(summary.scenarios);
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  if (typeof replications !== "number" || replications < 1 || scenarios === null) return null;
  const runs = Math.max(1, Object.keys(scenarios).length) * replications;
  return (seconds * Math.max(1, Math.min(workers, runs))) / runs;
}

/** Seconds `runs` take at `perRun` seconds each on `workers` workers. */
export function estimateSeconds(perRun: number, runs: number, workers: number): number {
  return (perRun * runs) / Math.max(1, Math.min(workers, runs));
}

/** Whether to point to a search: none set, and too long for the limit or too many scenarios. */
export function suggestsSearch(
  count: RunCount,
  hasSearch: boolean,
  estimate: number | null,
  limit: number,
): boolean {
  if (hasSearch) return false;
  return count.scenarios > MANY_SCENARIOS || (estimate !== null && estimate > limit);
}

function plural(count: number, one: string, many: string): string {
  return `${count.toLocaleString("en")} ${count === 1 ? one : many}`;
}

/** "2 scenarios × 30 repeat runs = 60 runs, up to 8 at a time". */
export function countText(count: RunCount, workers: number | null): string {
  const text =
    `${plural(count.scenarios, "scenario", "scenarios")} × ` +
    `${plural(count.replications, "repeat run", "repeat runs")} = ` +
    plural(count.runs, "run", "runs");
  return workers === null ? text : `${text}, up to ${Math.min(workers, count.runs)} at a time`;
}

/** The most runs a search takes: in each scenario, its candidates' runs, then the confirmation. */
export function searchRuns(count: RunCount, search: SearchCount): number {
  return count.scenarios * (search.budget * search.replications + count.replications);
}

/** "A search over 121 combinations ...: at most 50 candidates × 10 repeat runs, then ...". */
export function searchText(count: RunCount, search: SearchCount, workers: number | null): string {
  const range =
    search.combinations === null
      ? "a continuous range of the parameters searched"
      : `${plural(search.combinations, "combination", "combinations")} of the parameters searched`;
  const each = count.scenarios === 1 ? "" : ` in each of ${count.scenarios} scenarios`;
  const total = searchRuns(count, search);
  const text =
    `A search over ${range}: at most ${plural(search.budget, "candidate", "candidates")} × ` +
    `${plural(search.replications, "repeat run", "repeat runs")}, then ` +
    `${plural(count.replications, "repeat run", "repeat runs")} to confirm the best${each}` +
    ` = at most ${plural(total, "run", "runs")}`;
  return workers === null ? text : `${text}, up to ${Math.min(workers, total)} at a time`;
}
