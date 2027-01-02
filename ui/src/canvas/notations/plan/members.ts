/**
 * Whether a name is a member of a plan's set, apart from `data.ts`: the words of the issues ask,
 * on every screen, and the Table view's edits are to load with the Canvas alone (issue 267).
 */
import type { Model } from "../../../api/types";
import { own } from "../../own";

export function isPlain(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The set whose members the set or alias `id` has. */
export function holderOf(model: Model, id: string): string {
  const alias = own(own(model.sets, id), "alias");
  return typeof alias === "string" ? alias : id;
}

const MEMBERS = new WeakMap<readonly unknown[], ReadonlySet<unknown>>();

/** Whether `name` is a member of the set or alias `id`. A list is read once, as a table may lack
 * thousands of numbers and each is asked about. */
export function isMember(model: Model, id: string, name: string): boolean {
  const list = own(model.sets, holderOf(model, id));
  if (!Array.isArray(list)) return false;
  const known = MEMBERS.get(list) ?? new Set<unknown>(list);
  MEMBERS.set(list, known);
  return known.has(name);
}
