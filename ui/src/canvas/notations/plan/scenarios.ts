/**
 * A plan's scenarios (spec 1 `scenarios`, format 0.23; issue 835): each is the plan with some of
 * its parameters at another value, and a run solves them all. Every change is one batch of
 * `set_path` and `remove_path` edits on `/scenarios`, built from the model shown.
 */

import type { Edit, Model } from "../../../api/types";
import { nextName } from "../../../experiment/experiment";
import { parameterNames, pointer, readNumber } from "../../model";
import { hasOwn, own } from "../../own";
import { sameValue } from "../../review";

export interface PlanScenario {
  index: number;
  id: string;
  set: Readonly<Record<string, unknown>>;
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

/** The scenarios that have a name, each with its place in the list. */
export function planScenarios(model: Model): PlanScenario[] {
  const list = Array.isArray(model.scenarios) ? model.scenarios : [];
  return list.flatMap((item: unknown, index) => {
    const id = own(item, "id");
    return typeof id === "string" ? [{ index, id, set: record(own(item, "set")) }] : [];
  });
}

/** The parameters that the table of scenarios shows: all, then any other name that one sets. */
export function scenarioParameters(model: Model): string[] {
  const set = planScenarios(model).flatMap((scenario) => Object.keys(scenario.set));
  return [...new Set([...parameterNames(model), ...set])];
}

/** The one scenario called `id`; `undefined` when none is, or two are. */
export function scenarioCalled(model: Model, id: string): PlanScenario | undefined {
  const found = planScenarios(model).filter((scenario) => scenario.id === id);
  return found.length === 1 ? found[0] : undefined;
}

export function addScenario(model: Model): Edit[] {
  const taken = planScenarios(model).map(({ id }) => id);
  const value = { id: nextName(taken, "scenario"), set: {} };
  return Array.isArray(model.scenarios)
    ? [{ edit: "set_path", path: "/scenarios/-", value }]
    : [{ edit: "set_path", path: "/scenarios", value: [value] }];
}

export function removeScenario(model: Model, id: string): Edit[] | null {
  const found = scenarioCalled(model, id);
  return found === undefined ? null : [{ edit: "remove_path", path: `/scenarios/${found.index}` }];
}

export function renameScenario(model: Model, id: string, name: string): Edit[] | null {
  const found = scenarioCalled(model, id);
  if (found === undefined || name === id) return null;
  return [{ edit: "set_path", path: `/scenarios/${found.index}/id`, value: name }];
}

/** Gives the parameter `name` a value in a scenario; emptied, it is as written there. */
export function scenarioValue(
  model: Model,
  id: string,
  name: string,
  typed: string,
): Edit[] | null {
  const found = scenarioCalled(model, id);
  if (found === undefined) return null;
  const path = pointer(["scenarios", found.index, "set", name]);
  if (typed.trim() === "") {
    return hasOwn(found.set, name) ? [{ edit: "remove_path", path }] : null;
  }
  const value = readNumber(typed);
  return sameValue(own(found.set, name), value) ? null : [{ edit: "set_path", path, value }];
}
