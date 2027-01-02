/**
 * A block of spreadsheet cells pasted into a table of the plan (spec 3 "Canvas behaviour",
 * Optimization models; issue 822): what the clipboard holds, and the one batch of edits that
 * fills the cells from the focused one on, right and down. Rows past the last are added.
 */
import type { Edit, LinearConstraint, Model, Variable } from "../../../api/types";
import { counted, joined, plural } from "../../../components/counts";
import { nextName } from "../../../experiment/experiment";
import { readNumber } from "../../model";
import { own } from "../../own";
import { sameValue } from "../../review";
import {
  addMembers,
  cellValue,
  layoutOf,
  memberName,
  planTable,
  renameMembers,
  rowAt,
  rowCount,
  rowOf,
  segmentsOf,
  setCells,
} from "./data";
import { readAmount, tableOf } from "./numbers";
import {
  constraintsOf,
  followers,
  linearOf,
  newDecisions,
  newLimits,
  renameDecisions,
  setsOf,
  text,
  variablesOf,
} from "./plan";
import { planScenarios, scenarioParameters } from "./scenarios";

/** The rows of cells in `clipboard`, or `null` when it is one cell, which its box takes. */
export function cellsOf(clipboard: string): string[][] | null {
  const lines = clipboard.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n");
  const rows = lines.map((line) => line.split("\t").map((cell) => cell.trim()));
  if (rows.length === 1 && rows[0]?.length === 1) return null;
  if (tooLarge(rows)) return rows;
  // Rows of unequal length are filled up, as the spreadsheet showed them.
  const width = widthOf(rows);
  return rows.map((row) => [...row, ...Array<string>(width - row.length).fill("")]);
}

/** `1,234.50` and `1,234,567` in the plain digits the model takes. `1,234` alone stays: it may
 * as well be a decimal comma, and the plan then says beside the cell that it is no number. */
const GROUPED = /^[+-]?\d{1,3}(?:(?:,\d{3})+\.\d+|(?:,\d{3}){2,})$/;

const plainDigits = (cell: string) => (GROUPED.test(cell) ? cell.replace(/,/g, "") : cell);

function numberOf(model: Model, cell: string, tables = false): unknown {
  return readAmount(model, plainDigits(cell), tables);
}

const OPS: ReadonlyMap<string, string> = new Map([
  ["≤", "<="],
  ["at most", "<="],
  ["≥", ">="],
  ["at least", ">="],
  ["=", "=="],
  ["exactly", "=="],
]);

const isOp = (cell: string) => OPS.has(wordOf(cell)) || [...OPS.values()].includes(cell);

/** The largest block taken: a longer one is a copied column or sheet more often than a plan,
 * and would hold the window for seconds. */
const MOST_ROWS = 1_000;
const MOST_CELLS = 50_000;

const widthOf = (rows: string[][]) => rows.reduce((most, row) => Math.max(most, row.length), 0);

const tooLarge = (rows: string[][]) =>
  rows.length > MOST_ROWS || rows.length * widthOf(rows) > MOST_CELLS;

/** What a paste does: its edits and the name of its undo step, or why it does nothing. */
export type Paste = { label: string; edits: Edit[] } | { refused: string };

/** The refusal of a block wider than the table is from the focused cell on. */
function tooWide(width: number, left: string[]): Paste {
  const room = left.length === 1 ? "1 column fits" : `${counted(left.length)} columns fit`;
  const names = left.length > 6 ? [...left.slice(0, 5), `${counted(left.length - 5)} more`] : left;
  return {
    refused: `Nothing was pasted: the block is ${plural(width, "column")} wide, and only ${room} from this cell on (${joined(names)}).`,
  };
}

/** Pastes `cells` with their top left at `path`, the field that has the focus. */
export function pasteEdits(model: Model, path: string, cells: string[][]): Paste | null {
  const [, list, ...rest] = path.split("/");
  if (tooLarge(cells)) {
    const size = cells.length * widthOf(cells);
    return {
      refused: `Nothing was pasted: the block has ${plural(cells.length, "row")} and ${plural(size, "cell")}, and one paste takes at most ${counted(MOST_ROWS)} rows and ${counted(MOST_CELLS)} cells. Paste it in parts.`,
    };
  }
  if (list === "objective" && rest[0] === "linear") return pasteGoal(model, path, cells);
  const row = Number(rest[0]);
  if (list === "variables") return pasteDecisions(model, row, rest.slice(1), cells);
  if (list === "constraints") return pasteLimits(model, row, rest.slice(1), cells);
  if (list === "sets") return pasteMembers(model, segmentsOf(path), cells);
  if (list === "tables") return pasteNumbers(model, segmentsOf(path), cells);
  if (list === "scenarios") return pasteScenarios(model, segmentsOf(path), cells);
  if (list === "parameters") {
    return { refused: "Nothing was pasted: the parameters take one cell at a time." };
  }
  return null;
}

/** A table that shows only what was looked for: the cells under the one with the focus are not
 * those that a block would fill. */
export const filteredPaste = (table = ""): Paste => ({
  refused: `Nothing was pasted: only some members of ${table} are shown. Empty the Find boxes, then paste.`,
});

/** Fills a table from the cell at `names` on, right and down, past the page that is drawn. An
 * empty cell takes the number there out, to fill in again. */
function pasteNumbers(
  model: Model,
  [, id = "", , ...names]: string[],
  cells: string[][],
): Paste | null {
  const { axes } = planTable(model, id);
  if (axes === null) return null;
  const layout = layoutOf(axes);
  const { across } = layout;
  const row = rowOf(layout, names);
  const column = across === null ? 0 : across.indexOf(names.at(-1) ?? "");
  if (row < 0 || column < 0) return null;
  // A table over one set is one column here, and may be one row in the spreadsheet.
  const [line = []] = cells;
  const block = across === null && cells.length === 1 ? line.map((cell) => [cell]) : cells;
  const left = across === null ? ["its numbers"] : across.slice(column);
  if (widthOf(block) > left.length) return tooWide(widthOf(block), left);
  const room = rowCount(layout) - row;
  if (block.length > room) {
    return {
      refused: `Nothing was pasted: the block has ${plural(block.length, "row")}, and ${id} has only ${counted(room)} from this cell on. Add the members first.`,
    };
  }
  const changes = block.flatMap((values, down) =>
    values.flatMap((cell, along) => {
      const at = rowAt(layout, row + down);
      if (across !== null) at.push(across[column + along] ?? "");
      const value = cell === "" ? undefined : numberOf(model, cell);
      return sameValue(cellValue(model, id, at), value) || (value === undefined && !at.length)
        ? []
        : [{ names: at, value }];
    }),
  );
  return {
    label: `paste ${plural(block.length * widthOf(block), "cell")} into ${id}`,
    edits: setCells(model, id, changes),
  };
}

/** Names the members of a set from the one at `index` on, and adds those past the last. A name
 * that is a member's already stays at its place, with its numbers. */
function pasteMembers(
  model: Model,
  [, id = "", index = ""]: string[],
  cells: string[][],
): Paste | null {
  const list = own(model.sets, id);
  // With the focus on a button of the set there is no name to begin at, but in an empty set.
  if (!Array.isArray(list) || (index === "" && list.length > 0)) return null;
  const [line = []] = cells;
  if (cells.length > 1 && line.length > 1) {
    return { refused: "Nothing was pasted: a set takes one column or one row of names." };
  }
  const typed = cells.length === 1 ? line : cells.map(([cell = ""]) => cell);
  const renamed = new Map<number, string>();
  const added: string[] = [];
  typed.forEach((cell, down) => {
    if (cell === "") return;
    const at = Number(index) + down;
    if (at < list.length) renamed.set(at, memberName(cell, id));
    else added.push(memberName(cell, id));
  });
  const after = [...list.map((name, at) => renamed.get(at) ?? name), ...added];
  const pasted = new Set<unknown>([...renamed.values(), ...added]);
  const twice = after.find((name, at) => pasted.has(name) && after.indexOf(name) !== at);
  if (twice !== undefined) {
    return { refused: `Nothing was pasted: ${id} would have two members called ${twice}.` };
  }
  // By its place it would take another member's numbers, and leave its own to the next.
  const moved =
    [...renamed].find(([at, name]) => list[at] !== name && list.includes(name))?.[1] ??
    added.find((name) => list.includes(name));
  if (moved !== undefined) {
    return {
      refused: `Nothing was pasted: ${moved} is already a member of ${id}, and would take the numbers of another. Keep the names in the order shown, with new ones at the end.`,
    };
  }
  return {
    label: `paste ${plural(typed.length, "name")} into ${id}`,
    edits: [...renameMembers(model, id, renamed), ...(addMembers(model, id, added) ?? [])],
  };
}

/** The decisions that have a coefficient of their own, in the order of the columns. */
function columnsOf(model: Model): string[] {
  return variablesOf(model)
    .filter(({ item }) => setsOf(item, "over").length === 0)
    .map(({ item }) => text(item.id));
}

const unescaped = (part = ""): string => part.replace(/~1/g, "/").replace(/~0/g, "~");

/** `linear` with the cells of `names` in place; an empty cell takes its coefficient out. */
function filled(model: Model, linear: Record<string, unknown>, names: string[], cells: string[]) {
  const made = new Map(Object.entries(linear));
  names.forEach((name, at) => {
    const cell = cells[at];
    if (cell === undefined) return;
    if (cell === "") made.delete(name);
    else made.set(name, numberOf(model, cell));
  });
  return Object.fromEntries(made);
}

/** The goal's coefficients stand in one line, so a column of cells fills them as a row does. */
function pasteGoal(model: Model, path: string, cells: string[][]): Paste | null {
  const across = cells.length === 1 ? (cells[0] ?? []) : cells.map((row) => row[0] ?? "");
  if (cells.length > 1 && (cells[0]?.length ?? 0) > 1) {
    return {
      refused:
        "Nothing was pasted: the goal takes one row or one column of numbers, one for each decision.",
    };
  }
  const names = columnsOf(model);
  const start = names.indexOf(unescaped(path.split("/")[3]));
  if (start < 0) return null;
  const left = names.slice(start);
  if (across.length > left.length) return tooWide(across.length, left);
  const before = linearOf(model.objective);
  const linear = filled(model, before, left, across);
  return {
    label: `paste ${plural(across.length, "cell")} into the goal`,
    edits: sameValue(before, linear)
      ? []
      : [{ edit: "set_path", path: "/objective/linear", value: linear }],
  };
}

/** A row of a list: its place there, or `null` for one that the paste adds. */
interface Row<T> {
  index: number | null;
  item: T;
}

/** The `count` rows that a block fills: those drawn from place `from` on, then new ones, which
 * start as `fresh` makes them. An entry that is no object is not drawn, so no cells fall on it. */
function rowsFor<T>(
  drawn: { index: number; item: T }[],
  from: number,
  count: number,
  fresh: (past: number) => T,
): Row<T>[] {
  const there: Row<T>[] = drawn.filter(({ index }) => index >= from).slice(0, count);
  const more = Array.from({ length: count - there.length }, (_, past) => past);
  return [...there, ...more.map((past) => ({ index: null, item: fresh(past) }))];
}

/** The edits that add `items`, already filled in, at the end of a list. */
function appended(model: Model, key: "variables" | "constraints", items: unknown[]): Edit[] {
  if (items.length === 0) return [];
  if (!Array.isArray(model[key])) return [{ edit: "set_path", path: `/${key}`, value: items }];
  return items.map((value) => ({ edit: "set_path", path: `/${key}/-`, value }));
}

const DECISION_FIELDS = ["id", "type", "lower", "upper"] as const;
const DECISION_WORDS = ["name", "kind", "lower bound", "upper bound"];

function pasteDecisions(model: Model, row: number, field: string[], cells: string[][]): Paste {
  const from = Math.max(0, DECISION_FIELDS.indexOf(field[0] as "id"));
  const width = cells[0]?.length ?? 0;
  if (from + width > DECISION_FIELDS.length) return tooWide(width, DECISION_WORDS.slice(from));
  const rows = rowsFor<Variable>(variablesOf(model), row, cells.length, newDecisions(model));
  const names = new Map<number, string>();
  const edits: Edit[] = [];
  const fresh: Record<string, unknown>[] = [];
  rows.forEach(({ index, item }, down) => {
    const target = index === null ? ({ ...item } as Record<string, unknown>) : undefined;
    if (target !== undefined) fresh.push(target);
    cells[down]?.forEach((cell, along) => {
      const key = DECISION_FIELDS[from + along] ?? "id";
      const isBound = key === "lower" || key === "upper";
      // A name or a kind cannot be left out, so an empty cell leaves it as it is.
      if (cell === "" && !isBound) return;
      const value = isBound ? numberOf(model, cell, true) : key === "type" ? wordOf(cell) : cell;
      if (target !== undefined) {
        if (cell === "") delete target[key];
        else target[key] = value;
      } else if (index === null) {
        return;
      } else if (key === "id") {
        names.set(index, cell);
      } else if (cell === "") {
        if (item[key] !== undefined)
          edits.push({ edit: "remove_path", path: `/variables/${index}/${key}` });
      } else if (!sameValue(item[key], value)) {
        edits.push({ edit: "set_path", path: `/variables/${index}/${key}`, value });
      }
    });
  });
  const twice = from === 0 ? nameTwice(model, names, fresh) : null;
  if (twice !== null) {
    return {
      refused: `Nothing was pasted: two decisions would have the name ${twice}, and their numbers in the goal and the limits could not be told apart.`,
    };
  }
  for (const [old, name] of followers(model, names).held) {
    return {
      refused: `Nothing was pasted: the numbers of ${old} could not follow it to the name ${name}, which has numbers of its own in the goal or the limits.`,
    };
  }
  return {
    label: `paste ${plural(cells.length * width, "cell")} into the decisions`,
    edits: [...renameDecisions(model, names), ...edits, ...appended(model, "variables", fresh)],
  };
}

/** Fills the scenarios from the cell at `path` on, right and down; rows past the last are added.
 * An empty cell leaves the parameter as written, and a name as it is. */
function pasteScenarios(
  model: Model,
  [, place = "", field = "id", name = ""]: string[],
  cells: string[][],
): Paste | null {
  const columns = scenarioParameters(model);
  const from = field === "set" ? 1 + columns.indexOf(name) : 0;
  const width = widthOf(cells);
  if (place === "" || (field === "set" && from === 0)) return null;
  if (from + width > columns.length + 1) return tooWide(width, ["name", ...columns].slice(from));
  const drawn = planScenarios(model);
  const names = new Map(drawn.map(({ index, id }) => [index, id]));
  const edits: Edit[] = [];
  cells.forEach((line, down) => {
    const row = drawn.filter(({ index }) => index >= Number(place))[down];
    const id = (from === 0 && line[0]) || (row?.id ?? nextName([...names.values()], "scenario"));
    const made = new Map(Object.entries(row?.set ?? {}));
    line.forEach((cell, along) => {
      const column = columns[from + along - 1];
      if (column === undefined) return;
      if (cell === "") made.delete(column);
      else made.set(column, readNumber(plainDigits(cell)));
    });
    const set = Object.fromEntries(made);
    if (row === undefined) {
      // Past every place of the list, where the new ones go in turn.
      names.set(Number.MAX_SAFE_INTEGER - cells.length + down, id);
      edits.push({ edit: "set_path", path: "/scenarios/-", value: { id, set } });
      return;
    }
    names.set(row.index, id);
    const base = `/scenarios/${row.index}`;
    if (id !== row.id) edits.push({ edit: "set_path", path: `${base}/id`, value: id });
    if (!sameValue(row.set, set)) edits.push({ edit: "set_path", path: `${base}/set`, value: set });
  });
  const after = [...names.values()];
  const twice = after.find((id, at) => after.indexOf(id) !== at);
  if (from === 0 && twice !== undefined) {
    return { refused: `Nothing was pasted: two scenarios would have the name ${twice}.` };
  }
  return { label: `paste ${plural(cells.length * width, "cell")} into the scenarios`, edits };
}

/** A name that a pasted one would share with another decision, if there is one. */
function nameTwice(
  model: Model,
  names: ReadonlyMap<number, string>,
  fresh: Record<string, unknown>[],
): string | null {
  const count = new Map<string, number>();
  const after = [
    ...variablesOf(model).map(({ index, item }) => names.get(index) ?? text(item.id)),
    ...fresh.map((item) => text(item.id)),
  ];
  for (const name of after) count.set(name, (count.get(name) ?? 0) + 1);
  const pasted = [...names.values(), ...fresh.map((item) => text(item.id))];
  return pasted.find((name) => (count.get(name) ?? 0) > 1) ?? null;
}

/** A choice's word without what the table adds to it: "Binary (yes or no)", "at most (≤)". */
function wordOf(cell: string): string {
  return cell.toLowerCase().replace(/\s*\(.*\)$/, "");
}

/** The lines of a block of limits, one cell for each column of the table from `from` on. A sheet
 * often has the hours right after the uses, with no column for how a limit must hold: its numbers
 * there are the limits (issue 1139). `null` where such a column is not the last one. */
function limitLines(cells: string[][], from: number, holds: number): string[][] | null {
  const typed = cells.map((line) => line[holds - from] ?? "").filter((cell) => cell !== "");
  // One known word makes it that column; else a digit tells a limit, "1,234" or "240 h" too.
  if (from > holds || typed.some(isOp) || !typed.some((cell) => /\d/.test(cell))) return cells;
  if ((cells[0]?.length ?? 0) > holds - from + 1) return null;
  return cells.map((line) => [...line.slice(0, -1), "", line.at(-1) ?? ""]);
}

function pasteLimits(model: Model, row: number, field: string[], cells: string[][]): Paste {
  const names = columnsOf(model);
  const columns = ["id", ...names.map(() => "linear"), "op", "rhs"];
  const words = ["name", ...names, "how it must hold", "limit"];
  const from =
    field[0] === "linear"
      ? 1 + names.indexOf(unescaped(field[1]))
      : Math.max(0, columns.indexOf(field[0] ?? "id"));
  const width = cells[0]?.length ?? 0;
  if (from + width > columns.length) return tooWide(width, words.slice(from));
  const lines = limitLines(cells, from, columns.length - 2);
  if (lines === null) {
    return {
      refused:
        "Nothing was pasted: the column for how each limit must hold has numbers in it. Give it at most, at least or exactly, or leave it out.",
    };
  }
  const rows = rowsFor<LinearConstraint>(constraintsOf(model), row, cells.length, newLimits(model));
  const edits: Edit[] = [];
  const fresh: unknown[] = [];
  for (const [down, { index, item }] of rows.entries()) {
    const line = lines[down] ?? [];
    const cellAt = (column: number) => line[column - from];
    const changed: Record<string, unknown> = {};
    const id = cellAt(0);
    if (id) changed.id = id;
    const before = linearOf(item);
    const linear = filled(
      model,
      before,
      names.slice(Math.max(0, from - 1)),
      line.slice(from === 0 ? 1 : 0),
    );
    if (!sameValue(before, linear)) changed.linear = linear;
    const op = cellAt(columns.length - 2);
    if (op) changed.op = OPS.get(wordOf(op)) ?? op;
    const rhs = cellAt(columns.length - 1);
    if (rhs) {
      if (tableOf(item.rhs) !== null) {
        return {
          refused: `Nothing was pasted: the limit of ${text(item.id)} is a table. To change it, type in its own field.`,
        };
      }
      changed.rhs = numberOf(model, rhs, true);
    }
    if (index === null) {
      fresh.push({ ...item, ...changed });
      continue;
    }
    for (const [key, value] of Object.entries(changed)) {
      if (!sameValue(item[key as keyof LinearConstraint], value)) {
        edits.push({ edit: "set_path", path: `/constraints/${index}/${key}`, value });
      }
    }
  }
  return {
    label: `paste ${plural(cells.length * width, "cell")} into the limits`,
    edits: [...edits, ...appended(model, "constraints", fresh)],
  };
}
