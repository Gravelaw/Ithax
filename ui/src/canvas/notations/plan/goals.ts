/**
 * The goals weighed against the first (spec 1 `trade_off`; issue 1160): a run then gives the
 * plans between them. Every change is one batch of edits on `/trade_off`, built from the model.
 */
import type { Edit, Model } from "../../../api/types";
import { nextName } from "../../../experiment/experiment";
import { readNumber } from "../../model";
import { own } from "../../own";
import { sameValue } from "../../review";

const LIST = "/trade_off/objectives";

/** The ways to find the plans between the goals, each with the words the choice has. */
export const METHODS: readonly [string, string][] = [
  ["epsilon_constraint", "Hold the other goals to steps"],
  ["weighted_sum", "Weigh the goals in steps"],
];

/** How many steps along each goal the format takes where the model names none. */
export const STEPS = 5;

export interface OtherGoal {
  index: number;
  id: string;
  holder: unknown;
}

export function otherGoals(model: Model): OtherGoal[] {
  const list = own(own(model, "trade_off"), "objectives");
  return (Array.isArray(list) ? list : []).flatMap((holder: unknown, index) => {
    const id = own(holder, "id");
    return typeof id === "string" ? [{ index, id, holder }] : [];
  });
}

/** The goal of a row: the one at its place while it has the name there; else the only one of that
 * name, wherever it is now. */
export function goalAt(
  model: Model,
  { id, index }: Pick<OtherGoal, "id" | "index">,
): OtherGoal | undefined {
  const found = otherGoals(model).filter((goal) => goal.id === id);
  return found.find((goal) => goal.index === index) ?? (found.length === 1 ? found[0] : undefined);
}

/** Where a goal of the list stands in the file. */
export function goalPath({ index }: Pick<OtherGoal, "index">): string {
  return `${LIST}/${index}`;
}

/** Adds a goal, which the model's own goal is then weighed against; the first says how. */
export function addGoal(model: Model): Edit[] {
  const taken = ["objective", "variables", ...otherGoals(model).map(({ id }) => id)];
  const value = { id: nextName(taken, "goal"), sense: "minimize", linear: {} };
  if (Array.isArray(own(own(model, "trade_off"), "objectives")))
    return [{ edit: "set_path", path: `${LIST}/-`, value }];
  const method = METHODS[0]?.[0];
  const points = STEPS;
  return [{ edit: "set_path", path: "/trade_off", value: { method, objectives: [value], points } }];
}

/** Takes a goal out, and with the last one the whole trade-off. */
export function removeGoal(model: Model, row: Pick<OtherGoal, "id" | "index">): Edit[] | null {
  const found = goalAt(model, row);
  if (found === undefined) return null;
  const list = own(own(model, "trade_off"), "objectives");
  const last = Array.isArray(list) && list.length === 1;
  return [{ edit: "remove_path", path: last ? "/trade_off" : goalPath(found) }];
}

export function renameGoal(
  model: Model,
  row: Pick<OtherGoal, "id" | "index">,
  name: string,
): Edit[] | null {
  const found = goalAt(model, row);
  if (found === undefined || name === row.id) return null;
  return [{ edit: "set_path", path: `${goalPath(found)}/id`, value: name }];
}

/** How many steps along each goal; emptied, as many as the format takes. */
export function stepEdits(model: Model, typed: string): Edit[] | null {
  const path = "/trade_off/points";
  const now = own(own(model, "trade_off"), "points");
  if (typed.trim() === "") return now === undefined ? null : [{ edit: "remove_path", path }];
  const value = readNumber(typed);
  return sameValue(now, value) ? null : [{ edit: "set_path", path, value }];
}
