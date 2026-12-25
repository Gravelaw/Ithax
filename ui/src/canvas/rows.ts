/**
 * Which row is which after a write (issue 795): a plan's decisions and limits, and the blocks.
 *
 * Each row has a key of its own from when it is first shown. The session carries the keys through
 * every change of the model (`SessionState.rowKeys`): after its own edits by what those edits did,
 * and after an undo or a redo by the same places read backwards or again. So a rename, or two
 * rows of one name, never confuse them. A write of a whole model (Reject, another client's) says
 * nothing of its rows, so there an id is followed only where one row has it.
 */
import type { Edit, Model } from "../api/types";
import { components } from "./model";
import { sameValue } from "./review";

const LISTS = ["variables", "constraints", "components"] as const;
type List = (typeof LISTS)[number];

/** For each row of a list before a write, its place after it, or one of the two below. */
export type Places = Record<List, number[]>;
/** The row was removed. */
export const GONE = -1;
/** Rows of one name: which of them it is now cannot be told. */
export const UNKNOWN = -2;

/** The key of each row shown, by its place. */
export type RowKeys = Record<List, readonly string[]> & {
  /** The keys of the rows that could not be followed. */
  lost: ReadonlySet<string>;
};
export const NO_ROWS: RowKeys = { variables: [], constraints: [], components: [], lost: new Set() };

function listOf(model: Model | null, list: List): readonly unknown[] {
  // The blocks are those the canvas can read, as it draws them.
  if (list === "components") return components(model);
  const value = model?.[list];
  return Array.isArray(value) ? value : [];
}

function idOf(item: unknown): unknown {
  return typeof item === "object" && item !== null ? (item as { id?: unknown }).id : undefined;
}

/** A row while edits are followed: its place before them (`GONE` for a new one) and its id. */
interface Moving {
  from: number;
  id: unknown;
}

/** Does to `rows` what `edit` did to the list; `false` when that cannot be read from it. */
function follow(rows: Moving[], list: List, edit: Edit): boolean {
  if (edit.edit === "set_path" || edit.edit === "remove_path") {
    const [, head, place, field, ...inner] = edit.path.split("/");
    if (head !== list) return true;
    if (place === undefined) return false;
    const at = place === "-" ? rows.length : Number(place);
    if (field === undefined) {
      if (edit.edit === "remove_path") rows.splice(at, 1);
      else if (at === rows.length) rows.push({ from: GONE, id: idOf(edit.value) });
      else return false;
    } else if (field === "id" && inner.length === 0) {
      const row = rows[at];
      if (row) row.id = edit.edit === "set_path" ? edit.value : undefined;
    }
    return true;
  }
  if (list !== "components") return true;
  if (edit.edit === "add_component") rows.push({ from: GONE, id: edit.id });
  if (edit.edit === "remove_component" || edit.edit === "rename_component") {
    const at = rows.findIndex(({ id }) => id === edit.id);
    if (edit.edit === "remove_component") rows.splice(at, at < 0 ? 0 : 1);
    else if (rows[at]) rows[at].id = edit.new_id;
  }
  return true;
}

/** The places after `edits`, or `null` when `after` is not what they make of `before`. */
function byEdits(
  list: List,
  before: readonly unknown[],
  after: readonly unknown[],
  edits: readonly Edit[],
): number[] | null {
  const rows = before.map((item, from): Moving => ({ from, id: idOf(item) }));
  if (!edits.every((edit) => follow(rows, list, edit))) return null;
  if (rows.length !== after.length) return null;
  if (!rows.every(({ id }, at) => sameValue(id, idOf(after[at])))) return null;
  const places = before.map(() => GONE);
  rows.forEach(({ from }, to) => {
    if (from >= 0) places[from] = to;
  });
  return places;
}

/** The places by id alone, for an id one row has before and after. */
function byIds(before: readonly unknown[], after: readonly unknown[]): number[] {
  const count = (items: readonly unknown[]) => {
    const places = new Map<unknown, number[]>();
    items.forEach((item, at) => {
      const id = idOf(item);
      const same = places.get(id);
      if (same) same.push(at);
      else places.set(id, [at]);
    });
    return places;
  };
  const was = count(before);
  const is = count(after);
  const places = before.map((item) => {
    const id = idOf(item);
    const to = is.get(id) ?? [];
    if (to.length === 0) return GONE;
    return id !== undefined && to.length === 1 && was.get(id)?.length === 1
      ? (to[0] ?? GONE)
      : UNKNOWN;
  });
  // A list the write left as it was needs no names.
  return places.includes(UNKNOWN) && sameValue(before, after) ? before.map((_, at) => at) : places;
}

/** Where a write takes each row: by its `edits`, or for a whole model (`null`) by their ids. */
export function rowPlaces(
  before: Model | null,
  after: Model,
  edits: readonly Edit[] | null,
): Places {
  const of = (list: List) => {
    const [was, is] = [listOf(before, list), listOf(after, list)];
    return (edits === null ? null : byEdits(list, was, is, edits)) ?? byIds(was, is);
  };
  return {
    variables: of("variables"),
    constraints: of("constraints"),
    components: of("components"),
  };
}

/** The places of the undo of a write that made `after` and took each row to `places`. */
export function undone(places: Places, after: Model): Places {
  const back = (list: List) => {
    const from = listOf(after, list).map(() => GONE);
    places[list].forEach((to, at) => {
      if (to >= 0) from[to] = at;
    });
    return from;
  };
  return {
    variables: back("variables"),
    constraints: back("constraints"),
    components: back("components"),
  };
}

let made = 0;

/** The keys once the rows have gone to `places` in `after`; a row not there before gets a new one. */
export function movedKeys(keys: RowKeys, places: Places, after: Model): RowKeys {
  const lost = new Set(keys.lost);
  const of = (list: List) => {
    const next: string[] = [];
    places[list].forEach((to, from) => {
      const key = keys[list][from];
      if (key === undefined) return;
      if (to >= 0) next[to] = key;
      else if (to === UNKNOWN) lost.add(key);
    });
    return Array.from(listOf(after, list), (_, at) => {
      if (next[at] === undefined) made += 1;
      return next[at] ?? `row-${made}`;
    });
  };
  return {
    variables: of("variables"),
    constraints: of("constraints"),
    components: of("components"),
    lost,
  };
}
