/**
 * Which row is which after a write (issue 795): a plan's decisions, limits and members of its sets
 * (issue 118), the blocks, and the rows of the lists inside a block or an experiment (issue 872).
 *
 * Each row has a key of its own from when it is first shown. The session carries the keys through
 * every change of the model (`SessionState.rowKeys`): after its own edits by what those edits did,
 * and after an undo or a redo by the same places read backwards or again. So a rename, or two
 * rows of one name, never confuse them. A write of a whole model (Reject, another client's) says
 * nothing of its rows, so there an id is followed only where one row has it.
 *
 * The rows of an inner list have no edit of their own (a removal writes the whole list), and some no
 * name, so they are followed by what they hold (`matched`), one write at a time.
 */
import type { Edit, Model } from "../api/types";
import { components, experiments, pointer, scenariosOf } from "./model";
import { own, record } from "./own";
import { sameValue } from "./review";

const LISTS = ["variables", "constraints", "components"] as const;
type List = (typeof LISTS)[number];

/** For each row of a list before a write, its place after it, or one of the two below. */
export type Places = Record<List, number[]> & {
  /** The same for the members of each set of a plan. */
  sets: Readonly<Record<string, number[]>>;
};
/** The row was removed. */
export const GONE = -1;
/** Rows of one name: which of them it is now cannot be told. */
export const UNKNOWN = -2;

/** The key of each row shown, by its place. */
export type RowKeys = Record<List, readonly string[]> & {
  /** The key of each member of each set. */
  sets: Readonly<Record<string, readonly string[]>>;
  /** The key of each row of each inner list, by the list's name (`insideBlock`, `SCENARIOS`). */
  inside: Readonly<Record<string, readonly string[]>>;
  /** The keys of the rows that could not be followed. */
  lost: ReadonlySet<string>;
};
export const NO_ROWS: RowKeys = {
  variables: [],
  constraints: [],
  components: [],
  sets: {},
  inside: {},
  lost: new Set(),
};

/** The name of the list at `path` (`/shifts`) of the block with the key `block`. */
export const insideBlock = (block: string, path: string): string => `${block} ${path}`;
/** The name of an experiment's scenarios. */
export const scenariosIn = (experiment: string): string => `scenarios ${experiment}`;
export const OBJECTIVES = "objectives";

function listOf(model: Model | null, list: List): readonly unknown[] {
  // The blocks are those the canvas can read, as it draws them.
  if (list === "components") return components(model);
  const value = model?.[list];
  return Array.isArray(value) ? value : [];
}

/** The sets of a plan that list their members, by their ids. */
function setLists(model: Model | null): Record<string, readonly unknown[]> {
  const lists = record<readonly unknown[]>();
  const sets = model?.sets;
  if (typeof sets !== "object" || sets === null || Array.isArray(sets)) return lists;
  for (const [id, members] of Object.entries(sets)) if (Array.isArray(members)) lists[id] = members;
  return lists;
}

/** The name of a row: a member of a set is its own. */
function idOf(item: unknown): unknown {
  if (typeof item === "string") return item;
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

/** The same for the members of the set `id`. */
function followMembers(rows: Moving[], id: string, edit: Edit): boolean {
  if (edit.edit !== "set_path" && edit.edit !== "remove_path") return true;
  const list = pointer(["sets", id]);
  if (edit.path === "/sets" || edit.path === list) return false;
  if (!edit.path.startsWith(`${list}/`)) return true;
  const place = edit.path.slice(list.length + 1);
  const at = place === "-" ? rows.length : Number(place);
  if (edit.edit === "remove_path") rows.splice(at, 1);
  else if (at === rows.length) rows.push({ from: GONE, id: edit.value });
  else if (rows[at]) rows[at].id = edit.value;
  return true;
}

/** The places after `edits`, or `null` when `after` is not what they make of `before`. */
function byEdits(
  followed: (rows: Moving[], edit: Edit) => boolean,
  before: readonly unknown[],
  after: readonly unknown[],
  edits: readonly Edit[],
): number[] | null {
  const rows = before.map((item, from): Moving => ({ from, id: idOf(item) }));
  if (!edits.every((edit) => followed(rows, edit))) return null;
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
  const places = (
    was: readonly unknown[],
    is: readonly unknown[],
    followed: (rows: Moving[], edit: Edit) => boolean,
  ) => (edits === null ? null : byEdits(followed, was, is, edits)) ?? byIds(was, is);
  const of = (list: List) =>
    places(listOf(before, list), listOf(after, list), (rows, edit) => follow(rows, list, edit));
  const [was, is] = [setLists(before), setLists(after)];
  return {
    variables: of("variables"),
    constraints: of("constraints"),
    components: of("components"),
    sets: eachOf(was, (members, id) =>
      places(members, own<readonly unknown[]>(is, id) ?? [], (rows, edit) =>
        followMembers(rows, id, edit),
      ),
    ),
  };
}

/** A record with what `make` gives for each entry of `lists`. */
function eachOf<T, U>(lists: Record<string, T>, make: (list: T, id: string) => U) {
  const made = record<U>();
  for (const [id, list] of Object.entries(lists)) made[id] = make(list, id);
  return made;
}

/** The places of the undo of a write that made `after` and took each row to `places`. */
export function undone(places: Places, after: Model): Places {
  const reversed = (rows: readonly unknown[], went: readonly number[]) => {
    const from = rows.map(() => GONE);
    went.forEach((to, at) => {
      if (to >= 0) from[to] = at;
    });
    return from;
  };
  const back = (list: List) => reversed(listOf(after, list), places[list]);
  return {
    variables: back("variables"),
    constraints: back("constraints"),
    components: back("components"),
    sets: eachOf(setLists(after), (members, id) => reversed(members, own(places.sets, id) ?? [])),
  };
}

/** The lists inside the blocks and the experiments, by name; `blocks` are the blocks' keys. */
function innerLists(model: Model | null, blocks: readonly string[]) {
  const lists = record<readonly unknown[]>();
  if (model === null) return lists;
  const walk = (block: string, path: string[], value: unknown): void => {
    if (typeof value !== "object" || value === null) return;
    if (Array.isArray(value)) {
      const isRows = path[0] === "states" || value.some((row) => typeof row === "object");
      if (isRows) lists[insideBlock(block, pointer(path))] = value;
      return;
    }
    for (const [key, held] of Object.entries(value)) walk(block, [...path, key], held);
  };
  components(model).forEach(({ params }, at) => {
    walk(blocks[at] ?? "", [], params);
  });
  // The scenarios are those the screen can read, as it draws them.
  for (const one of experiments(model)) lists[scenariosIn(one.id)] = scenariosOf(one);
  if (Array.isArray(model.objectives)) lists[OBJECTIVES] = model.objectives;
  return lists;
}

/** How many of `rows` there are of each. */
function counted(rows: readonly string[]): Map<string, number> {
  const count = new Map<string, number>();
  for (const row of rows) count.set(row, (count.get(row) ?? 0) + 1);
  return count;
}

/** The rows that `ends` leaves after each one that was followed, -1 being the start of the list. */
function unfollowed(ends: readonly number[]): Map<number, number[]> {
  const gaps = new Map<number, number[]>();
  let after = -1;
  ends.forEach((other, at) => {
    if (other !== GONE) after = at;
    else if (!gaps.get(after)?.push(at)) gaps.set(after, [at]);
  });
  return gaps;
}

/**
 * Where one write takes each row of an inner list, by what the rows hold. A row is known by its
 * name, or by all it holds: first those at the start and at the end that are as they were, then each that
 * is there once before and after, wherever it went. What is left between two of those was changed in
 * its place where there are as many as before; else it has gone. Of rows that are the same, which
 * one was removed cannot be told.
 */
export function matched(before: readonly unknown[], after: readonly unknown[]): number[] {
  if (before === after) return before.map((_, at) => at);
  const marks = (rows: readonly unknown[]) =>
    rows.map((row) => {
      const id = idOf(row);
      return typeof id === "string" ? id : JSON.stringify(row);
    });
  const [was, is] = [marks(before), marks(after)];
  const places = was.map(() => GONE);
  const from = is.map(() => GONE);
  const pair = (old: number, now: number) => {
    places[old] = now;
    from[now] = old;
  };
  let start = 0;
  while (start < was.length && start < is.length && was[start] === is[start]) {
    pair(start, start);
    start += 1;
  }
  if (start === was.length) return places;
  let end = 0;
  while (
    end < was.length - start &&
    end < is.length - start &&
    was[was.length - 1 - end] === is[is.length - 1 - end]
  ) {
    end += 1;
    pair(was.length - end, is.length - end);
  }
  const [had, has] = [counted(was), counted(is)];
  const placeOf = new Map(is.map((mark, now) => [mark, now]));
  was.forEach((mark, old) => {
    if (places[old] === GONE && had.get(mark) === 1 && has.get(mark) === 1)
      pair(old, placeOf.get(mark) ?? GONE);
  });
  const fresh = unfollowed(from);
  for (const [prior, olds] of unfollowed(places)) {
    const news = fresh.get(prior < 0 ? prior : (places[prior] ?? GONE)) ?? [];
    if (news.length === olds.length)
      olds.forEach((old, at) => {
        pair(old, news[at] ?? GONE);
      });
  }
  if (is.length >= was.length) return places;
  return places.map((to, old) => {
    const mark = was[old] ?? "";
    const count = had.get(mark) ?? 0;
    return count > 1 && (has.get(mark) ?? 0) < count ? UNKNOWN : to;
  });
}

let made = 0;

/** The keys once the rows of `before` have gone to `places` in `after`; a row not there before gets a
 * new one. */
export function movedKeys(
  rowKeys: RowKeys,
  places: Places,
  after: Model,
  before: Model | null,
): RowKeys {
  const lost = new Set(rowKeys.lost);
  const moved = (
    was: readonly string[],
    went: readonly number[],
    is: readonly unknown[],
  ): string[] => {
    const next: string[] = [];
    went.forEach((to, from) => {
      const key = was[from];
      if (key === undefined) return;
      if (to >= 0) next[to] = key;
      else if (to === UNKNOWN) lost.add(key);
    });
    return Array.from(is, (_, at) => {
      if (next[at] === undefined) made += 1;
      return next[at] ?? `row-${made}`;
    });
  };
  const of = (list: List) => moved(rowKeys[list], places[list], listOf(after, list));
  const blocks = of("components");
  const inner = innerLists(before, rowKeys.components);
  return {
    variables: of("variables"),
    constraints: of("constraints"),
    components: blocks,
    sets: eachOf(setLists(after), (members, id) =>
      moved(own(rowKeys.sets, id) ?? [], own(places.sets, id) ?? [], members),
    ),
    inside: eachOf(innerLists(after, blocks), (rows, list) =>
      moved(own(rowKeys.inside, list) ?? [], matched(own(inner, list) ?? [], rows), rows),
    ),
    lost,
  };
}
