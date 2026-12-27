/**
 * How many runs an experiment asks for, and how long they may take here, before it is run
 * (issue 111; research note `docs/research/m21-run-count.md`, spec 3 "Experiment").
 *
 * The count is the experiment's scenarios (one when it lists none) times its repeat runs;
 * a search's follows the rules of `src/ithax/runs/search.py`. The time is not guessed: it
 * is read from the last finished run of the same experiment that was not a search, taken where
 * the next one runs, at the same run length and warm-up: the time it took to start, and the
 * time of a run times the rounds the runs asked for take there (issue 739).
 */

import type { Engine, Experiment, Model, Run, Summary } from "../api/types";
import { parameterOf, searchable } from "../canvas/model";
import { isDeterministic } from "../canvas/notations/registry";
import { own } from "../canvas/own";
import { counted, plural } from "../components/counts";
import { timeSeconds } from "../results/display";
import { scenariosOf } from "./experiment";

/** Spec 1's defaults: an experiment's `replications`, a search's `budget` and `replications`. */
export const DEFAULT_REPLICATIONS = 30;
export const DEFAULT_BUDGET = 50;
export const DEFAULT_SEARCH_REPLICATIONS = 10;
/** Past this many scenarios a search is suggested (owner decision B6's threshold). */
export const MANY_SCENARIOS = 20;
/** A sketch runs at most this many repeat runs a stage (`ithax.runs.fidelity`). */
export const SKETCH_REPLICATIONS = 5;
/**
 * The search's rules (`ithax.runs.search`, `ithax.runs.ranking`, `ithax.runs.pareto`): the
 * candidates besides the baseline in a confirmation group, the most settings KN compares,
 * and the most of a Pareto front confirmed.
 */
export const CONFIRM_GROUP = 3;
export const MAX_COMPARED = 500;
export const FRONT_CONFIRMED = 20;
/** How many of the newest finished runs are read for a pace before giving up. */
export const PACE_LOOKBACK = 10;

/** `value` as an object's fields, or `null` when it is not a plain object. */
export function fields(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

/** A whole number at least `low`, else `fallback` (the service reports a bad value). */
function whole(value: unknown, low: number, fallback: number): number {
  return typeof value === "number" && Number.isInteger(value) && value >= low ? value : fallback;
}

/** Whether a run of `model` is a sketch: a quick preview of an answer. */
export function isSketch(model: Model): boolean {
  return fields(model.run)?.fidelity === "sketch";
}

/** The repeat runs a stage runs: as asked, or at most five in a sketch. */
function ran(model: Model, replications: number): number {
  return isSketch(model) ? Math.min(SKETCH_REPLICATIONS, replications) : replications;
}

export interface RunCount {
  scenarios: number;
  replications: number;
  runs: number;
}

/** The runs a plain experiment asks for: scenarios (at least one) × repeat runs (one in a
 * deterministic domain, at most five in a sketch). */
export function runCountOf(model: Model, experiment: Experiment): RunCount {
  const scenarios = Math.max(1, scenariosOf(experiment).length);
  // Review r635e: a system dynamics run is one replication, not spec 1's default of 30.
  const asked = isDeterministic(model.domain)
    ? 1
    : whole(own(experiment, "replications"), 2, DEFAULT_REPLICATIONS);
  const replications = ran(model, asked);
  return { scenarios, replications, runs: scenarios * replications };
}

/** How a search confirms: the top three (then the next three), KN's choice, or a front. */
export type Confirmation = "top_three" | "kn" | "front";

export interface SearchPlan {
  /** The settings the parameters searched can take, or `null` for a continuous range. */
  combinations: number | null;
  /** Every combination is run (they fit the budget); otherwise at most `candidates`. */
  exhaustive: boolean;
  /** Candidates at the search stage, the baseline included. */
  candidates: number;
  /** Repeat runs a candidate at the search stage. */
  replications: number;
  confirmation: Confirmation;
  /** Candidates confirmed first, the baseline included: the plan (KN may choose the
   * baseline, and confirm it alone), or at most, for a front. */
  confirmed: number;
  /** Runs KN's first stage adds: every candidate again × the search's repeat runs. */
  selection: number;
  /** Whether the model has constraints (a broken one keeps a candidate from confirmation). */
  constrained: boolean;
  /** Whether KN's rule allows it apart from the number of candidates compared. */
  knRule: boolean;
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
  const parameter = parameterOf(model, name);
  if (parameter === undefined || parameter.type !== "integer") return null;
  const { min, max } = parameter;
  if (typeof min !== "number" || typeof max !== "number") return null;
  if (!Number.isInteger(min) || !Number.isInteger(max) || max < min) return null;
  return max - min + 1;
}

/** How a search of `candidates` confirms (`search.py` `select`, `ranking.selection_reason`). */
function confirmationOf(
  model: Model,
  search: Record<string, unknown>,
  candidates: number,
): Confirmation {
  const objectives = search.objectives;
  if (Array.isArray(objectives) && objectives.length > 1) return "front";
  return knApplies(model, search) && candidates >= 2 && candidates <= MAX_COMPARED
    ? "kn"
    : "top_three";
}

/** Whether KN's rule allows it apart from the number of candidates: an indifference zone,
 * no constraints, not a sketch (`ranking.selection_reason`). */
function knApplies(model: Model, search: Record<string, unknown>): boolean {
  return search.indifference_zone !== undefined && !hasConstraints(model) && !isSketch(model);
}

function hasConstraints(model: Model): boolean {
  return Array.isArray(model.constraints) && model.constraints.length > 0;
}

/** Candidates besides the baseline confirmed first, as planned: the best three, KN's
 * choice, or up to 20 of a front. */
const OTHERS_CONFIRMED: Readonly<Record<Confirmation, number>> = {
  top_three: CONFIRM_GROUP,
  kn: 1,
  front: FRONT_CONFIRMED,
};

/** What a search set on the experiment runs, or `null` when it has none. */
export function searchPlanOf(model: Model, experiment: Experiment): SearchPlan | null {
  const search = fields(own(experiment, "search"));
  if (search === null) return null;
  let combinations: number | null = 1;
  for (const name of variablesOf(model, search)) {
    const settings = settingsOf(model, name);
    combinations = settings === null || combinations === null ? null : combinations * settings;
  }
  const budget = whole(search.budget, 1, DEFAULT_BUDGET);
  const exhaustive = combinations !== null && combinations <= budget;
  const candidates = exhaustive && combinations !== null ? combinations : budget;
  const confirmation = confirmationOf(model, search, candidates);
  const replications = ran(model, whole(search.replications, 2, DEFAULT_SEARCH_REPLICATIONS));
  return {
    combinations,
    exhaustive,
    candidates,
    replications,
    confirmation,
    confirmed: 1 + Math.min(OTHERS_CONFIRMED[confirmation], candidates - 1),
    // KN's first stage runs every candidate compared again, n0 = the search's replications
    // each (`search.py` `select`, `ranking.run_kn`); later rounds are not known ahead.
    selection: confirmation === "kn" ? candidates * replications : 0,
    constrained: hasConstraints(model),
    knRule: knApplies(model, search) && confirmation !== "front",
  };
}

/** A search's stages, as `search.py` names its evaluations' folders. */
export type Stage = "search" | "selection" | "confirmation";

/** The runs a search plans by stage across `count`'s scenarios, each searched on its own:
 * `ithax.runs.search.planned_replications` for each scenario. */
export function stagePlan(count: RunCount, plan: SearchPlan): Record<Stage, number> {
  return {
    search: count.scenarios * plan.candidates * plan.replications,
    selection: count.scenarios * plan.selection,
    confirmation: count.scenarios * plan.confirmed * count.replications,
  };
}

/** The runs a search plans in all. */
export function searchRuns(count: RunCount, plan: SearchPlan): number {
  const stages = stagePlan(count, plan);
  return stages.search + stages.selection + stages.confirmation;
}

export type Qualifier = "planned" | "up to";

/**
 * The one rule for how a search's count is said (reviews of pull request 635, rule 8;
 * `docs/decisions/2026-12-17-the-run-count-is-the-plan.md`): an adaptive search cannot be
 * forecast, so the screen shows its plan, the service's own (`planned_replications`), and
 * names each stage that can change it (`caveatsOf`). "Up to" only for a front, whose plan
 * no run passes; every other search's figure is "Planned:".
 */
export function searchQualifier(plan: SearchPlan): Qualifier {
  return plan.confirmation === "front" ? "up to" : "planned";
}

/**
 * The ways a search's runs can depart from its plan, as `ithax.runs.search.DEPARTURES`
 * names them, in its order (reviews r635d to r635f of pull request 635). The service decides
 * which apply (`PlannedRuns.departures`); `departuresOf` gives the same from the model, and
 * `tests/fixtures/run_counts.json` holds the two to equality.
 */
export const DEPARTURES = [
  "kn_more",
  "baseline_only",
  "kn_if_short",
  "groups_more",
  "optuna_short",
  "undefined_fewer",
  "constraint_fewer",
] as const;
export type Departure = (typeof DEPARTURES)[number];

/** A way a search's runs can depart from its plan: its key, what it says, and the stages it
 * can add runs to or run fewer of. */
export interface Caveat {
  key: Departure;
  text: string;
  more: readonly Stage[];
  fewer: readonly Stage[];
}

/** KN's cap on a setting's repeat runs (`ithax.runs.ranking`: at least 1,000, or 10 × n0). */
export const KN_REPLICATION_CAP = 1000;

/** The departures that can apply to a search's plan (`search.py` `_departures`): none for a
 * front, whose figure is "up to". */
export function departuresOf(plan: SearchPlan): Departure[] {
  if (plan.confirmation === "front") return [];
  const kn = plan.confirmation === "kn";
  const applies: Record<Departure, boolean> = {
    kn_more: kn,
    baseline_only: kn,
    kn_if_short: plan.knRule && plan.candidates > MAX_COMPARED,
    groups_more: plan.candidates > plan.confirmed,
    // One candidate, the baseline, is always run and confirmed (review r635g).
    optuna_short: !plan.exhaustive && plan.candidates > 1,
    undefined_fewer: plan.candidates > 1,
    constraint_fewer: plan.constrained && plan.candidates > 1,
  };
  return DEPARTURES.filter((key) => applies[key]);
}

/** What each departure says, and the stages it can change. */
function caveatOf(key: Departure, plan: SearchPlan): Caveat {
  const cap = Math.max(KN_REPLICATION_CAP, 10 * plan.replications);
  const caveats: Record<Departure, Omit<Caveat, "key">> = {
    kn_more: {
      text: `KN can run more, up to ${plural(cap, "repeat run", "repeat runs")} a setting`,
      more: ["selection"],
      fewer: [],
    },
    baseline_only: {
      text: "KN confirms only the baseline when it chooses it",
      more: [],
      fewer: ["confirmation"],
    },
    kn_if_short: {
      text: `KN can run if the search compares ${MAX_COMPARED} settings or fewer`,
      more: ["selection"],
      // KN then confirms the baseline and its choice, not the best three.
      fewer: ["confirmation"],
    },
    groups_more: {
      text: `the confirmation can add groups of ${CONFIRM_GROUP}`,
      more: ["confirmation"],
      fewer: [],
    },
    optuna_short: {
      text: "Optuna can stop sooner when settings repeat",
      more: [],
      fewer: ["search", "selection", "confirmation"],
    },
    undefined_fewer: {
      text: "settings with no value for the objective are not run again",
      more: [],
      fewer: ["selection", "confirmation"],
    },
    constraint_fewer: {
      text: "settings that break a constraint are not confirmed",
      more: [],
      fewer: ["confirmation"],
    },
  };
  return { key, ...caveats[key] };
}

/** The caveats of a search's plan, one for each departure that can apply. */
export function caveatsOf(plan: SearchPlan): Caveat[] {
  return departuresOf(plan).map((key) => caveatOf(key, plan));
}

/** The caveats as one sentence, or "" for none. */
export function caveatText(caveats: readonly Caveat[]): string {
  if (caveats.length === 0) return "";
  const text = caveats.map((caveat) => caveat.text).join("; ");
  return `${text[0]?.toUpperCase()}${text.slice(1)}.`;
}

/** Where a run goes: its target and, for `remote`, the host the service uses. */
export interface Place {
  target: unknown;
  host: string | null;
}

/** The model's `run.target`, `local` when it has none (spec 1). */
export function targetOf(model: Model): unknown {
  return fields(model.run)?.target ?? "local";
}

/**
 * Where the next run with `target` goes: for `remote`, on `remoteHost`, the host that
 * `GET /v1/system` names, since one stored in Settings after the service started is not used
 * until it restarts (review of pull request 746).
 */
export function placeOf(target: unknown, remoteHost: string | null): Place {
  return { target, host: target === "remote" ? remoteHost : null };
}

/**
 * Whether the engine of `domain` runs replications at the same time, as `GET /v1/engines` lists
 * it: the `named` one, the model's or its domain's default; without a name every engine of the
 * domain must agree. `null` when it is not known.
 */
export function runsTogether(
  engines: readonly Engine[],
  domain: unknown,
  named?: unknown,
): boolean | null {
  const found = engines
    .filter((engine) => engine.domains.some((name) => name === domain))
    .filter((engine) => named === undefined || engine.name === named)
    .map((engine) => engine.parallel_modes.includes("replications"));
  const [first] = found;
  return first !== undefined && found.every((together) => together === first) ? first : null;
}

/**
 * How many runs go at a time at `place`, or `null` when it is not known (issue 749) or the
 * engine runs them one after another (issue 748). The newest of `finished`, the finished runs
 * there, that says when its replications ran tells which; with none, `parallel` does for a run
 * here (`runsTogether`). Here the number is the service's `workers`, or the fewer that its
 * engine runs at most; on the remote host its
 * cores, which only such a run records.
 */
export function atOnceAt(
  place: Place,
  workers: number | null,
  finished: readonly Run[],
  parallel: boolean | null,
): number | null {
  const last = finished.find((run) => run.replicating)?.replicating;
  if (place.target === "remote") return last?.at_once ?? null;
  const together = last ? last.at_once !== null : parallel;
  return together && workers !== null ? Math.min(workers, last?.at_most ?? workers) : null;
}

function ranAt(run: Run, place: Place): boolean {
  return run.target === place.target && (run.target !== "remote" || run.host === place.host);
}

/** The finished runs of `experimentId` at `place` with both times, the newest end first: a run
 * on another machine does not say how long one takes on this. */
export function finishedNewestFirst(
  runs: readonly Run[],
  experimentId: string,
  place: Place,
): Run[] {
  const ended = (run: Run) => run.ended ?? "";
  return runs
    .filter(
      (run) =>
        run.state === "done" &&
        run.experiment_id === experimentId &&
        ranAt(run, place) &&
        run.started !== null &&
        run.ended !== null,
    )
    .sort((a, b) => (ended(a) < ended(b) ? 1 : ended(a) > ended(b) ? -1 : 0));
}

/** The run's length and warm-up as the experiment has them now, in seconds. */
export interface Timing {
  length: number | null;
  warmup: number | null;
}

/** The experiment's length and warm-up in seconds; a warm-up left out is 0 s (spec 1). */
export function timingOf(experiment: Experiment): Timing {
  const warmup = own(experiment, "warmup");
  return {
    length: timeSeconds(own(experiment, "length")),
    warmup: warmup === undefined ? 0 : timeSeconds(warmup),
  };
}

/** Whether a run's summary is of a search: one `search`, or one per scenario (`searches`). */
export function isSearchSummary(summary: Summary): boolean {
  return "search" in summary || "searches" in summary;
}

/**
 * Whether a run's summary records a length and warm-up that differ from `timing`; `false`
 * when it records neither (a run from before it did) or `timing` cannot be read.
 */
export function timingChanged(summary: Summary, timing: Timing): boolean {
  const { length, warmup } = summary;
  if (typeof length !== "number" || typeof warmup !== "number") return false;
  if (timing.length === null || timing.warmup === null) return false;
  return !same(length, timing.length) || !same(warmup, timing.warmup);
}

function same(value: unknown, now: number | null): boolean {
  return (
    typeof value === "number" &&
    now !== null &&
    Math.abs(value - now) <= 1e-9 * Math.max(1, Math.abs(now))
  );
}

/**
 * How long a finished run took, split into what its replications took and the rest (issue 739):
 * a run takes about 2 s to start and end, however many it runs.
 */
export interface RunPace {
  /** Seconds before and after the replications, or `null` for a run that did not record when its first
   * started: its estimates then scale the whole of it. */
  start: number | null;
  /** Seconds one replication takes. */
  perRun: number;
  /** How many replications the next run there has at once. */
  atOnce: number;
}

/** The seconds from the first replication's start to the last one's end, how many could run at
 * once and how many at most; `null` when the run does not say, or says a time longer than it. */
function replicated(
  run: Run,
  seconds: number,
): { seconds: number; atOnce: number | null; atMost: number } | null {
  const found = run.replicating;
  if (!found?.ended) return null;
  const took = (Date.parse(found.ended) - Date.parse(found.started)) / 1000;
  if (!(took >= 0 && took <= seconds)) return null;
  return {
    seconds: took,
    atOnce: found.at_once,
    atMost: found.at_most ?? Number.POSITIVE_INFINITY,
  };
}

/**
 * The pace where a finished run ran, from it and its summary: the time of its replications ÷
 * the rounds they ran in, beside its start. The next run there has as many at once as this one
 * could, except that a local run has the service's `workers`, which may have changed since,
 * or the fewer that its engine runs at most; an engine that runs them one after another has one. `null` for a search's run (whose runs are
 * not its summary's scenarios × replications), for a run of another length or warm-up than
 * `timing`, or when a time or a count cannot be read.
 */
export function paceOf(
  run: Run,
  summary: Summary,
  workers: number,
  timing: Timing,
): RunPace | null {
  if (run.started === null || run.ended === null || isSearchSummary(summary)) return null;
  if (!same(summary.length, timing.length) || !same(summary.warmup, timing.warmup)) return null;
  const seconds = (Date.parse(run.ended) - Date.parse(run.started)) / 1000;
  const replications = summary.replications;
  const scenarios = fields(summary.scenarios);
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  if (typeof replications !== "number" || replications < 1 || scenarios === null) return null;
  const runs = Math.max(1, Object.keys(scenarios).length) * replications;
  const found = replicated(run, seconds);
  if (found === null) {
    return { start: null, perRun: (seconds * together(workers, runs)) / runs, atOnce: workers };
  }
  const last = found.atOnce ?? 1;
  return {
    start: seconds - found.seconds,
    perRun: found.seconds / rounds(runs, last),
    atOnce:
      found.atOnce === null || run.target === "remote" ? last : Math.min(workers, found.atMost),
  };
}

function together(workers: number, runs: number): number {
  return Math.max(1, Math.min(workers, runs));
}

/** The rounds `runs` take, `atOnce` at a time: 5 runs 4 at a time take the time of two, not
 * of 1.25, since a replication is not divided among the workers. */
function rounds(runs: number, atOnce: number): number {
  return Math.ceil(runs / Math.max(1, atOnce));
}

/** Runs the service starts together: `starts` times, each with `runs` runs. A plain experiment
 * starts once; a search starts for each candidate of each stage. */
export interface Batch {
  starts: number;
  runs: number;
}

/** What `count`, or the search `plan` over it, starts. */
export function batchesOf(count: RunCount, plan: SearchPlan | null): Batch[] {
  if (plan === null) return [{ starts: 1, runs: count.runs }];
  const stages = stagePlan(count, plan);
  return [
    { starts: stages.search / plan.replications, runs: plan.replications },
    { starts: stages.selection / plan.replications, runs: plan.replications },
    { starts: stages.confirmation / count.replications, runs: count.replications },
  ];
}

/** Seconds `batches` take at `pace`. */
export function estimateSeconds(pace: RunPace, batches: readonly Batch[]): number {
  const { start, perRun, atOnce } = pace;
  if (start === null) {
    const runs = batches.reduce((total, batch) => total + batch.starts * batch.runs, 0);
    return (perRun * runs) / together(atOnce, runs);
  }
  return batches.reduce(
    (total, { starts, runs }) => total + starts * (start + perRun * rounds(runs, atOnce)),
    0,
  );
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

function atATime(text: string, atOnce: number | null, runs: number): string {
  return atOnce === null ? text : `${text}, up to ${counted(Math.min(atOnce, runs))} at a time`;
}

/** "2 scenarios × 30 repeat runs = 60 runs, up to 8 at a time". */
export function countText(count: RunCount, atOnce: number | null): string {
  const text =
    `${plural(count.scenarios, "scenario", "scenarios")} × ` +
    `${plural(count.replications, "repeat run", "repeat runs")} = ` +
    plural(count.runs, "run", "runs");
  return atATime(text, atOnce, count.runs);
}

/** What the search stage runs: every combination, or at most the budget's candidates. */
function stageText(plan: SearchPlan): string {
  const each = `× ${plural(plan.replications, "repeat run", "repeat runs")}`;
  if (plan.exhaustive && plan.combinations !== null) {
    return `every one of the ${plural(plan.combinations, "combination", "combinations")} ${each}`;
  }
  const range =
    plan.combinations === null
      ? "a continuous range"
      : plural(plan.combinations, "combination", "combinations");
  return `${range}, at most ${plural(plan.candidates, "candidate", "candidates")} ${each}`;
}

/** What the first confirmation runs. */
function confirmText(count: RunCount, plan: SearchPlan): string {
  const each = `× ${plural(count.replications, "repeat run", "repeat runs")}`;
  const others = plan.confirmed - 1;
  if (plan.confirmation === "kn") {
    return `then KN runs each candidate ${plural(plan.replications, "time", "times")} more, and the baseline and its choice ${each} confirm`;
  }
  if (plan.confirmation === "front") {
    return `then the baseline and up to ${plural(others, "candidate", "candidates")} of the front ${each} confirm`;
  }
  if (others === 0) return `then the baseline ${each} confirms`;
  return `then the baseline and the best ${others} ${each} confirm`;
}

/** "A search of every one of the 5 combinations × 10 repeat runs, then ...": its plan. */
export function searchText(count: RunCount, plan: SearchPlan): string {
  const scenarios =
    count.scenarios === 1 ? "" : `, in each of ${counted(count.scenarios)} scenarios`;
  return `A search of ${stageText(plan)}, ${confirmText(count, plan)}${scenarios}`;
}

/** What a run of `experiment` runs, in a line, without how many go at a time. */
export function runsText(model: Model, experiment: Experiment): string {
  const count = runCountOf(model, experiment);
  const plan = searchPlanOf(model, experiment);
  return plan === null ? countText(count, null) : planText(count, plan, null);
}

/** "Planned: 170 runs, up to 4 at a time", or "Up to 200 runs ..." for a front. */
export function planText(count: RunCount, plan: SearchPlan, atOnce: number | null): string {
  const total = searchRuns(count, plan);
  const lead = searchQualifier(plan) === "up to" ? "Up to" : "Planned:";
  return atATime(`${lead} ${plural(total, "run", "runs")}`, atOnce, total);
}
