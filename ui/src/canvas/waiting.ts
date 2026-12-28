/**
 * Fields whose change waits its turn (issue 795; `docs/decisions/2026-12-25-a-typed-value-waits.md`).
 *
 * A text box of a model that is left while a write awaits its answer gives the session a
 * `Commit`. The session sends it after that write,
 * built from the model as it then is. Between the two, a write may rename or remove the row
 * the field stands in, so a commit names its row by its key (`rows.ts`). One that cannot be
 * sent is told with its field and its value.
 */
import type { ApiResult } from "../api/client";
import type { Component, Edit, Issue, Model } from "../api/types";
import { wordsOf } from "../issues/issueWords";
import { components } from "./model";
import { own } from "./own";
import { type EditPlan, editsWrite } from "./plans";
import type { RowKeys } from "./rows";
import type { Write } from "./session";

const PLAN_LISTS = ["variables", "constraints"] as const;

const SHOWN = new WeakMap<RowKeys, ReadonlySet<string>>();

/** The keys of every row shown: read once for all the fields drawn with them. */
function shownRows(keys: RowKeys): ReadonlySet<string> {
  const known =
    SHOWN.get(keys) ??
    new Set([...PLAN_LISTS.flatMap((list) => keys[list]), ...Object.values(keys.sets).flat()]);
  SHOWN.set(keys, known);
  return known;
}

/** A field of the model's: `words` name it in a notice, and may be another's too (two rows of
 * one name); `place` is its own. */
export interface FieldName {
  place: string;
  words: string;
  /** The rows of a plan it stands in, by their keys (`""` for no decision, or no limit), its
   * column in them, and the keys of all the rows drawn with it. */
  rows?: { keys: readonly string[]; column: string; known: ReadonlySet<string> };
}

export interface Commit {
  /** The field, and what was typed, for the notice. */
  field: FieldName;
  typed: string;
  /** Built when its turn comes, from the model and the rows as they are then. */
  plan(model: Model, keys: RowKeys): Write | null;
  /** Why it can be made no more: what it changes has gone; `null` while it is there. */
  gone(model: Model, keys: RowKeys): string | null;
  /** What the write renamed that is no block, old id to new, such as a state of a population:
   * asked once it is saved, so the selection and the side panel follow it (issue 1143). */
  renames?(): Readonly<Record<string, string>>;
  /** Called once it is saved, with the model then shown. */
  saved?(): void;
}

/** A value that was not saved, and what the notice says of it. */
export interface Unsaved {
  field: FieldName;
  typed: string;
  text: string;
}

export const OUTSIDE_WHY = "Another client changed the model. Make the change again.";
export const GONE_WHY = "It was removed.";
export const LOST_WHY =
  "Another has the same name, so its place is not known. Make the change again.";
export const SAME_WHY =
  "Another row held the same, so its place is not known. Make the change again.";
export const UNREAD_WHY = "The service's answer could not be read. Make the change again.";

export function unsaved(field: FieldName, typed: string, why: string): Unsaved {
  const value = typed.trim() === "" ? "emptied" : `"${typed.trim()}"`;
  return { field, typed: typed.trim(), text: `Not saved: ${field.words}, ${value}. ${why}` };
}

/** A value given in a field. */
export type Given = Pick<Commit, "field" | "typed">;

/** Whether `saved` has the name, the column and the value of `told`, and each of its rows is the
 * same or in the place of one that has gone, not one there when the value was typed. */
function inPlaceOf(saved: Given, told: Unsaved, now: ReadonlySet<string>): boolean {
  const [at, was] = [saved.field.rows, told.field.rows];
  if (at === undefined || was === undefined || at.column !== was.column) return false;
  if (saved.field.words !== told.field.words || saved.typed.trim() !== told.typed) return false;
  return at.keys.every((key, list) => {
    const before = was.keys[list] ?? "";
    return key === before || (!now.has(before) && !was.known.has(key));
  });
}

/**
 * The notices left once `saved` is. It answers one at most: its own field's; or that of a field
 * whose row has gone and whose place it took, as an undo brings a row back or a write of a whole
 * model leaves one that could not be followed. Another value may be meant for another row of the
 * name, so its notice stays until it is dismissed.
 */
export function stillUnsaved(
  saved: Given,
  notices: readonly Unsaved[],
  keys: RowKeys,
): readonly Unsaved[] {
  const now = shownRows(keys);
  const answered =
    notices.find((told) => told.field.place === saved.field.place) ??
    notices.find((told) => inPlaceOf(saved, told, now));
  return notices.filter((told) => told !== answered);
}

/** Why the service refused a write. */
export function refusedWhy(result: ApiResult<unknown>): string {
  if (result.kind !== "refused") return "The service did not answer.";
  const { code, message } = result.error;
  const bare: Issue = { code, message, severity: "error", component: null, path: "", hint: "" };
  return wordsOf(result.issues[0] ?? bare, null).text;
}

/** A member of a set, by its place in it. */
export interface MemberAt {
  set: string;
  index: number;
}

/** The rows of a plan a field stands in, by place: a decision, a limit, or both for a
 * coefficient; the members of a table's cell, or the one member that a name is of. */
export interface PlanRows {
  variables?: number;
  constraints?: number;
  members?: readonly MemberAt[];
}

/** The key of a member, `""` for one that is not there. */
export const memberKey = (keys: RowKeys, { set, index }: MemberAt): string =>
  own<readonly string[]>(keys.sets, set)?.[index] ?? "";

/** What a field is, whichever row it is in: `/variables/type`, `/tables/cost/values`. */
function columnOf(path: string, rows: PlanRows): string {
  if (rows.members === undefined) return path.replace(/^\/(variables|constraints)\/\d+/, "/$1");
  return path.split("/", path.startsWith("/tables/") ? 4 : 3).join("/");
}

/** The field drawn at `path` in `rows`: its place is told by the rows' keys, not by their
 * places or names, which a write may change. */
export function planField(
  drawn: RowKeys,
  path: string,
  words: string,
  rows: PlanRows = {},
): FieldName {
  const keys = [
    ...PLAN_LISTS.map((list) => drawn[list][rows[list] ?? -1] ?? ""),
    ...(rows.members ?? []).map((member) => memberKey(drawn, member)),
  ];
  const column = columnOf(path, rows);
  const inRow = keys[0] === "" ? column : column.replace(/\/linear\/.*$/, "/linear");
  return {
    place: [...keys, inRow].join(" "),
    words,
    rows: { keys, column: inRow, known: shownRows(drawn) },
  };
}

/**
 * One field's change to a plan. `rows` are the field's as drawn with `drawn`; `change` is given
 * them as they are at its turn. `refuses` says why it cannot be made of the model as it is.
 */
export function planCommit(
  drawn: RowKeys,
  field: FieldName,
  typed: string,
  label: string,
  rows: PlanRows,
  change: (model: Model, rows: PlanRows) => Edit[] | null,
  refuses?: (model: Model, rows: PlanRows) => string | null,
): Commit {
  const named = PLAN_LISTS.flatMap((list) => {
    const at = rows[list];
    return at === undefined ? [] : [{ list, key: drawn[list][at] ?? "" }];
  });
  const members = rows.members?.map((at) => ({ set: at.set, key: memberKey(drawn, at) }));
  /** The rows as they are, `-1` for one that is not there. */
  const rowsIn = (keys: RowKeys): PlanRows => {
    const now: PlanRows = {};
    for (const { list, key } of named) now[list] = keys[list].indexOf(key);
    if (members !== undefined) {
      now.members = members.map(({ set, key }) => ({
        set,
        index: own<readonly string[]>(keys.sets, set)?.indexOf(key) ?? -1,
      }));
    }
    return now;
  };
  return {
    field,
    typed,
    plan: (model, keys) => editsWrite(label, (shown) => change(shown, rowsIn(keys)))(model),
    gone: (model, keys) => {
      const now = rowsIn(keys);
      const missing =
        named.find(({ list }) => now[list] === -1) ??
        members?.find((_, at) => now.members?.[at]?.index === -1);
      if (missing === undefined) return refuses?.(model, now) ?? null;
      return keys.lost.has(missing.key) ? LOST_WHY : GONE_WHY;
    },
  };
}

/** The field at `place` of a block, by the block's key. */
export function blockField(
  { key, id }: { key: string; id: string },
  place: string,
  words: string,
): FieldName {
  return { place: `${key} ${place}`, words: `${words} of ${id}` };
}

/** What is typed in a field of a block: the field's own `place` in it, its name, and the change. */
export interface TypedIn {
  place: string;
  name: string;
  typed: string;
  label: string;
}

/**
 * A field's change to a block, which is found by its `key` at its turn: a write before it may
 * rename the block, or remove it. `refuses` says why the block as it then is cannot take it.
 */
export function blockCommit(
  block: { key: string; id: string },
  { place, name, typed, label }: TypedIn,
  edits: (now: Component, keys: RowKeys) => EditPlan,
  refuses?: (now: Component, model: Model, keys: RowKeys) => string | null,
): Commit {
  const { key } = block;
  const blockIn = (model: Model, rowKeys: RowKeys) =>
    components(model)[rowKeys.components.indexOf(key)];
  return {
    field: blockField(block, place, name),
    typed,
    plan: (model, keys) => {
      const now = blockIn(model, keys);
      return now === undefined ? null : editsWrite(label, edits(now, keys))(model);
    },
    gone: (model, keys) => {
      const now = blockIn(model, keys);
      if (now === undefined) return keys.lost.has(key) ? LOST_WHY : GONE_WHY;
      return refuses?.(now, model, keys) ?? null;
    },
  };
}

/** The key of the row at `index` of the inner list `list`, or its place where the rows have none. */
export const innerKey = (keys: RowKeys, list: string, index: number): string =>
  own<readonly string[]>(keys.inside, list)?.[index] ?? String(index);

/**
 * Where the row `index` of an inner list, as drawn with `drawn`, is by `now`: `-1` where it has gone
 * (`rows.ts`; issue 872).
 */
export function innerRow(drawn: RowKeys, list: string, index: number, now: RowKeys): number {
  const key = own<readonly string[]>(drawn.inside, list)?.[index];
  if (key === undefined) return index;
  return own<readonly string[]>(now.inside, list)?.indexOf(key) ?? -1;
}
