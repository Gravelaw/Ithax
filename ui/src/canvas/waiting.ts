/**
 * Fields whose change waits its turn (issue 795; `docs/decisions/2026-12-25-a-typed-value-waits.md`).
 *
 * A field of a plan's Table view or of the Parameters panel that is left while a write
 * awaits its answer gives the session a `Commit`. The session sends it after that write,
 * built from the model as it then is. Between the two, a write may rename or remove the row
 * the field stands in, so a commit names its row by its key (`rows.ts`). One that cannot be
 * sent is told with its field and its value.
 */
import type { ApiResult } from "../api/client";
import type { Edit, Model } from "../api/types";
import { editsWrite } from "./plans";
import type { RowKeys } from "./rows";
import type { Write } from "./session";

const PLAN_LISTS = ["variables", "constraints"] as const;

/** The keys of every row shown. */
const shownRows = (keys: RowKeys): ReadonlySet<string> =>
  new Set(PLAN_LISTS.flatMap((list) => keys[list]));

/** A field of the model's: `words` name it in a notice, and may be another's too (two rows of
 * one name); `place` is its own. */
export interface FieldName {
  place: string;
  words: string;
  /** The keys of the rows it stands in, and of all the rows drawn with it. */
  rows?: { keys: readonly string[]; known: ReadonlySet<string> };
}

export interface Commit {
  /** The field, and what was typed, for the notice. */
  field: FieldName;
  typed: string;
  /** Built when its turn comes, from the model and the rows as they are then. */
  plan(model: Model, keys: RowKeys): Write | null;
  /** Why it can be made no more: what it changes has gone; `null` while it is there. */
  gone(model: Model, keys: RowKeys): string | null;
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
export const UNREAD_WHY = "The service's answer could not be read. Make the change again.";

export function unsaved(field: FieldName, typed: string, why: string): Unsaved {
  const value = typed.trim() === "" ? "emptied" : `"${typed.trim()}"`;
  return { field, typed: typed.trim(), text: `Not saved: ${field.words}, ${value}. ${why}` };
}

/**
 * Whether saving `saved` answers the notice `told`: it is the same field; or it has the same name
 * and the same value, and stands in the place of a row that has gone, as an undo brings a row back
 * or a write of a whole model leaves one that could not be followed. A row that was there when the
 * value was typed is not in the place of another. Another value may be meant for another row of
 * the name, so its notice stays until it is dismissed.
 */
export function answers(saved: Commit, told: Unsaved, keys: RowKeys): boolean {
  if (saved.field.place === told.field.place) return true;
  if (saved.field.words !== told.field.words || saved.typed.trim() !== told.typed) return false;
  const now = shownRows(keys);
  const { keys: gone, known } = told.field.rows ?? { keys: [], known: now };
  return (saved.field.rows?.keys ?? []).every((key, at) => {
    const was = gone[at] ?? "";
    return key === was || (!now.has(was) && !known.has(key));
  });
}

/** Why the service refused a write, in its own words. */
export function refusedWhy(result: ApiResult<unknown>): string {
  if (result.kind !== "refused") return "The service did not answer.";
  return result.issues[0]?.message ?? result.error.message;
}

/** The rows of a plan a field stands in, by place: a decision, a limit, or both for a coefficient. */
export interface PlanRows {
  variables?: number;
  constraints?: number;
}

/** The field drawn at `path` in `rows`: its place is told by the rows' keys, not by their
 * places or names, which a write may change. */
export function planField(
  drawn: RowKeys,
  path: string,
  words: string,
  rows: PlanRows = {},
): FieldName {
  const keys = PLAN_LISTS.map((list) => drawn[list][rows[list] ?? -1] ?? "");
  const column = path.replace(/^\/(variables|constraints)\/\d+/, "/$1");
  const inRow = keys[0] === "" ? column : column.replace(/\/linear\/.*$/, "/linear");
  return {
    place: [...keys, inRow].join(" "),
    words,
    rows: { keys: keys.filter((key) => key !== ""), known: shownRows(drawn) },
  };
}

/**
 * One field's change to a plan. `rows` are the field's as drawn with `drawn`; `change` is given
 * them as they are at its turn.
 */
export function planCommit(
  drawn: RowKeys,
  field: FieldName,
  typed: string,
  label: string,
  rows: PlanRows,
  change: (model: Model, rows: PlanRows) => Edit[] | null,
): Commit {
  const named = PLAN_LISTS.flatMap((list) => {
    const at = rows[list];
    return at === undefined ? [] : [{ list, key: drawn[list][at] ?? "" }];
  });
  return {
    field,
    typed,
    plan: (model, keys) => {
      const now: PlanRows = {};
      for (const { list, key } of named) now[list] = keys[list].indexOf(key);
      return editsWrite(label, (shown) => change(shown, now))(model);
    },
    gone: (_, keys) => {
      const missing = named.find(({ list, key }) => !keys[list].includes(key));
      if (missing === undefined) return null;
      return keys.lost.has(missing.key) ? LOST_WHY : GONE_WHY;
    },
  };
}
