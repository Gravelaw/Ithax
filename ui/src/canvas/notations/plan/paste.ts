/**
 * A block of spreadsheet cells pasted into a table of the plan (spec 3 "Canvas behaviour",
 * Optimization models; issue 822): what the clipboard holds, and the one batch of edits that
 * fills the cells from the focused one on, right and down. Rows past the last are added.
 */
import type { Edit, LinearConstraint, Model, Variable } from "../../../api/types";
import { plural } from "../../../components/counts";
import { readNumber } from "../../model";
import { sameValue } from "../../review";
import {
  addDecision,
  addLimit,
  constraintsOf,
  linearOf,
  renameDecisions,
  setsOf,
  tableOf,
  text,
  variablesOf,
} from "./plan";

/** The rows of cells in `clipboard`, or `null` when it is one cell, which its box takes. */
export function cellsOf(clipboard: string): string[][] | null {
  const lines = clipboard.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n");
  const rows = lines.map((line) => line.split("\t").map((cell) => cell.trim()));
  if (rows.length === 1 && rows[0]?.length === 1) return null;
  // Rows of unequal length are filled up, as the spreadsheet showed them.
  const width = Math.max(...rows.map((row) => row.length));
  return rows.map((row) => [...row, ...Array<string>(width - row.length).fill("")]);
}

/** `1,234.50` and `1,234,567` in the plain digits the model takes. `1,234` alone stays: it may
 * as well be a decimal comma, and the plan then says beside the cell that it is no number. */
const GROUPED = /^[+-]?\d{1,3}(?:(?:,\d{3})+\.\d+|(?:,\d{3}){2,})$/;

function numberOf(cell: string): unknown {
  return readNumber(GROUPED.test(cell) ? cell.replace(/,/g, "") : cell);
}

const OPS: ReadonlyMap<string, string> = new Map([
  ["≤", "<="],
  ["at most", "<="],
  ["≥", ">="],
  ["at least", ">="],
  ["=", "=="],
  ["exactly", "=="],
]);

/** What a paste does: its edits and the name of its undo step, or why it does nothing. */
export type Paste = { label: string; edits: Edit[] } | { refused: string };

const list = (parts: string[]): string =>
  parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;

/** The refusal of a block wider than the table is from the focused cell on. */
function tooWide(width: number, left: string[]): Paste {
  const room = left.length === 1 ? "1 column fits" : `${left.length} columns fit`;
  return {
    refused: `Nothing was pasted: the block is ${plural(width, "column")} wide, and only ${room} from this cell on (${list(left)}).`,
  };
}

/** Pastes `cells` with their top left at `path`, the field that has the focus. */
export function pasteEdits(model: Model, path: string, cells: string[][]): Paste | null {
  const [, list, ...rest] = path.split("/");
  if (list === "objective" && rest[0] === "linear") return pasteGoal(model, path, cells);
  const row = Number(rest[0]);
  if (list === "variables") return pasteDecisions(model, row, rest.slice(1), cells);
  if (list === "constraints") return pasteLimits(model, row, rest.slice(1), cells);
  return null;
}

/** The decisions that have a coefficient of their own, in the order of the columns. */
function columnsOf(model: Model): string[] {
  return variablesOf(model)
    .filter(({ item }) => setsOf(item, "over").length === 0)
    .map(({ item }) => text(item.id));
}

const unescaped = (part = ""): string => part.replace(/~1/g, "/").replace(/~0/g, "~");

/** `linear` with the cells of `names` in place; an empty cell takes its coefficient out. */
function filled(linear: Record<string, unknown>, names: string[], cells: string[]) {
  const made = new Map(Object.entries(linear));
  names.forEach((name, at) => {
    const cell = cells[at];
    if (cell === undefined) return;
    if (cell === "") made.delete(name);
    else made.set(name, numberOf(cell));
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
  const linear = filled(before, left, across);
  return {
    label: `paste ${plural(across.length, "cell")} into the goal`,
    edits: sameValue(before, linear)
      ? []
      : [{ edit: "set_path", path: "/objective/linear", value: linear }],
  };
}

/** The first `count` edits that `add` makes one after the other, for rows past the last, with
 * the entries they add. */
function added<T>(
  model: Model,
  key: "variables" | "constraints",
  count: number,
  add: (model: Model) => Edit[],
): { model: Model; items: T[] } {
  let grown = model;
  const items: T[] = [];
  for (let n = 0; n < count; n += 1) {
    const [edit] = add(grown);
    const value = edit?.edit === "set_path" ? edit.value : undefined;
    const item = (Array.isArray(value) ? value[0] : value) as T;
    items.push(item);
    grown = { ...grown, [key]: [...(Array.isArray(grown[key]) ? grown[key] : []), item] };
  }
  return { model: grown, items };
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
  const had = Array.isArray(model.variables) ? model.variables.length : 0;
  const grown = added<Variable>(
    model,
    "variables",
    Math.max(0, row + cells.length - had),
    addDecision,
  );
  const names = new Map<number, string>();
  const edits: Edit[] = [];
  const fresh = grown.items.map((item) => ({ ...item }) as Record<string, unknown>);
  const rows = new Map(variablesOf(grown.model).map(({ index, item }) => [index, item]));
  cells.forEach((line, down) => {
    const index = row + down;
    const item = rows.get(index);
    if (item === undefined) return;
    const target = fresh[index - had];
    line.forEach((cell, along) => {
      const key = DECISION_FIELDS[from + along] ?? "id";
      const isBound = key === "lower" || key === "upper";
      // A name or a kind cannot be left out, so an empty cell leaves it as it is.
      if (cell === "" && !isBound) return;
      const value = isBound ? numberOf(cell) : key === "type" ? wordOf(cell) : cell;
      if (target !== undefined) {
        if (cell === "") delete target[key];
        else target[key] = value;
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
  return {
    label: `paste ${plural(cells.length * width, "cell")} into the decisions`,
    edits: [...renameDecisions(model, names), ...edits, ...appended(model, "variables", fresh)],
  };
}

/** A choice's word without what the table adds to it: "Binary (yes or no)", "at most (≤)". */
function wordOf(cell: string): string {
  return cell.toLowerCase().replace(/\s*\(.*\)$/, "");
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
  const had = Array.isArray(model.constraints) ? model.constraints.length : 0;
  const grown = added<LinearConstraint>(
    model,
    "constraints",
    Math.max(0, row + cells.length - had),
    addLimit,
  );
  const rows = new Map(constraintsOf(grown.model).map(({ index, item }) => [index, item]));
  const edits: Edit[] = [];
  const fresh: unknown[] = [];
  for (const [down, line] of cells.entries()) {
    const index = row + down;
    const item = rows.get(index);
    if (item === undefined) continue;
    const cellAt = (column: number) => line[column - from];
    const changed: Record<string, unknown> = {};
    const id = cellAt(0);
    if (id) changed.id = id;
    const before = linearOf(item);
    const linear = filled(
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
          refused: `Nothing was pasted: the limit of ${text(item.id)} is a table, which this view does not change.`,
        };
      }
      changed.rhs = numberOf(rhs);
    }
    if (index >= had) {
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
