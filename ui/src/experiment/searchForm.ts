/**
 * What the forms of the Experiment screen that set up a goal and a search hold while they are
 * filled in, what is still missing, and the one batch that saves them (spec 3 "Words, starting
 * state and layout", A form saves only when it is complete; issue 597).
 */
import type { Edit, Experiment, Model } from "../api/types";
import {
  experiments,
  offeredTimeUnit,
  parameterOf,
  parameters,
  RATE_UNITS,
  scenariosOf,
  shown,
  splitQuantity,
  TIME_UNITS,
  typedQuantity,
} from "../canvas/model";
import { hasOwn } from "../canvas/own";
import { inUnit, metricWords } from "../results/display";
import {
  appendPlan,
  experimentIn,
  idsOf,
  type ModelPlan,
  nextName,
  searchPlan,
  typedValue,
} from "./experiment";

/** A metric, and which way is better; `""` until it is chosen. */
export interface Goal {
  metric: string;
  sense: string;
}

/** The lowest and the highest value the search tries, as typed. */
export interface Range {
  ticked: boolean;
  min: string;
  max: string;
}

/** What the user has changed in the form; the rest is the model's, which another client may
 * change while the form is open. */
export interface SearchDraft {
  /** The objective chosen, of those the model has. */
  objective?: string;
  /** A new objective, where the model has none. */
  goal: Goal;
  /** By the parameter's name. */
  ranges: ReadonlyMap<string, Partial<Range>>;
  /** A limit is optional: no metric, no limit. */
  limit: { metric: string; op: string; value: string; unit: string };
}

/** What is missing: the part of the form it is about, and the sentence that says so. */
export interface Missing {
  at: string;
  text: string;
}

const UNITS: readonly string[] = [...TIME_UNITS, ...RATE_UNITS];

/** The units a metric's limit is given in, or `null` for a plain number (spec 1 "Metric names"). */
export function limitUnits(metric: string): readonly string[] | null {
  if (metric.endsWith(".within_target")) return null;
  // After the block's id, an item type's measure has the type's name too (issue 1164).
  if (/\.(wait|cycle_time|time)\.(mean|p\d+|max)$/.test(metric)) return TIME_UNITS;
  return /\.(throughput|rate|orders|discarded|reneged|interrupted)$/.test(metric)
    ? RATE_UNITS
    : null;
}

export const NEW_SEARCH: SearchDraft = {
  goal: { metric: "", sense: "" },
  ranges: new Map(),
  limit: { metric: "", op: "<=", value: "", unit: "" },
};

/** The objective the search takes, or `null` where the form makes one: the model has none, or
 * had none when the user began to say what should be best. */
export function objectiveOf(model: Model, { objective, goal }: SearchDraft): string | null {
  const [first] = idsOf(model, "objectives");
  const begun = goal.metric !== "" || goal.sense !== "";
  return first === undefined || begun ? null : (objective ?? first);
}

/** Every parameter of the model, with what was typed for it or else its own Min and Max; one
 * that has both comes ticked. One that was ticked and has gone stays until it is unticked. */
export function rangesOf(model: Model, { ranges }: SearchDraft): [string, Range][] {
  const held = parameters(model);
  const gone = [...ranges].filter(
    ([name, { ticked }]) => ticked && parameterOf(model, name) === undefined,
  );
  const now: [string, Range][] = held.map(([name, { min, max }]) => [
    name,
    {
      ticked: min !== undefined && max !== undefined,
      min: shown(min),
      max: shown(max),
      ...ranges.get(name),
    },
  ]);
  return [
    ...now,
    ...gone.map(([name, range]): [string, Range] => [
      name,
      { ticked: true, min: "", max: "", ...range },
    ]),
  ];
}

function tickedOf(model: Model, draft: SearchDraft): [string, Range][] {
  return rangesOf(model, draft).filter(([, { ticked }]) => ticked);
}

/** The units a parameter's values are in, that of its own value first in `unit`; `null` for a
 * plain number. */
function unitsOf(model: Model, name: string): { unit: string; units: readonly string[] } | null {
  const parameter = parameterOf(model, name);
  if (parameter?.type !== "quantity") return null;
  const unit = splitQuantity(parameter.value, UNITS)?.unit ?? offeredTimeUnit(model);
  return { unit, units: unit.startsWith("1/") ? RATE_UNITS : TIME_UNITS };
}

/** A parameter's bound as the model file holds it: a time takes the unit of its value. */
function bound(model: Model, name: string, text: string): unknown {
  const of = unitsOf(model, name);
  return of === null ? typedValue("number", text) : typedQuantity(text, of.unit, of.units);
}

/** A plain number where `units` is `null`, else a time in seconds or a rate per second in one of
 * them; `null` for what cannot be read, or is of another kind. */
function sizeOf(value: unknown, units: readonly string[] | null): number | null {
  if (units === null) return typeof value === "number" && Number.isFinite(value) ? value : null;
  const split = splitQuantity(value, units);
  if (split === null) return null;
  const read = typedValue("number", split.number);
  const each = inUnit(1, split.unit);
  if (typeof read !== "number" || each === null) return null;
  const size = read / each;
  return Number.isFinite(size) ? size : null;
}

function kindOf(units: readonly string[] | null): string {
  if (units === null) return "a plain number";
  return units === TIME_UNITS ? "a time, such as 5 min" : "a rate, such as 30 per hour";
}

const noResult = (metric: string) =>
  `The model no longer has the result ${metricWords(metric)}: choose another.`;

/** What a goal still needs; `metrics` are the names of those the model has. */
export function goalMissing({ metric, sense }: Goal, metrics: readonly string[]): Missing | null {
  if (metric === "") return { at: "metric", text: "Choose what should be best." };
  if (!metrics.includes(metric)) return { at: "metric", text: noResult(metric) };
  return sense === ""
    ? { at: "sense", text: "Choose whether to make it smaller or larger." }
    : null;
}

/** The values the model has for a parameter: its own, and each scenario's, with its words. */
function valuesOf(model: Model, name: string): [string, unknown][] {
  const values: [string, unknown][] = [[`${name} is`, parameterOf(model, name)?.value]];
  for (const experiment of experiments(model)) {
    for (const { id, set } of scenariosOf(experiment)) {
      if (hasOwn(set, name)) values.push([`Scenario ${id} sets ${name} to`, set[name]]);
    }
  }
  return values;
}

function rangeMissing(model: Model, name: string, range: Range): Missing | null {
  const parameter = parameterOf(model, name);
  if (parameter === undefined) {
    return { at: `min:${name}`, text: `The model no longer has the parameter ${name}: untick it.` };
  }
  const whole = parameter.type === "integer";
  const of = unitsOf(model, name);
  const units = of?.units ?? null;
  const sizes: number[] = [];
  for (const end of ["min", "max"] as const) {
    const at = `${end}:${name}`;
    const words = `the ${end === "min" ? "Min" : "Max"} of ${name}`;
    if (range[end].trim() === "") return { at, text: `Give ${words}.` };
    const size = sizeOf(bound(model, name, range[end]), units);
    if (size === null || (whole && !Number.isInteger(size))) {
      const kind = whole ? "a whole number" : kindOf(units);
      return { at, text: `“${range[end].trim()}” cannot be ${words}: give ${kind}.` };
    }
    sizes.push(size);
  }
  const [min = 0, max = 0] = sizes;
  if (min >= max) return { at: `max:${name}`, text: `The Max of ${name} must be above its Min.` };
  for (const [words, value] of valuesOf(model, name)) {
    const size = sizeOf(value, units);
    // 3 min and 180 s are one time, whatever the last binary digit of each says.
    const near = units === null ? 0 : 1e-9 * Math.abs(size ?? 0);
    if (size !== null && (size < min - near || size > max + near)) {
      const at = `${size < min ? "min" : "max"}:${name}`;
      return { at, text: `${words} ${shown(value)}: choose a Min and a Max around it.` };
    }
  }
  return null;
}

/** A limit's value as the model file holds it. */
function limitValue({ metric, value, unit }: SearchDraft["limit"]): unknown {
  const units = limitUnits(metric);
  return units === null ? typedValue("number", value) : typedQuantity(value, unit, units);
}

/** The first thing the form still needs, from its top; `null` when it can be saved. */
export function searchMissing(
  model: Model,
  draft: SearchDraft,
  metrics: readonly string[],
): Missing | null {
  const objective = objectiveOf(model, draft);
  const goal = objective === null ? goalMissing(draft.goal, metrics) : null;
  if (goal !== null) return goal;
  if (objective !== null && !idsOf(model, "objectives").includes(objective)) {
    const text = `The model no longer has the objective ${objective}: choose another.`;
    return { at: "objective", text };
  }
  const ticked = tickedOf(model, draft);
  if (ticked.length === 0) return { at: "ranges", text: "Tick what may change." };
  for (const [name, range] of ticked) {
    const missing = rangeMissing(model, name, range);
    if (missing !== null) return missing;
  }
  if (draft.limit.metric === "") return null;
  if (!metrics.includes(draft.limit.metric)) {
    return { at: "limit-metric", text: noResult(draft.limit.metric) };
  }
  if (draft.limit.value.trim() === "") return { at: "value", text: "Give the limit a value." };
  const units = limitUnits(draft.limit.metric);
  if (sizeOf(limitValue(draft.limit), units) !== null) return null;
  const typed = draft.limit.value.trim();
  return { at: "value", text: `“${typed}” cannot be the limit: give ${kindOf(units)}.` };
}

export function addGoalPlan(goal: Goal): ModelPlan {
  return (model) =>
    appendPlan("objectives", {
      id: nextName(idsOf(model, "objectives"), "objective"),
      ...goal,
    })(model);
}

/** The whole form as one batch: the goal and the limit where new, the ranges, the search. */
export function addSearchPlan(experimentId: string, draft: SearchDraft): ModelPlan {
  return (model) => {
    if (experimentIn(model, experimentId) === undefined) return null;
    const edits: Edit[] = [];
    const add = (plan: ModelPlan) => edits.push(...(plan(model) ?? []));
    const held = objectiveOf(model, draft);
    const objective = held ?? nextName(idsOf(model, "objectives"), "objective");
    if (held === null) add(addGoalPlan(draft.goal));
    const { metric, op } = draft.limit;
    if (metric !== "") {
      const id = nextName(idsOf(model, "constraints"), "constraint");
      add(appendPlan("constraints", { id, metric, op, value: limitValue(draft.limit) }));
    }
    const ticked = tickedOf(model, draft);
    for (const [name, { min, max }] of ticked) {
      const ends = { min: bound(model, name, min), max: bound(model, name, max) };
      const saved = parameterOf(model, name);
      if (saved?.min === ends.min && saved?.max === ends.max) continue;
      edits.push({ edit: "set_parameter", id: name, ...ends });
    }
    add(searchPlan(experimentId, [], { objective, variables: ticked.map(([name]) => name) }));
    return edits;
  };
}

/** The parameters that the ticked ranges of a draft let a search change. */
export const tickedNames = (model: Model, draft: SearchDraft): string[] =>
  tickedOf(model, draft).map(([name]) => name);

/** The scenarios of `experiment` that set a parameter of `ticked`, which a search changes, and
 * those names. */
export function searchedInScenarios(
  experiment: Experiment,
  ticked: readonly string[],
): { scenarios: string[]; names: string[] } {
  const found = scenariosOf(experiment).filter(({ set }) =>
    ticked.some((name) => hasOwn(set, name)),
  );
  return {
    scenarios: found.map(({ id }) => id),
    names: ticked.filter((name) => found.some(({ set }) => hasOwn(set, name))),
  };
}
