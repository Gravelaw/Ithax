/**
 * The sets and tables of an indexed plan (spec 1 "Indexed optimization"), as the Table view reads
 * and changes them (issue 118, option A of issue 546): a set's members, a table's cells, and a
 * bound that is a table. Every change is one batch of `set_path` and `remove_path` edits.
 *
 * A member is named in its set, in every table over that set or over an alias of it, and in each
 * coefficient and expression that names one member's decision (`ship[north,park]`). Renaming
 * changes them all. Removing takes its numbers and coefficients out; an expression that names it
 * stays, and the service says so. A new member's cells are left empty, to fill in: a number put
 * there unasked would be an answer nobody gave.
 */
import type { Edit, Model } from "../../../api/types";
import { identifier } from "../../identifiers";
import { pointer, readNumber, singular, valueAt } from "../../model";
import { hasOwn, own, setOwn } from "../../own";
import { sameValue } from "../../review";
import type { MemberAt } from "../../waiting";
import { constraintsOf, setsOf, tableOf, variablesOf } from "./plan";

type Plain = Record<string, unknown>;

export function isPlain(value: unknown): value is Plain {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export interface PlanSet {
  id: string;
  /** The members that are text, each with its place in the list; none for an alias. */
  members: { index: number; name: string }[];
  /** The set whose members an alias has. */
  alias: string | null;
}

/** The sets, in the file's order. */
export function planSets(model: Model): PlanSet[] {
  if (!isPlain(model.sets)) return [];
  return Object.entries(model.sets).map(([id, held]) => {
    const alias = own(held, "alias");
    const list = Array.isArray(held) ? held : [];
    return {
      id,
      alias: isPlain(held) && typeof alias === "string" ? alias : null,
      members: list.flatMap((name, index) => (typeof name === "string" ? [{ index, name }] : [])),
    };
  });
}

/** The set that holds the members of `id`: the one an alias names, or itself. */
function holderOf(model: Model, id: string): string {
  const alias = own(own(model.sets, id), "alias");
  return typeof alias === "string" ? alias : id;
}

/** The members of a set or an alias, or `null` when it lists none that can be read. */
export function membersOf(model: Model, id: string): string[] | null {
  const list = own(model.sets, holderOf(model, id));
  if (!Array.isArray(list) || !list.every((name) => typeof name === "string")) return null;
  return [...new Set(list as string[])];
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

export interface PlanTable {
  id: string;
  /** The sets it is over, and for each the one that lists its members: itself, or an alias's. */
  over: string[];
  holders: string[];
  /** The members of each, or `null` for a table that cannot be drawn as it is. */
  axes: string[][] | null;
}

/** One table, by its id. */
export function planTable(model: Model, id: string): PlanTable {
  const table = own(model.tables, id);
  const over = setsOf(table, "over");
  const all = own(table, "over");
  const axes = over.map((set) => membersOf(model, set));
  const isWhole = Array.isArray(all) && all.length === over.length;
  return {
    id,
    over,
    holders: over.map((set) => holderOf(model, set)),
    axes: isWhole && axes.every((names) => names !== null) ? axes : null,
  };
}

export function planTables(model: Model): PlanTable[] {
  return isPlain(model.tables) ? Object.keys(model.tables).map((id) => planTable(model, id)) : [];
}

/** How a table is drawn: a row for each combination of the members of `down`, and a column for
 * each of `across`, the last set of two or more. With `null` it has one column of numbers. */
export interface Layout {
  down: readonly string[][];
  across: readonly string[] | null;
}

export function layoutOf(axes: readonly string[][]): Layout {
  return axes.length < 2
    ? { down: axes, across: null }
    : { down: axes.slice(0, -1), across: axes.at(-1) ?? null };
}

export function rowCount({ down }: Layout): number {
  return down.reduce((count, names) => count * names.length, 1);
}

/** The members that name row `at`, the first set changing slowest. */
export function rowAt({ down }: Layout, at: number): string[] {
  const names: string[] = [];
  let left = at;
  for (const members of [...down].reverse()) {
    names.unshift(members[left % members.length] ?? "");
    left = Math.floor(left / members.length);
  }
  return names;
}

/** The place of `names` among the rows, or -1. */
export function rowOf({ down }: Layout, names: readonly string[]): number {
  let at = 0;
  for (const [place, members] of down.entries()) {
    const found = members.indexOf(names[place] ?? "");
    if (found < 0) return -1;
    at = at * members.length + found;
  }
  return at;
}

const VALUES = "values";

/** The place of a cell in the model. */
export const cellPath = (table: string, names: readonly string[]): string =>
  pointer(["tables", table, VALUES, ...names]);

/** What the file holds for a cell; `undefined` when it is still to fill in. */
export function cellValue(model: Model, table: string, names: readonly string[]): unknown {
  return valueAt(model, ["tables", table, VALUES, ...names]);
}

/** How many cells of a table hold nothing. */
export function emptyCells(model: Model, { id, axes }: PlanTable): number {
  if (axes === null) return 0;
  const count = (held: unknown, depth: number): number => {
    const names = axes[depth];
    if (names === undefined) return held === undefined ? 1 : 0;
    if (!isPlain(held)) return axes.slice(depth).reduce((all, each) => all * each.length, 1);
    return names.reduce((all, name) => all + count(own(held, name), depth + 1), 0);
  };
  return count(own(own(model.tables, id), VALUES), 0);
}

/** The first empty cell of the table that `path` is in, at or below it; else `path` itself. An
 * issue about a missing member is at the level that lacks it. */
export function emptyCellPath(model: Model, path: string): string {
  const [list, id = "", values, ...names] = segmentsOf(path);
  if (list !== "tables" || values !== VALUES) return path;
  const { axes } = planTable(model, id);
  if (axes === null) return path;
  const find = (at: string[]): string[] | null => {
    const members = axes[at.length];
    if (members === undefined) return cellValue(model, id, at) === undefined ? at : null;
    for (const name of members) {
      const found = find([...at, name]);
      if (found !== null) return found;
    }
    return null;
  };
  const found = names.length < axes.length ? find(names) : null;
  return found === null ? path : cellPath(id, found);
}

export function segmentsOf(path: string): string[] {
  return path
    .split("/")
    .slice(1)
    .map((part) => part.replace(/~1/g, "/").replace(/~0/g, "~"));
}

/**
 * Sets one cell to what was typed; emptied, it is taken out, to fill in again. The levels that
 * lead to a cell of a new member are made with it.
 */
export function cellEdits(
  model: Model,
  table: string,
  names: readonly string[],
  typed: string,
): Edit[] | null {
  const held = cellValue(model, table, names);
  if (typed.trim() === "") {
    // The one number of a table over no set is the whole of its values, which it needs.
    if (held === undefined || names.length === 0) return null;
    return [{ edit: "remove_path", path: cellPath(table, names) }];
  }
  const value = readNumber(typed);
  return sameValue(held, value) ? null : [setCells(model, table, [{ names, value }])].flat();
}

/** One cell and what to put there; `undefined` takes it out. */
export interface CellChange {
  names: readonly string[];
  value: unknown;
}

/** Sets cells: one alone by its own path, where the level above it is there, else the whole of
 * the table's values. */
export function setCells(model: Model, table: string, changes: readonly CellChange[]): Edit[] {
  const [only] = changes;
  if (only === undefined) return [];
  const above = valueAt(model, ["tables", table, VALUES, ...only.names.slice(0, -1)]);
  if (changes.length === 1 && (only.names.length === 0 || isPlain(above))) {
    const path = cellPath(table, only.names);
    return only.value === undefined
      ? [{ edit: "remove_path", path }]
      : [{ edit: "set_path", path, value: only.value }];
  }
  const root = structuredClone(own(own(model.tables, table), VALUES));
  const values: Plain = isPlain(root) ? root : {};
  for (const { names, value } of changes) {
    let here = values;
    for (const name of names.slice(0, -1)) {
      const next = own(here, name);
      const level: Plain = isPlain(next) ? next : {};
      if (level !== next) setOwn(here, name, level);
      here = level;
    }
    const last = names.at(-1) ?? "";
    if (value === undefined) delete here[last];
    else setOwn(here, last, value);
  }
  return [{ edit: "set_path", path: cellPath(table, []), value: values }];
}

/** The members at some places of their sets, by name; `null` where one is not there. */
export function namesAt(model: Model, members: readonly MemberAt[]): string[] | null {
  const names = members.map(({ set, index }) => valueAt(model, ["sets", set, index]));
  return names.every((name) => typeof name === "string") ? (names as string[]) : null;
}

/** Where the members `names` of a table stand in their sets. */
export function placesOf(model: Model, table: PlanTable, names: readonly string[]): MemberAt[] {
  return names.map((name, at) => {
    const set = table.holders[at] ?? "";
    const list = own(model.sets, set);
    return { set, index: Array.isArray(list) ? list.indexOf(name) : -1 };
  });
}

/** Why the member at `index` of `set` cannot be named `name`: another has it. */
export function nameTaken(model: Model, set: string, index: number, name: string): string | null {
  const list = own(model.sets, set);
  if (!Array.isArray(list) || !list.some((one, at) => one === name && at !== index)) return null;
  return `Another member of ${set} is called ${name}.`;
}

/** A name typed for a member of a set, as the model takes one: "New York" is `new_york`. */
export function memberName(typed: string, set: string): string {
  return identifier(typed.trim(), [], singular(set));
}

/** Adds `count` members at the end, named after the set: `customer_1`. */
export function addMembers(model: Model, set: string, names?: readonly string[]): Edit[] | null {
  const list = own(model.sets, set);
  if (!Array.isArray(list)) return null;
  const added = names ?? [identifier(`${singular(set)}_${list.length + 1}`, texts(list), set)];
  return added.map((value) => ({
    edit: "set_path",
    path: pointer(["sets", set, "-"]),
    value,
  }));
}

const texts = (list: readonly unknown[]): string[] =>
  list.filter((name): name is string => typeof name === "string");

/** The field of the one row that a write added at the end of a list or of a set, to type its name
 * in; `null` where it added none, or more. */
export function grownBy(before: Model, after: Model): string | null {
  const size = (list: unknown) => (Array.isArray(list) ? list.length : 0);
  const paths = ["variables", "constraints"].flatMap((key) =>
    size(after[key]) === size(before[key]) + 1 ? [`/${key}/${size(before[key])}/id`] : [],
  );
  for (const { id } of planSets(after)) {
    const was = size(own(before.sets, id));
    if (size(own(after.sets, id)) === was + 1) paths.push(pointer(["sets", id, was]));
  }
  return paths.length === 1 ? (paths[0] ?? null) : null;
}

/** What becomes of the members of `set` when `names` gives those at some places another name:
 * the old names that one member has, before and after. */
function renamedMembers(
  list: readonly unknown[],
  names: ReadonlyMap<number, string>,
): Map<string, string> {
  const after = list.map((name, at) => names.get(at) ?? name);
  const count = (all: readonly unknown[]) => {
    const found = new Map<unknown, number>();
    for (const name of all) found.set(name, (found.get(name) ?? 0) + 1);
    return found;
  };
  const [was, is] = [count(list), count(after)];
  const to = new Map<string, string>();
  for (const [at, name] of names) {
    const old = list[at];
    if (typeof old !== "string" || old === name) continue;
    if (was.get(old) === 1 && is.get(name) === 1) to.set(old, name);
  }
  return to;
}

/** Gives the members of `set` at some places other names, everywhere in the plan. */
export function renameMembers(
  model: Model,
  set: string,
  names: ReadonlyMap<number, string>,
): Edit[] {
  const list = own(model.sets, set);
  if (!Array.isArray(list)) return [];
  const edits: Edit[] = [];
  for (const [at, name] of names) {
    if (typeof list[at] !== "string" || list[at] === name) continue;
    edits.push({ edit: "set_path", path: pointer(["sets", set, at]), value: name });
  }
  const to = renamedMembers(list, names);
  return [...edits, ...usesEdits(model, set, (name) => to.get(name) ?? name)];
}

/** Takes the member at `at` out of `set`, with its numbers and its coefficients. */
export function removeMember(model: Model, set: string, at: number): Edit[] | null {
  const list = own(model.sets, set);
  if (!Array.isArray(list) || at < 0 || at >= list.length) return null;
  const name = list[at];
  const edits: Edit[] = [{ edit: "remove_path", path: pointer(["sets", set, at]) }];
  // What another member of the same name uses stays.
  if (typeof name !== "string" || list.filter((one) => one === name).length > 1) return edits;
  return [...edits, ...usesEdits(model, set, (one) => (one === name ? null : one))];
}

/** A member's name after a change, or `null` for one that goes. */
type Rename = (name: string) => string | null;

/** The edits that make every use of a member of `set` follow `rename`: the keys of the tables,
 * the coefficients of one member's decision, and the expressions that name one. */
function usesEdits(model: Model, set: string, rename: Rename): Edit[] {
  const isOver = (id: string) => holderOf(model, id) === set;
  const edits: Edit[] = [];
  for (const { id, over } of planTables(model)) {
    if (!over.some(isOver)) continue;
    const held = own(own(model.tables, id), VALUES);
    const value = renamedLevel(held, over.map(isOver), rename);
    if (!sameValue(held, value)) edits.push({ edit: "set_path", path: cellPath(id, []), value });
  }
  const over = new Map<string, boolean[]>();
  for (const { item } of variablesOf(model)) {
    const sets = setsOf(item, "over");
    if (typeof item.id === "string" && !over.has(item.id) && sets.some(isOver))
      over.set(item.id, sets.map(isOver));
  }
  const named = (text: string) => renamedDecision(text, over, rename);
  for (const { path, holder } of holders(model)) {
    const linear = own(holder, "linear");
    if (isPlain(linear)) {
      const value = renamedKeys(linear, named);
      if (!sameValue(linear, value))
        edits.push({ edit: "set_path", path: `${path}/linear`, value });
    }
    if (hasOwn(holder, "expression")) {
      const before = own(holder, "expression");
      const value = renamedNode(before, (text) => named(text) ?? text);
      if (!sameValue(before, value))
        edits.push({ edit: "set_path", path: `${path}/expression`, value });
    }
  }
  return edits;
}

/** What has coefficients: the goal, the limits, and the goals weighed against the first. */
function holders(model: Model): { path: string; holder: unknown }[] {
  const goals = own(own(model, "trade_off"), "objectives");
  return [
    { path: "/objective", holder: model.objective },
    ...constraintsOf(model).map(({ index, item }) => ({
      path: `/constraints/${index}`,
      holder: item,
    })),
    ...(Array.isArray(goals) ? goals : []).map((holder, at) => ({
      path: `/trade_off/objectives/${at}`,
      holder,
    })),
  ];
}

/** `held` with its keys renamed, in their places; a key that another becomes goes. */
function renamedKeys(held: Plain, rename: Rename): Plain {
  const made: Plain = {};
  const became = new Set(
    Object.keys(held).flatMap((key) => {
      const name = rename(key);
      return name === null || name === key ? [] : [name];
    }),
  );
  for (const [key, value] of Object.entries(held)) {
    const name = rename(key);
    if (name === null || (name === key && became.has(key))) continue;
    setOwn(made, name, value);
  }
  return made;
}

/** One level of a table's values: `levels` says which are keyed by the set. */
function renamedLevel(held: unknown, levels: readonly boolean[], rename: Rename): unknown {
  const [isKeyed, ...below] = levels;
  if (isKeyed === undefined || !isPlain(held)) return held;
  const level = isKeyed ? renamedKeys(held, rename) : held;
  if (!below.includes(true)) return level;
  const made: Plain = {};
  for (const [key, value] of Object.entries(level)) {
    setOwn(made, key, renamedLevel(value, below, rename));
  }
  return made;
}

const EXPANDED = /^([^[\]]+)\[([^[\]]*)\]$/;

/** `ship[north,park]` with its members renamed; any other text as it is. */
function renamedDecision(
  text: string,
  over: ReadonlyMap<string, readonly boolean[]>,
  rename: Rename,
): string | null {
  const [, id = "", inside = ""] = EXPANDED.exec(text) ?? [];
  const places = over.get(id);
  const members = inside.split(",");
  if (places === undefined || members.length !== places.length) return text;
  const names = members.map((name, at) => (places[at] ? rename(name) : name));
  return names.includes(null) ? null : `${id}[${names.join(",")}]`;
}

/** An expression with each decision that it names renamed. The file's depth is limited. */
function renamedNode(node: unknown, rename: (text: string) => string): unknown {
  if (Array.isArray(node)) return node.map((item) => renamedNode(item, rename));
  if (!isPlain(node)) return node;
  const made: Plain = {};
  for (const [key, value] of Object.entries(node)) {
    const isName = key === "variable" && typeof value === "string";
    setOwn(made, key, isName ? rename(value) : renamedNode(value, rename));
  }
  return made;
}

/** The tables that a decision over `over` may take a bound from: those over its sets alone. */
export function boundTables(model: Model, over: readonly string[]): string[] {
  return planTables(model)
    .filter(
      (table) =>
        table.axes !== null &&
        table.over.every((set, at) => over.includes(set) && table.over.indexOf(set) === at),
    )
    .map(({ id }) => id);
}

/** Makes a bound the table `table`, or, for `null`, no table: it then holds nothing. */
export function boundTableEdits(model: Model, path: string, table: string | null): Edit[] | null {
  const held = valueAt(model, segmentsOf(path));
  if (tableOf(held) === table) return null;
  return table === null
    ? [{ edit: "remove_path", path }]
    : [{ edit: "set_path", path, value: { $table: table } }];
}
