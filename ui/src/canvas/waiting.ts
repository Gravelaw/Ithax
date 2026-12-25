/**
 * Fields whose change waits its turn (issue 795; `docs/decisions/2026-12-25-a-typed-value-waits.md`).
 *
 * A field of a plan's Table view or of the Parameters panel that is left while a write
 * awaits its answer gives the session a `Commit`. The session sends it after that write,
 * built from the model as it then is. Between the two, a write may rename or remove the row
 * the field stands in, so a commit names its row by its place and follows it through each
 * write the canvas makes. One that cannot be sent is told with its field and its value.
 */
import { useState } from "react";
import type { ApiResult } from "../api/client";
import type { Edit, Model } from "../api/types";
import { editsWrite } from "./plans";
import type { Plan } from "./session";

export interface Commit {
  /** The field in the interface's words, and what was typed, for the notice. */
  field: string;
  typed: string;
  /** Built when its turn comes, from the model as it is then. */
  plan: Plan;
  /** The same change after a write made `after` of `before`; `null` when its row has gone. */
  follow(before: Model, after: Model): Commit | null;
}

/** A value that was not saved, and what the notice says of it. */
export interface Unsaved {
  field: string;
  text: string;
}

export const OUTSIDE_WHY = "Another client changed the model. Make the change again.";
export const GONE_WHY = "It was removed.";
export const UNREAD_WHY = "The service's answer could not be read. Make the change again.";

export function unsaved(field: string, typed: string, why: string): Unsaved {
  const value = typed.trim() === "" ? "emptied" : `"${typed.trim()}"`;
  return { field, text: `Not saved: ${field}, ${value}. ${why}` };
}

/** Why the service refused a write, in its own words. */
export function refusedWhy(result: ApiResult<unknown>): string {
  if (result.kind !== "refused") return "The service did not answer.";
  return result.issues[0]?.message ?? result.error.message;
}

function idOf(item: unknown): unknown {
  return typeof item === "object" && item !== null ? (item as { id?: unknown }).id : undefined;
}

/**
 * For each entry of `before`, its place in `after`, or -1 when it has gone. An entry is known
 * by its id; in a list as long as before, one whose id is new is the one at its place, renamed.
 */
export function followRows(before: readonly unknown[], after: readonly unknown[]): number[] {
  const places = before.map((item, at) =>
    at < after.length && idOf(item) === idOf(after[at]) ? at : -1,
  );
  const taken = new Set(places.filter((at) => at >= 0));
  const free = new Map<unknown, number[]>();
  after.forEach((item, at) => {
    if (!taken.has(at)) free.set(idOf(item), [...(free.get(idOf(item)) ?? []), at]);
  });
  const settle = (from: number, to: number | undefined) => {
    if (to === undefined || taken.has(to)) return;
    places[from] = to;
    taken.add(to);
  };
  before.forEach((item, at) => {
    if (places[at] === -1) settle(at, free.get(idOf(item))?.shift());
  });
  if (before.length === after.length) {
    before.forEach((_, at) => {
      if (places[at] === -1) settle(at, at);
    });
  }
  return places;
}

function listOf(value: unknown): readonly unknown[] {
  return Array.isArray(value) ? value : [];
}

/** A key for each entry of a model's list that stays the entry's own when it is renamed, or
 * when another is removed, so that its fields keep the focus and what is typed in them. */
export function useRowKeys(value: unknown): string[] {
  const [held, setHeld] = useState(() => {
    const keys = listOf(value).map((_, at) => `row-${at}`);
    return { value, keys, next: keys.length };
  });
  // A list that cannot be read is read as a new empty one each time.
  const empty = listOf(value).length === 0 && held.keys.length === 0;
  if (held.value === value || empty) return held.keys;
  let next = held.next;
  const keys: string[] = [];
  followRows(listOf(held.value), listOf(value)).forEach((to, from) => {
    if (to >= 0) keys[to] = held.keys[from] ?? "";
  });
  const all = Array.from(listOf(value), (_, at) => keys[at] ?? `row-${next++}`);
  setHeld({ value, keys: all, next });
  return all;
}

/** The rows of a plan a field stands in: a decision, a limit, or both for a coefficient. */
export interface PlanRows {
  variables?: number;
  constraints?: number;
}

function followed(rows: PlanRows, before: Model, after: Model): PlanRows | null {
  const next: PlanRows = {};
  for (const key of ["variables", "constraints"] as const) {
    const row = rows[key];
    if (row === undefined) continue;
    const to = followRows(listOf(before[key]), listOf(after[key]))[row] ?? -1;
    if (to < 0) return null;
    next[key] = to;
  }
  return next;
}

/** One field's change to a plan: `change` is given the field's rows as they are at its turn. */
export function planCommit(
  field: string,
  typed: string,
  label: string,
  rows: PlanRows,
  change: (model: Model, rows: PlanRows) => Edit[] | null,
): Commit {
  return {
    field,
    typed,
    plan: editsWrite(label, (model) => change(model, rows)),
    follow: (before, after) => {
      const next = followed(rows, before, after);
      return next === null ? null : planCommit(field, typed, label, next, change);
    },
  };
}
