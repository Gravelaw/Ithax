/**
 * What the Results screen reads from a run's `summary.json` (spec 1 "Run folder and
 * results"; spec 2 "Simulation-based optimization" for `search`, "Mathematical
 * optimization" for a solution). The file is the product's own, but it is read
 * defensively: a part of another shape is not shown, never guessed.
 */

import { asWritten, replacedIn } from "../api/optionNames";
import type { Estimate, Issue, Run, Summary } from "../api/types";
import { hasOwn, own } from "../canvas/own";
import { counted } from "../components/counts";
import {
  confidenceText,
  isDetail,
  metricWords,
  NOISE,
  noiseAmong,
  planNumber,
  type RateUnit,
} from "./display";
import { planTotals, routeLines, routePlanOf } from "./routes";

/** Exactly the sentence spec 3 "Screens" 6 asks for. */
export const NO_WARRANTY = "Simulation results are estimates and carry no warranty.";

/** The footer's sentence for an optimization run, which is not an estimate (issue 426). */
export const PLAN_NO_WARRANTY =
  "Results are the solver's answer to the model as written and carry no warranty.";

export type RunKind = "process" | "search" | "optimization" | "answer";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function numberOrNull(value: unknown): number | null | undefined {
  if (value === null) return null;
  return isNumber(value) ? value : undefined;
}

/**
 * The run's warnings that Results, the side panel of the model and the report show before the
 * answer (issue 1017), in the summary's order. Two are left to a finding: W211, that other plans
 * reach the same goal, to the plan's; and W201, that a queue will grow, to "Cannot keep up", since
 * W201 is about the file as it is written and the finding about what this run showed.
 */
export function warningsOf(summary: Summary): Issue[] {
  if (!Array.isArray(summary.warnings)) return [];
  return summary.warnings.flatMap((item: unknown) => {
    if (!isRecord(item) || typeof item.code !== "string" || typeof item.message !== "string") {
      return [];
    }
    if (item.code === "W211" || item.code === "W201") return [];
    return [
      {
        code: item.code,
        severity: item.severity === "error" ? "error" : "warning",
        component: typeof item.component === "string" ? item.component : null,
        path: typeof item.path === "string" ? item.path : "",
        message: item.message,
        hint: typeof item.hint === "string" ? item.hint : null,
      } satisfies Issue,
    ];
  });
}

/** Whether the numbers depend on the length of the step (W212), so they are no answer. */
export function dependsOnStep(summary: Summary): boolean {
  return warningsOf(summary).some(({ code }) => code === "W212");
}

/** Whether a run has the warning `code`, those that `warningsOf` leaves to a finding included. */
export function hasWarning({ warnings }: Summary, code: string): boolean {
  return Array.isArray(warnings) && warnings.some((item) => isRecord(item) && item.code === code);
}

/** A metric's estimate, when it has the shape spec 1 gives it. */
export function estimateOf(value: unknown): Estimate | null {
  if (!isRecord(value)) return null;
  const mean = numberOrNull(value.mean);
  const half = numberOrNull(value.half_width);
  if (mean === undefined || half === undefined) return null;
  if (typeof value.unit !== "string" || !isNumber(value.n)) return null;
  return { mean, half_width: half, unit: value.unit, n: value.n };
}

/** The estimates of a `metrics` object, in its order; others are left out. */
export function metricsOf(value: unknown): [string, Estimate][] {
  if (!isRecord(value)) return [];
  const found: [string, Estimate][] = [];
  for (const [name, item] of Object.entries(value)) {
    const estimate = estimateOf(item);
    if (estimate !== null) found.push([name, estimate]);
  }
  return found;
}

/** What every summary of a model solved once holds, and what every plan's does. */
const OF_EVERY_ANSWER = ["model", "status", "fidelity_label", "warnings"];
const OF_A_PLAN = ["objective", "variables", "constraints"];

const answerKeys = (summary: Summary): string[] =>
  Object.keys(summary).filter((key) => !OF_EVERY_ANSWER.includes(key));

/** A search run holds `search`, or `searches` within scenarios (issue 254); a process run
 * `scenarios`; an optimization all the keys of a plan; and a model of another domain that is
 * solved once whatever its engine gives (issue 604). */
export function kindOf(summary: Summary): RunKind {
  if (isRecord(summary.search) || isRecord(summary.searches)) return "search";
  if (isRecord(summary.scenarios)) return "process";
  const isPlan =
    OF_A_PLAN.every((key) => hasOwn(summary, key)) ||
    answerKeys(summary).every((key) => OF_A_PLAN.includes(key));
  return isPlan ? "optimization" : "answer";
}

/** Whether the run was simulated, so that it has measures and repeat runs. */
export const isSimulation = (summary: Summary): boolean =>
  ["search", "process"].includes(kindOf(summary));

export const isPlan = (summary: Summary): boolean => kindOf(summary) === "optimization";

export interface Scenario {
  id: string;
  metrics: [string, Estimate][];
}

/** A row of Key numbers: the metric, its name in words and its numbers. */
export type KeyNumber = [name: string, words: string, estimate: Estimate];

/**
 * What Key numbers lists (issue 820): every metric but those with a table of their own
 * (`isDetail`). Where batches or assemblies finish, the count and the rate say that each is one,
 * and the items inside them have a row; elsewhere that row would only repeat the count.
 */
export function keyNumbersOf(scenario: Scenario): KeyNumber[] {
  const means = new Map(scenario.metrics.map(([name, { mean }]) => [name, mean]));
  return scenario.metrics.flatMap(([name, estimate]): KeyNumber[] => {
    if (isDetail(name)) return [];
    const dot = name.lastIndexOf(".");
    const [block, statistic] = [name.slice(0, dot), name.slice(dot + 1)];
    const items = means.get(`${block}.items`);
    const isWhole = items === undefined || items === means.get(`${block}.count`);
    if (statistic === "items" && isWhole) return [];
    const isCounted = !isWhole && (statistic === "count" || statistic === "throughput");
    const words = metricWords(name) + (isCounted ? ", a batch or assembly as one" : "");
    return [[name, words, estimate]];
  });
}

const DAY_S = 86_400;

/** The unit of a run's rates: per hour up to a day, per day in a longer run (issue 593), and per
 * day from one observed day where the load comes and goes, whose average hour is no hour of it
 * (issue 1141; `rate_unit` of the findings). */
export function rateUnitOf(summary: Summary): RateUnit {
  const { length, warmup } = summary;
  if (!isNumber(length)) return "1/h";
  const observed = length - (isNumber(warmup) ? warmup : 0);
  const isByDay = length > DAY_S || (isNumber(summary.load_period) && observed >= DAY_S);
  return isByDay ? "1/d" : "1/h";
}

/** The scenarios in the summary's order, each with its metrics in the table's order. */
export function scenariosOf(summary: Summary): Scenario[] {
  const scenarios = summary.scenarios;
  if (!isRecord(scenarios)) return [];
  return Object.entries(scenarios).map(([id, scenario]) => ({
    id,
    metrics: isRecord(scenario) ? metricsOf(scenario.metrics) : [],
  }));
}

/** The size that picks each measure's one unit (issue 593; `_Units` of the findings), from its
 * averages in the options, and in the settings that a search tried for it. */
export function likesOf(summary: Summary): Map<string, number> {
  const { search, searches } = summary;
  const all = [search, ...(isRecord(searches) ? Object.values(searches) : [])].filter(isRecord);
  const tried = all.flatMap((each) => {
    const goals = [each.objective, ...(Array.isArray(each.objectives) ? each.objectives : [])];
    const names = goals.flatMap((goal) => (isRecord(goal) ? [goal.metric] : []));
    return (Array.isArray(each.candidates) ? each.candidates : []).flatMap((item) =>
      metricsOf(isRecord(item) ? item.metrics : {}).filter(([name]) => names.includes(name)),
    );
  });
  return likesAmong([...scenariosOf(summary).flatMap(({ metrics }) => metrics), ...tried]);
}

/** What has one unit: a wait's or a time in the system's average with its percentiles and longest,
 * by the average's name; any other measure alone. */
export function familyOf(metric: string): string {
  return metric.replace(/\.(wait|cycle_time|time)\.(p50|p90|p95|max)$/, ".$1.mean");
}

/** For each `familyOf`, a size in the largest unit that any of its averages reaches and in which
 * nothing of it reads below 0.01: beside a wait of 0.111 s, one of 1.26 h is 4,540 s. */
export function likesAmong(metrics: readonly [string, Estimate][]): Map<string, number> {
  const ends = new Map<string, [least: number, most: number]>();
  for (const [metric, { mean }] of metrics) {
    if (mean === null || mean === 0) continue;
    const [family, size] = [familyOf(metric), Math.abs(mean)];
    const [least, most] = ends.get(family) ?? [size, 0];
    ends.set(family, [Math.min(least, size), metric === family ? Math.max(most, size) : most]);
  }
  return new Map(
    [...ends].map(([family, [least, most]]) => [family, Math.min(most || least, 100 * least)]),
  );
}

/** How many repeat runs of each option had finished when the run was stopped, and how many each
 * was to have (issue 813); `null` for a run that was not stopped. */
export interface Partial {
  finished: [string, number][];
  planned: number;
}

export function partialOf(summary: Summary): Partial | null {
  const { partial, replications } = summary;
  if (!isRecord(partial) || !isRecord(partial.finished) || !isNumber(replications)) return null;
  return { finished: Object.entries(numbersOf(partial.finished)), planned: replications };
}

/** What Results and the report say first of a run that was stopped, or `null`. */
export function partialText(summary: Summary): string | null {
  const partial = partialOf(summary);
  if (partial === null) return null;
  const { finished, planned } = partial;
  const [only] = finished;
  const total = finished.reduce((sum, [, count]) => sum + count, 0);
  const counts =
    finished.length === 1 && only !== undefined
      ? `${counted(only[1])} of its ${counted(planned)} repeat runs`
      : `${counted(total)} of its ${counted(planned * finished.length)} repeat runs (${finished
          .map(([id, count]) => `${id}: ${counted(count)} of ${counted(planned)}`)
          .join(", ")})`;
  const missing = finished.some(([, count]) => count === 0)
    ? " An option with none finished is not shown."
    : "";
  return `This run was stopped before its end. These results are from ${counts}. Repeat runs that take less time to work out finish first, so the averages can lean towards them.${missing}`;
}

export interface Difference {
  scenario: string;
  against: string;
  metrics: { name: string; estimate: Estimate; separated: boolean }[];
}

/** The paired differences between scenarios (spec 1 "Differences"). */
export function differencesOf(summary: Summary): Difference[] {
  if (!Array.isArray(summary.differences)) return [];
  const found: Difference[] = [];
  for (const item of summary.differences) {
    if (!isRecord(item) || typeof item.scenario !== "string" || typeof item.against !== "string") {
      continue;
    }
    const metrics = isRecord(item.metrics) ? item.metrics : {};
    found.push({
      scenario: item.scenario,
      against: item.against,
      metrics: Object.entries(metrics).flatMap(([name, value]) => {
        const estimate = estimateOf(value);
        return estimate === null || !isRecord(value)
          ? []
          : [{ name, estimate, separated: value.separated === true }];
      }),
    });
  }
  return found;
}

export interface Trial {
  /** The order evaluated, from 0 (the starting values). */
  index: number;
  set: Record<string, number>;
  objective: Estimate | null;
  feasible: boolean;
  confirmed: boolean;
  best: boolean;
}

export interface Search {
  status: string;
  /** How the candidates were chosen: `exhaustive` or `optuna` (#85; "" from an older run). */
  method: string;
  /** How many distinct settings were run (#85), or `null` from an older run. */
  tried: number | null;
  metric: string;
  before: number | null;
  after: number | null;
  separated: boolean;
  /** What the selection may claim, `search.selection.statement` (spec 2 "Selection"), or `null`
   * from an older run. */
  selection: string | null;
  variables: string[];
  trials: Trial[];
  /** The unit of its rates. */
  rate: RateUnit;
  /** The size that picks the unit of its metric (`likesOf`). */
  like: number | undefined;
  /** A search with several objectives: its front (issue 350), or `null`. */
  front: TradeOff | null;
}

function numbersOf(value: unknown): Record<string, number> {
  if (!isRecord(value)) return {};
  return Object.fromEntries(
    Object.entries(value).filter((entry): entry is [string, number] => isNumber(entry[1])),
  );
}

export function sameSet(first: Record<string, number>, second: Record<string, number>): boolean {
  const keys = Object.keys(first);
  return (
    keys.length === Object.keys(second).length &&
    keys.every((key) => hasOwn(second, key) && own(second, key) === own(first, key))
  );
}

/** A search run's `search` object, with every trial in the order evaluated. */
export function searchOf(summary: Summary): Search | null {
  return searchFrom(summary.search, rateUnitOf(summary), likesOf(summary));
}

/** Each search of a run: the one search, or one per scenario (issue 254), named by the option as
 * it was written, which is where the search started. */
export function searchesOf(summary: Summary): { scenario: string | null; search: Search }[] {
  const one = searchOf(summary);
  if (one !== null) return [{ scenario: null, search: one }];
  const searches = summary.searches;
  if (!isRecord(searches)) return [];
  const [rate, likes] = [rateUnitOf(summary), likesOf(summary)];
  return Object.entries(searches).flatMap(([scenario, raw]) => {
    const search = searchFrom(raw, rate, likes);
    return search === null ? [] : [{ scenario: asWritten(scenario), search }];
  });
}

/** What "(best found)" after an option means in this run, with what was replaced (issue 824);
 * `null` where no search replaced any. */
export function replacedText(summary: Summary): string | null {
  const options = replacedIn(summary).map(
    ({ option, values }) => `${values.map(({ name }) => name).join(", ")} in ${option}`,
  );
  if (options.length === 0) return null;
  return `The search changed ${options.join("; ")}. An option marked "(best found)" shows the best setting found from it, not the option as it was written.`;
}

function searchFrom(
  search: unknown,
  rate: RateUnit,
  likes: ReadonlyMap<string, number>,
): Search | null {
  if (!isRecord(search) || !isRecord(search.objective)) return null;
  const metric = search.objective.metric;
  if (typeof metric !== "string") return null;
  const best = numbersOf(isRecord(search.best) ? search.best.set : undefined);
  const candidates = Array.isArray(search.candidates) ? search.candidates : [];
  const trials = candidates.flatMap((item, index): Trial[] => {
    if (!isRecord(item)) return [];
    const set = numbersOf(item.set);
    const metrics = isRecord(item.metrics) ? item.metrics : {};
    return [
      {
        index,
        set,
        objective: estimateOf(own(metrics, metric)),
        feasible: item.feasible === true,
        confirmed: item.confirmed === true,
        best: search.status === "feasible" && sameSet(set, best),
      },
    ];
  });
  const variables = [...new Set(trials.flatMap((trial) => Object.keys(trial.set)))];
  return {
    status: typeof search.status === "string" ? search.status : "",
    method: typeof search.method === "string" ? search.method : "",
    tried: numberOrNull(search.tried) ?? null,
    metric,
    before: numberOrNull(search.objective.before) ?? null,
    after: numberOrNull(search.objective.after) ?? null,
    separated: search.separated === true,
    selection:
      isRecord(search.selection) && typeof search.selection.statement === "string"
        ? search.selection.statement
        : null,
    variables,
    trials,
    rate,
    like: likes.get(familyOf(metric)),
    front: searchFrontOf(search, rate, likes),
  };
}

/**
 * A search's front (issue 350; spec 2 "Several objectives: a Pareto search"): its objectives
 * by metric, each point's confirmed means with their half-widths and its setting, from the
 * worst first objective to the best, with `front_basis` and `front_truncated`. `null` for a
 * search with one objective; a point missing a mean is left out.
 */
function searchFrontOf(
  search: Record<string, unknown>,
  rate: RateUnit,
  likes: ReadonlyMap<string, number>,
): TradeOff | null {
  if (!Array.isArray(search.objectives) || !Array.isArray(search.front)) return null;
  const objectives = search.objectives.flatMap((item): string[] =>
    isRecord(item) && typeof item.metric === "string" ? [item.metric] : [],
  );
  const units: (string | null)[] = objectives.map(() => null);
  const points = search.front.flatMap((point): FrontPoint[] => {
    if (!isRecord(point)) return [];
    const metrics = isRecord(point.metrics) ? point.metrics : {};
    const estimates = objectives.map((metric) => estimateOf(own(metrics, metric)));
    estimates.forEach((found, column) => {
      if (found !== null && units[column] === null) units[column] = found.unit;
    });
    const values = estimates.map((found) => found?.mean ?? null);
    if (values.some((value) => value === null)) return [];
    return [
      {
        values: values as number[],
        halfWidths: estimates.map((found) => found?.half_width ?? null),
        variables: Object.entries(numbersOf(point.set)),
        limits: null,
        proven: true,
      },
    ];
  });
  return {
    method: typeof search.method === "string" ? search.method : "",
    objectives,
    units,
    points,
    basis: typeof search.front_basis === "string" ? search.front_basis : null,
    truncated: search.front_truncated === true,
    rate,
    likes: objectives.map((metric) => likes.get(familyOf(metric))),
    stopped: 0,
  };
}

/** A limit of a plan; `dual` is the goal's change per unit more of its limit, `null` when the
 * solve gives none (an integer or nonlinear program; spec 2 "Duals"). */
export interface PlanLimit {
  name: string;
  tight: boolean;
  slack: number | null;
  dual: number | null;
  /** What the limit is worth and how far (issue 1157), where the run told it. */
  worth?: LimitWorth;
  /** By how much a limit that may be missed is, and what that adds to the goal (issue 1158). */
  missed?: { by: number; cost: number | null };
  /** `false` for a limit whose yes/no decision is the other way, so that it did not apply. */
  applies?: boolean;
}

/** Between which numbers of a limit its worth holds, `null` for no end; where more limits meet
 * than fix the plan, what one `more` and one `less` of it change the goal by, `null` where that
 * leaves no plan; and, only for a plan with whole numbers, the change that `oneMore` brings. */
export interface LimitWorth {
  from: number | null;
  to: number | null;
  sides: { more: number | null; less: number | null } | null;
  oneMore?: number | null;
}

function worthOf(limit: Record<string, unknown>): LimitWorth | null {
  const range = isRecord(limit.range) ? limit.range : null;
  const whole = "one_more" in limit;
  if (range === null && !whole) return null;
  return {
    from: numberOrNull(range?.from) ?? null,
    to: numberOrNull(range?.to) ?? null,
    sides:
      "more" in limit || "less" in limit
        ? { more: numberOrNull(limit.more) ?? null, less: numberOrNull(limit.less) ?? null }
        : null,
    ...(whole ? { oneMore: numberOrNull(limit.one_more) ?? null } : {}),
  };
}

export interface Solution {
  status: string;
  objective: number | null;
  variables: [string, number][];
  limits: PlanLimit[];
}

function limitsOf(constraints: unknown): PlanLimit[] {
  if (!isRecord(constraints)) return [];
  return Object.entries(constraints).flatMap(([name, value]) => {
    if (!isRecord(value)) return [];
    const worth = worthOf(value);
    const { missed, in_force: applies } = value;
    return [
      {
        name,
        tight: value.tight === true,
        slack: numberOrNull(value.slack) ?? null,
        dual: numberOrNull(value.dual) ?? null,
        ...(worth === null ? {} : { worth }),
        ...(isNumber(missed)
          ? { missed: { by: missed, cost: numberOrNull(value.cost) ?? null } }
          : {}),
        ...(typeof applies === "boolean" ? { applies } : {}),
      },
    ];
  });
}

/** An optimization run's solution (spec 2: `status`, `objective`, `variables`, `constraints`). */
export function solutionOf(summary: Summary): Solution {
  return {
    status: typeof summary.status === "string" ? summary.status : "",
    objective: numberOrNull(summary.objective) ?? null,
    variables: Object.entries(numbersOf(summary.variables)),
    limits: limitsOf(summary.constraints),
  };
}

/** One of a plan's scenarios: its own plan, or why it has none (issue 835). */
export interface PlanScenario {
  id: string;
  /** The parameters it sets. */
  set: [string, number][];
  solution: Solution;
  /** Why no solve of it ended with an answer; `null` where one did. */
  problem: string | null;
  reasons: NoPlan | null;
}

/** The plan of each scenario, in the model's order (spec 2 "Parameters and scenarios"). */
export function planScenariosOf({ scenario_plans: plans }: Summary): PlanScenario[] {
  if (!isRecord(plans)) return [];
  return Object.entries(plans).flatMap(([id, plan]) => {
    if (!isRecord(plan)) return [];
    const issue = isRecord(plan.issue) ? plan.issue.message : undefined;
    return [
      {
        id,
        set: Object.entries(numbersOf(plan.set)),
        solution: solutionOf(plan as Summary),
        problem: typeof issue === "string" ? issue : null,
        reasons: noPlanOf(plan as Summary),
      },
    ];
  });
}

/** A decision that is not the same in every plan: its value in each, `null` in one without it. */
export interface ChangedDecision {
  name: string;
  values: (number | null)[];
}

/** The decisions whose values differ among `plans` by more than a solver's noise and read
 * differently (issue 835), in the order of the first plan. */
export function changedDecisions(plans: readonly Solution[]): ChangedDecision[] {
  const held = plans.map(({ variables }) => new Map(variables));
  const noise = noiseAmong(plans.flatMap(({ variables }) => variables.map(([, value]) => value)));
  const names = new Set(plans.flatMap(({ variables }) => variables.map(([name]) => name)));
  return [...names].flatMap((name) => {
    const values = held.map((plan) => plan.get(name) ?? null);
    const known = values.filter((value) => value !== null);
    const isApart = Math.max(...known) - Math.min(...known) > noise;
    const read = new Set(known.map((value) => planNumber(value, noise)));
    return isApart && read.size > 1 ? [{ name, values }] : [];
  });
}

/** Why a run has no plan, as its engine found (issue 826; `ithax.engines.optimize.why`): what
 * rules each other out, the change that allows a plan, and the decisions that run away. */
export interface NoPlan {
  conflict: { name: string; part: string }[];
  /** Whether the bounds with a part in the conflict are among it. */
  hasBounds: boolean;
  changes: { name: string; from: number; to: number }[];
  /** Whether no smaller change allows a plan. */
  isLeast: boolean;
  away: { name: string; direction: "up" | "down" }[];
  /** The whole-number decisions whose own bounds hold no whole number. */
  hollow: string[];
}

const recordsOf = (value: unknown): Record<string, unknown>[] =>
  Array.isArray(value) ? value.filter(isRecord) : [];
const textsOf = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];

export function noPlanOf({ why }: Summary): NoPlan | null {
  if (!isRecord(why)) return null;
  const conflict = isRecord(why.conflict) ? why.conflict : {};
  return {
    conflict: [
      ...textsOf(conflict.constraints).map((name) => ({ name, part: "Limit" })),
      ...recordsOf(conflict.bounds).map(({ variable, bound }) => ({
        name: String(variable),
        part: bound === "upper" ? "Upper bound" : "Lower bound",
      })),
    ],
    hasBounds: Array.isArray(conflict.bounds),
    changes: recordsOf(why.changes).flatMap(({ constraint, from, to }) =>
      typeof from === "number" && typeof to === "number"
        ? [{ name: String(constraint), from, to }]
        : [],
    ),
    isLeast: why.smallest === true,
    away: recordsOf(why.runs_away).map(({ variable, direction }) => ({
      name: String(variable),
      direction: direction === "down" ? "down" : "up",
    })),
    hollow: textsOf(why.no_whole_number),
  };
}

/** The most of a value of an answer that a screen shows; the report has it whole. */
const MOST_ANSWER = 300;

/** What the engine of a model solved once gave (`answer` of `kindOf`): each key, and its value as
 * text of at most `most` letters, an object's keys sorted, so that equal answers read alike. The
 * routes of a routing model are told in words. */
export function answerOf(summary: Summary, most = MOST_ANSWER): [name: string, value: string][] {
  const cut = (text: string) => (text.length <= most ? text : `${text.slice(0, most)}…`);
  const plan = routePlanOf(summary);
  if (plan !== null) {
    return [
      ...planTotals(plan),
      ...routeLines(plan).map(([name, text]): [string, string] => [name, cut(text)]),
    ];
  }
  return answerKeys(summary).map((key) => {
    const value = summary[key];
    return [key.replaceAll("_", " "), cut(typeof value === "string" ? value : canonical(value))];
  });
}

/**
 * The sizes up to which a solution's decisions, duals and goal read as 0 (issue 693). The engine
 * took away what is noise beside the goal's own terms, so the goal is 0 only when it is, or when
 * every decision is noise (`goal_noise` of `ithax.model.zero`).
 */
export function noiseOf({ variables, limits }: Solution) {
  const decisions = noiseAmong(variables.map(([, value]) => value));
  const nothing = variables.every(([, value]) => Math.abs(value) <= decisions);
  return {
    decisions,
    duals: noiseAmong(limits.map(({ dual }) => dual)),
    goal: nothing ? NOISE.floor : 0,
  };
}

export interface FrontPoint {
  /** Each objective's value, in the order of `TradeOff.objectives`. */
  values: number[];
  /** Each value's half-width: a search's confirmed estimate; `null` for a plan's value. */
  halfWidths: (number | null)[];
  variables: [string, number][];
  /** A plan's limits; `null` where the run did not keep them (issue 1026), and for a search. */
  limits: PlanLimit[] | null;
  /** Whether the solve that gave a plan proved it; one stopped at a limit is kept (issue 814). */
  proven: boolean;
}

export interface TradeOff {
  method: string;
  /** `objective` first, then the goals' ids (spec 2 "Several objectives"; issue 349); a
   * search's objectives by metric (issue 350). */
  objectives: string[];
  /** Each objective's unit, a search's from its estimates; `null` for a plan's goal. */
  units: (string | null)[];
  points: FrontPoint[];
  /** A search's `front_basis`: how the front was decided, from estimates; `null` for a plan. */
  basis: string | null;
  /** Whether a search left out candidates of its front from confirmation. */
  truncated: boolean;
  /** The unit of its rates. */
  rate: RateUnit;
  /** The size that picks the unit of each of a search's objectives (`likesOf`); empty for a
   * plan. */
  likes: (number | undefined)[];
  /** How many of a plan's solves reached a limit before they found any plan (issue 814). */
  stopped: number;
}

/**
 * An optimization's trade-off front (issue 351), or `null` without one. A point with a value
 * that is not a number is left out.
 */
export function tradeOffOf(summary: Summary): TradeOff | null {
  const raw = summary.trade_off;
  if (!isRecord(raw) || !Array.isArray(raw.objectives) || !Array.isArray(raw.front)) return null;
  const objectives = raw.objectives.filter((item): item is string => typeof item === "string");
  const points = raw.front.flatMap((point, index): FrontPoint[] => {
    if (!isRecord(point)) return [];
    const values = objectives.map((name) => numberOrNull(point[name]) ?? null);
    if (values.some((value) => value === null)) return [];
    return [
      {
        values: values as number[],
        halfWidths: values.map(() => null),
        variables: Object.entries(numbersOf(point.variables)),
        limits: Array.isArray(raw.constraints) ? limitsOf(raw.constraints[index]) : null,
        proven: provenAt(raw.proven, index),
      },
    ];
  });
  return {
    method: typeof raw.method === "string" ? raw.method : "",
    objectives,
    units: objectives.map(() => null),
    points,
    basis: null,
    truncated: false,
    rate: rateUnitOf(summary),
    likes: [],
    stopped: numberOrNull(raw.stopped) ?? 0,
  };
}

/** Whether a front's plan is proven; a run from before issue 814 kept no other plan. */
function provenAt(proven: unknown, index: number): boolean {
  return !Array.isArray(proven) || proven[index] !== false;
}

/**
 * The footer of spec 3 "Screens" 6, one item per entry: model name, run id, fidelity
 * label, replications and confidence, engine name and version, and the sentence.
 */
export function footerOf(summary: Summary, run: Run): string[] {
  const model = typeof summary.model === "string" ? summary.model : "not recorded";
  const fidelity =
    typeof summary.fidelity_label === "string" ? summary.fidelity_label : "not recorded";
  const replications = summary.replications;
  const confidence = summary.confidence;
  const partial = partialOf(summary);
  const ran = partial?.finished.map(([, count]) => count) ?? [];
  const [fewest, most] = [Math.min(...ran), Math.max(...ran)];
  const some = fewest === most ? counted(most) : `${counted(fewest)} to ${counted(most)}`;
  const replicated =
    isNumber(replications) && isNumber(confidence)
      ? `Replications: ${ran.length > 0 ? `${some} of ` : ""}${counted(replications)} · Confidence: ${confidenceText(confidence)}`
      : "Replications and confidence: not replicated";
  const engine =
    run.engine === null
      ? "not recorded"
      : run.engine.version === null
        ? run.engine.name
        : `${run.engine.name} ${run.engine.version}`;
  return [
    `Model: ${model}`,
    `Run: ${run.run_id}`,
    `Fidelity: ${fidelity}`,
    replicated,
    `Engine: ${engine}`,
    isSimulation(summary) ? NO_WARRANTY : PLAN_NO_WARRANTY,
  ];
}

/**
 * The setting a scenario's search found best, from `searches.<scenario>.best.set`, or
 * `null` when that scenario has no feasible search (issue 420).
 */
export function bestSettingOf(summary: Summary, scenario: string): Record<string, number> | null {
  const searches = summary.searches;
  const search = isRecord(searches) ? own(searches, scenario) : undefined;
  if (!isRecord(search) || search.status !== "feasible" || !isRecord(search.best)) return null;
  return numbersOf(search.best.set);
}

/** A value as canonical JSON: an object's keys sorted, so equal values give equal text. */
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (isRecord(value)) {
    const keys = Object.keys(value).sort();
    return `{${keys.map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value) ?? "null";
}

/**
 * Whether two scenarios ran the same model: each one's complete `set` in `summary.json`,
 * its search's best and every parameter the scenario sets besides (review of pull request
 * 471: two demand scenarios can pick the same tills and still differ in their arrival rate).
 * `false` when either has no `set`.
 */
export function sameScenarioSet(summary: Summary, first: string, second: string): boolean {
  const scenarios = summary.scenarios;
  if (!isRecord(scenarios)) return false;
  const one = own(scenarios, first);
  const two = own(scenarios, second);
  if (!isRecord(one) || !isRecord(two) || !isRecord(one.set) || !isRecord(two.set)) return false;
  return canonical(one.set) === canonical(two.set);
}
