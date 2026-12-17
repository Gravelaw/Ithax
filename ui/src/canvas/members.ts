/**
 * The members of an indexed plan's sets, edited in the Table view (issue 118, judge decision
 * on issue 546): add, rename and remove a member, each one batch of `set_path` and
 * `remove_path` edits, so one undo step.
 *
 * A change to a set's members reaches everything keyed by them, in the same batch:
 * - every table over the set, or over an alias of it (spec 1 "Indexed optimization"): its
 *   `values` are rebuilt for the new members, each cell kept under its member's new name, a
 *   removed member's cells dropped and a new member's cells set to `NEW_CELL`
 *   (`docs/decisions/2026-12-17-a-new-member-s-cells.md`);
 * - every coefficient keyed by an expanded name in a `linear` map (`ship[north,park]`),
 *   renamed or removed where a place of the decision's `over` reads the set;
 * - a table bound, which is a table, so the first point covers it.
 *
 * An alias has no members of its own and follows the set it names. Nothing here judges the
 * result: a set left empty, or a member a term cannot do without, is written as asked, and
 * the service's issues say what is wrong.
 */
import type { Edit, Model } from "../api/types";
import { pointer } from "./model";
import { own } from "./own";
import { constraintsOf, linearOf, setsOf, variablesOf } from "./plan";

/** The value of a cell a new member adds to a table. */
export const NEW_CELL = 0;

type Plain = Record<string, unknown>;

function isPlain(value: unknown): value is Plain {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A set as the file holds it: its members, or the set it is an alias of. */
export interface SetEntry {
  id: string;
  members: string[] | null;
  alias: string | null;
}

/** The model's sets, in file order. */
export function setEntries(model: Model): SetEntry[] {
  const sets = own(model, "sets");
  if (!isPlain(sets)) return [];
  return Object.entries(sets).map(([id, value]) => {
    if (Array.isArray(value)) {
      return { id, members: value.filter((item) => typeof item === "string"), alias: null };
    }
    const alias = own(value, "alias");
    return { id, members: null, alias: typeof alias === "string" ? alias : null };
  });
}

/** The set whose members `set` holds: itself, or the set it is an alias of. */
function baseOf(entries: readonly SetEntry[], set: string): string {
  return entries.find((entry) => entry.id === set)?.alias ?? set;
}

/** Each set's members after the change, aliases reading their set's. */
function membersAfter(entries: readonly SetEntry[], base: string, next: string[]) {
  const members = new Map<string, string[]>();
  for (const entry of entries) {
    const of = entry.alias ?? entry.id;
    const listed = entries.find((item) => item.id === of)?.members ?? [];
    members.set(entry.id, of === base ? next : listed);
  }
  return members;
}

/**
 * `values` rebuilt over `over` with the members after the change: each cell kept where its
 * old key (`old` maps a member of the changed set to its old name) has a number, else
 * `NEW_CELL`; and whether any cell was new.
 */
function rebuilt(
  values: unknown,
  over: readonly string[],
  members: Map<string, string[]>,
  changed: (set: string) => boolean,
  old: (member: string) => string,
): { values: unknown; grew: boolean } {
  let grew = false;
  const build = (holder: unknown, depth: number): unknown => {
    if (depth === over.length) {
      if (typeof holder === "number") return holder;
      grew = true;
      return NEW_CELL;
    }
    const set = over[depth] ?? "";
    const out: Plain = {};
    for (const member of members.get(set) ?? []) {
      const from = changed(set) ? old(member) : member;
      out[member] = build(isPlain(holder) ? own(holder, from) : undefined, depth + 1);
    }
    return out;
  };
  const built = build(values, 0);
  return { values: built, grew };
}

export interface MemberPlan {
  edits: Edit[];
  /** The tables that gained cells, set to `NEW_CELL`. */
  grown: string[];
}

/** The edits that give `set` the members `next`, `old` naming each member's old name. */
function plan(
  model: Model,
  set: string,
  next: string[],
  old: (member: string) => string,
  renamed: (member: string) => string | null,
): MemberPlan {
  const entries = setEntries(model);
  const base = baseOf(entries, set);
  const members = membersAfter(entries, base, next);
  const changed = (id: string) => baseOf(entries, id) === base;
  const edits: Edit[] = [{ edit: "set_path", path: pointer(["sets", base]), value: next }];
  const grown: string[] = [];
  const tables = own(model, "tables");
  for (const [id, table] of Object.entries(isPlain(tables) ? tables : {})) {
    const over = setsOf(table, "over");
    if (!over.some(changed)) continue;
    const before = own(table, "values");
    const after = rebuilt(before, over, members, changed, old);
    if (JSON.stringify(after.values) === JSON.stringify(before)) continue;
    if (after.grew) grown.push(id);
    edits.push({ edit: "set_path", path: pointer(["tables", id, "values"]), value: after.values });
  }
  edits.push(...linearEdits(model, changed, renamed));
  return { edits, grown };
}

/** The `linear` keys naming a changed member at a place of the changed set: renamed or
 * removed (`renamed` gives the new member, or `null` to remove). */
function linearEdits(
  model: Model,
  changed: (set: string) => boolean,
  renamed: (member: string) => string | null,
): Edit[] {
  const overs = new Map(
    variablesOf(model).map(({ item }) => [String(item.id), setsOf(item, "over")] as const),
  );
  const holders: [string[], unknown][] = [
    [["objective"], model.objective],
    ...constraintsOf(model).map(({ index, item }): [string[], unknown] => [
      ["constraints", String(index)],
      item,
    ]),
  ];
  const edits: Edit[] = [];
  for (const [at, holder] of holders) {
    for (const [key, value] of Object.entries(linearOf(holder))) {
      const found = /^(.+)\[([^[\]]*)\]$/.exec(key);
      const over = found ? overs.get(found[1] ?? "") : undefined;
      if (!found || over === undefined) continue;
      const places = (found[2] ?? "").split(",");
      if (places.length !== over.length) continue;
      let removed = false;
      const next = places.map((member, place) => {
        if (!changed(over[place] ?? "")) return member;
        const to = renamed(member);
        if (to === null) removed = true;
        return to ?? member;
      });
      const nextKey = `${found[1]}[${next.join(",")}]`;
      if (!removed && nextKey === key) continue;
      edits.push({ edit: "remove_path", path: pointer([...at, "linear", key]) });
      if (!removed) {
        edits.push({ edit: "set_path", path: pointer([...at, "linear", nextKey]), value });
      }
    }
  }
  return edits;
}

function listed(model: Model, set: string): string[] | null {
  const entries = setEntries(model);
  return entries.find((entry) => entry.id === baseOf(entries, set))?.members ?? null;
}

/** Adds `member` at the end of `set`; `null` when the set lists no members or has it. */
export function addMemberPlan(model: Model, set: string, member: string): MemberPlan | null {
  const members = listed(model, set);
  if (members === null || members.includes(member)) return null;
  return plan(
    model,
    set,
    [...members, member],
    (name) => name,
    (name) => name,
  );
}

/** Renames `from` to `to` in `set`, in its place; `null` when it is not there or `to` is. */
export function renameMemberPlan(
  model: Model,
  set: string,
  from: string,
  to: string,
): MemberPlan | null {
  const members = listed(model, set);
  if (members === null || !members.includes(from) || members.includes(to)) return null;
  return plan(
    model,
    set,
    members.map((name) => (name === from ? to : name)),
    (name) => (name === to ? from : name),
    (name) => (name === from ? to : name),
  );
}

/** Removes `member` from `set`; `null` when it is not there. */
export function removeMemberPlan(model: Model, set: string, member: string): MemberPlan | null {
  const members = listed(model, set);
  if (members === null || !members.includes(member)) return null;
  return plan(
    model,
    set,
    members.filter((name) => name !== member),
    (name) => name,
    (name) => (name === member ? null : name),
  );
}

/**
 * One grid of a table's cells (issue 118): rows of `rows`, columns of `columns`, each cell at
 * `prefix`, its row and its column. A table over one set is one grid of one column; over two
 * sets, one grid, rows the first set and columns the second; over three or more, one grid for
 * each combination of members of the sets before the last two, named by them.
 */
export interface Grid {
  /** The members of the leading sets, in order; empty for one or two sets. */
  prefix: string[];
  rows: string[];
  /** `[]` for a table over one set: its cells have no column. */
  columns: string[];
}

/** The members a set lists, through its alias. */
export function membersOf(model: Model, set: string): string[] {
  return listed(model, set) ?? [];
}

export function gridsOf(model: Model, over: readonly string[]): Grid[] {
  if (over.length === 0) return [];
  const members = over.map((set) => membersOf(model, set));
  if (over.length === 1) return [{ prefix: [], rows: members[0] ?? [], columns: [] }];
  const rows = members.at(-2) ?? [];
  const columns = members.at(-1) ?? [];
  let prefixes: string[][] = [[]];
  for (const list of members.slice(0, -2)) {
    prefixes = prefixes.flatMap((prefix) => list.map((member) => [...prefix, member]));
  }
  return prefixes.map((prefix) => ({ prefix, rows, columns }));
}

/** The edit that sets one cell of table `table` at `keys`: one `set_path`, not the table. */
export function cellEdit(table: string, keys: readonly string[], value: unknown): Edit {
  return { edit: "set_path", path: pointer(["tables", table, "values", ...keys]), value };
}
