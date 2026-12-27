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
  shown,
  splitQuantity,
  TIME_UNITS,
  typedQuantity,
} from "../canvas/model";
import { hasOwn } from "../canvas/own";
import { inUnit } from "../results/display";
import {
  appendPlan,
  experimentIn,
  idsOf,
  type ModelPlan,
  nextName,
  scenariosOf,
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

export interface SearchDraft {
  /** An objective the model has, or `null` for a new one, `goal`. */
  objective: string | null;
  goal: Goal;
  /** By the parameter's name. */
  ranges: ReadonlyMap<string, Range>;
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
  const measure = metric.slice(metric.indexOf(".") + 1);
  if (measure.endsWith(".within_target")) return null;
  if (/^(wait|cycle_time)\./.test(measure)) return TIME_UNITS;
  return /^(throughput|orders|discarded|reneged)$/.test(measure) ? RATE_UNITS : null;
}

export function newSearch(model: Model): SearchDraft {
  const ranges = new Map<string, Range>();
  for (const [name, { min, max }] of parameters(model)) {
    ranges.set(name, {
      ticked: min !== undefined && max !== undefined,
      min: shown(min),
      max: shown(max),
    });
  }
  return {
    objective: idsOf(model, "objectives")[0] ?? null,
    goal: { metric: "", sense: "" },
    ranges,
    limit: { metric: "", op: "<=", value: "", unit: "" },
  };
}

function tickedOf({ ranges }: SearchDraft): [string, Range][] {
  return [...ranges].filter(([, { ticked }]) => ticked);
}

/** A parameter's bound as the model file holds it: a time takes the unit of its value. */
function bound(model: Model, name: string, text: string): unknown {
  const parameter = parameterOf(model, name);
  if (parameter?.type !== "quantity") return typedValue("number", text);
  const unit = splitQuantity(parameter.value, UNITS)?.unit ?? offeredTimeUnit(model);
  return typedQuantity(text, unit, unit.startsWith("1/") ? RATE_UNITS : TIME_UNITS);
}

/** A number, a time in seconds or a rate per second, or `null` for what cannot be read. */
function sizeOf(value: unknown): number | null {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  const split = splitQuantity(value, UNITS);
  if (split === null) return null;
  const read = typedValue("number", split.number);
  const each = inUnit(1, split.unit);
  if (typeof read !== "number" || each === null) return null;
  return read / each;
}

export function goalMissing({ metric, sense }: Goal): Missing | null {
  if (metric === "") return { at: "metric", text: "Choose what should be best." };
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
  const sizes: number[] = [];
  for (const end of ["min", "max"] as const) {
    const at = `${end}:${name}`;
    const words = `the ${end === "min" ? "Min" : "Max"} of ${name}`;
    if (range[end].trim() === "") return { at, text: `Give ${words}.` };
    const size = sizeOf(bound(model, name, range[end]));
    if (size === null || (parameter?.type === "integer" && !Number.isInteger(size))) {
      const kind = parameter?.type === "integer" ? "a whole number" : "a number";
      return { at, text: `“${range[end].trim()}” cannot be ${words}: give ${kind}.` };
    }
    sizes.push(size);
  }
  const [min = 0, max = 0] = sizes;
  if (min >= max) return { at: `max:${name}`, text: `The Max of ${name} must be above its Min.` };
  for (const [words, value] of valuesOf(model, name)) {
    const size = sizeOf(value);
    // 3 min and 180 s are one time, whatever the last binary digit of each says.
    const near = 1e-9 * Math.abs(size ?? 0);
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
export function searchMissing(model: Model, draft: SearchDraft): Missing | null {
  const goal = draft.objective === null ? goalMissing(draft.goal) : null;
  if (goal !== null) return goal;
  const ticked = tickedOf(draft);
  if (ticked.length === 0) return { at: "ranges", text: "Tick what may change." };
  for (const [name, range] of ticked) {
    const missing = rangeMissing(model, name, range);
    if (missing !== null) return missing;
  }
  if (draft.limit.metric === "") return null;
  if (draft.limit.value.trim() === "") return { at: "value", text: "Give the limit a value." };
  return sizeOf(limitValue(draft.limit)) === null
    ? { at: "value", text: `“${draft.limit.value.trim()}” cannot be the limit: give a number.` }
    : null;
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
    const objective = draft.objective ?? nextName(idsOf(model, "objectives"), "objective");
    if (draft.objective === null) add(addGoalPlan(draft.goal));
    const { metric, op } = draft.limit;
    if (metric !== "") {
      const id = nextName(idsOf(model, "constraints"), "constraint");
      add(appendPlan("constraints", { id, metric, op, value: limitValue(draft.limit) }));
    }
    const ticked = tickedOf(draft);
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

/** The scenarios of `experiment` that set a parameter the search changes, and those names. */
export function searchedInScenarios(
  experiment: Experiment,
  draft: SearchDraft,
): { scenarios: string[]; names: string[] } {
  const ticked = tickedOf(draft).map(([name]) => name);
  const found = scenariosOf(experiment).filter(({ set }) =>
    ticked.some((name) => hasOwn(set, name)),
  );
  return {
    scenarios: found.map(({ id }) => id),
    names: ticked.filter((name) => found.some(({ set }) => hasOwn(set, name))),
  };
}
