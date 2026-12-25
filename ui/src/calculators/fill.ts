/**
 * A calculator's lists filled from the columns of a file (issue 951). Which lists there are is
 * read from the schema of its inputs, so a new calculator with a list of numbers needs no code
 * here. A list keeps the order of the rows. Nothing is left out unsaid: what is empty is
 * counted, or refused where each row is a period, since the later ones would come too soon.
 */
import type { Calculator, CalculatorSchema, FileColumn, FileColumns } from "../api/types";
import { counted } from "../components/counts";
import { type Draft, type Fields, fieldsOf, inputsOf, kindOf } from "./draft";

/** A place for columns: one list of numbers, a named one, or as many named ones as wanted. */
export interface Target {
  is: "list" | "named" | "several";
  field: string;
  title: string;
  /** The names of the two fields of a named list. */
  label: string;
  values: string;
  /** How many named lists it takes. */
  most: number;
}

/** The two fields of an object that is a list of numbers with a name, or `null`. */
function namedList(schema: CalculatorSchema): { label: string; values: string } | null {
  const fields = Object.entries(schema.properties ?? {});
  const label = fields.find(([, field]) => kindOf(field) === "text")?.[0];
  const values = fields.find(([, field]) => kindOf(field) === "numbers")?.[0];
  return fields.length === 2 && label !== undefined && values !== undefined
    ? { label, values }
    : null;
}

/** The lists of numbers a calculator takes, in the order of its form. */
export function targetsOf(schema: CalculatorSchema): Target[] {
  return Object.entries(schema.properties ?? {}).flatMap(([field, part]): Target[] => {
    const kind = kindOf(part);
    const same = { field, title: part.title ?? field, most: part.maxItems ?? 1 };
    if (kind === "numbers") return [{ is: "list", ...same, label: "", values: "" }];
    const named =
      kind === "part" ? namedList(part) : kind === "rows" ? namedList(part.items ?? {}) : null;
    return named === null ? [] : [{ is: kind === "part" ? "named" : "several", ...same, ...named }];
  });
}

/** The columns chosen for a target, by their places in the file. */
export interface Choice {
  columns: number[];
  /** The column whose words divide the one chosen into named lists. */
  by: number | null;
}

export type Choices = Readonly<Record<string, Choice>>;

export type Filled =
  | {
      is: "filled";
      fields: Fields;
      /** How many rows were taken, and how many rows (where they go together) or cells not. */
      rows: number;
      left: number;
      /** How many numbers had no word beside them to name their list, and so are in none. */
      unnamed: number;
      /** The names that had no number beside them, and so are no list. */
      missing: string[];
      /** Whether something kept came after what was left out, and so moved up. */
      moved: boolean;
      /** The titles of the lists that held something and had no column chosen. */
      emptied: string[];
      /** The titles of the worked example's other entries, taken away. */
      cleared: string[];
    }
  | { is: "problem"; message: string };

type Named = { name: string; values: number[] };

const EMPTY: Draft = { is: "text", text: "" };

/** The numbers of a column in `rows`, without the empty cells. */
function numbers(column: FileColumn, rows: readonly number[]): number[] {
  return rows.flatMap((row) => {
    const cell = column.values[row];
    return typeof cell === "number" ? [cell] : [];
  });
}

/** The name that a cell gives a list, as the form sends it; `null` for none. */
const nameIn = (cell: unknown) => (cell == null ? "" : String(cell)).trim() || null;

/** The lists that the words of `by` divide `column` into, in the order they first come. */
function divided(column: FileColumn, by: FileColumn, rows: readonly number[]): Named[] {
  const lists = new Map<string, number[]>();
  for (const row of rows) {
    const [cell, name] = [column.values[row], nameIn(by.values[row])];
    if (typeof cell !== "number" || name === null) continue;
    const list = lists.get(name) ?? [];
    list.push(cell);
    lists.set(name, list);
  }
  return [...lists].map(([name, values]) => ({ name, values }));
}

/**
 * Whether the words or numbers of a column can name groups. A number with decimals cannot, also
 * among words: 1.10 and 1.1 would be one group, though a file may mean two; nor one too long to
 * be held whole.
 */
export function names(column: FileColumn): boolean {
  const told = (cell: unknown) => typeof cell !== "number" || Number.isSafeInteger(cell);
  return column.type !== "empty" && !column.cut && column.values.every(told);
}

/** The form without the entries beside its lists that are still the worked example's. */
function withoutExample(
  { inputs, example }: Calculator,
  fields: Fields,
  targets: readonly Target[],
): { start: Fields; cleared: string[] } {
  const [now, was] = [inputsOf(inputs, fields), inputsOf(inputs, fieldsOf(inputs, example))];
  const empty = fieldsOf(inputs, {});
  const start = { ...fields };
  const cleared: string[] = [];
  for (const [name, field] of Object.entries(inputs.properties ?? {})) {
    const listed = targets.some((target) => target.field === name);
    if (listed || was[name] === undefined || empty[name] === undefined) continue;
    if (JSON.stringify(now[name]) !== JSON.stringify(was[name])) continue;
    start[name] = empty[name];
    cleared.push(field.title ?? name);
  }
  return { start, cleared };
}

/** The numbers of the file's records, and of the row they may start on. */
type Rows = Pick<FileColumns, "first" | "rows">;

/** Whether there is a number or a word anywhere in an entry; a row added and left blank has none. */
function holds(entry: unknown): boolean {
  if (typeof entry === "string") return entry.trim() !== "";
  if (typeof entry === "object" && entry !== null) return Object.values(entry).some(holds);
  return entry != null;
}

/** Which row of the file a column has no number in before its last, or `null`. */
function gap(column: FileColumn, { first, rows }: Rows): number | null {
  const last = column.values.findLastIndex((cell) => cell !== null);
  let next = first;
  for (let at = 0; at <= last; at += 1) {
    if (rows[at] !== next || column.values[at] === null) return next;
    next += 1;
  }
  return null;
}

/** How many rows the file has as far as the record `at`, the empty ones among them. */
const rowsTo = ({ first, rows }: Rows, at: number) => (rows[at] ?? first - 1) - first + 1;

/**
 * The form's `fields` with its lists filled from the columns chosen. A list with none is
 * emptied, and so is what is still the worked example's beside the lists: both belong to other
 * data.
 */
export function filled(
  calculator: Calculator,
  fields: Fields,
  file: Pick<FileColumns, "first" | "rows" | "columns">,
  choices: Choices,
): Filled {
  const { columns } = file;
  const targets = targetsOf(calculator.inputs);
  const chosen = (target: Target): FileColumn[] =>
    (choices[target.field]?.columns ?? []).flatMap((at) => columns[at] ?? []);
  const used = targets.flatMap(chosen);
  if (used.length === 0) return { is: "problem", message: "Choose at least one column." };
  if (calculator.rows === "periods") {
    for (const column of used) {
      const row = gap(column, file);
      if (row === null) continue;
      const message = `Row ${counted(row)} of the file has no number in ‘${column.name}’, and each row is a period: write 0 there if that is meant, and choose the file again.`;
      return { is: "problem", message };
    }
  }
  const together = calculator.rows === "together";
  const all = [...file.rows.keys()];
  const kept = together
    ? all.filter((row) => used.every((column) => column.values[row] != null))
    : all;
  const { start, cleared } = withoutExample(calculator, fields, targets);
  const every = rowsTo(file, all.length - 1);
  let missed = 0;
  let unnamed = 0;
  const missing: string[] = [];
  const emptied: string[] = [];
  const held = inputsOf(calculator.inputs, fields);
  let moved = false;
  for (const target of targets) {
    const own = chosen(target);
    const by = columns[choices[target.field]?.by ?? -1];
    const first = own[0];
    if (first === undefined && holds(held[target.field])) emptied.push(target.title);
    const lists: Named[] =
      by !== undefined && first !== undefined
        ? divided(first, by, kept)
        : own.map((column) => ({ name: column.name, values: numbers(column, kept) }));
    if (target.is === "several" && lists.length > target.most) {
      const from = by === undefined ? "You chose" : `The column ‘${by.name}’ gives`;
      const message = `${from} ${counted(lists.length)} lists, and ${target.title} takes at most ${counted(target.most)}.`;
      return { is: "problem", message };
    }
    if (own.length > 0 && lists.every(({ values }) => values.length === 0)) {
      const message =
        by === undefined
          ? "No row of the file has a number in every column you chose, so the form was left as it was."
          : `No number of ‘${first?.name}’ has a name beside it in ‘${by.name}’, so the form was left as it was.`;
      return { is: "problem", message };
    }
    const taken = lists.reduce((sum, list) => sum + list.values.length, 0);
    const nameless = kept.filter((row) => by !== undefined && nameIn(by.values[row]) === null);
    const lost = first === undefined ? 0 : numbers(first, nameless).length;
    unnamed += lost;
    if (by !== undefined) {
      const told = new Set(kept.flatMap((row) => nameIn(by.values[row]) ?? []));
      missing.push(...[...told].filter((name) => !lists.some((list) => list.name === name)));
    }
    missed += own.length * every - taken - lost;
    for (const column of own) {
      const has = (row: number) =>
        column.values[row] != null && (by === undefined || nameIn(by.values[row]) !== null);
      const cells = kept.filter(has);
      moved ||= rowsTo(file, cells.at(-1) ?? -1) > cells.length;
    }
    start[target.field] = draftFor(calculator.inputs, target, lists);
  }
  const left = together ? every - kept.length : missed;
  const rows = kept.length - unnamed;
  return { is: "filled", fields: start, rows, left, unnamed, missing, moved, emptied, cleared };
}

/** A target's field holding `lists`. */
function draftFor(schema: CalculatorSchema, target: Target, lists: readonly Named[]): Draft {
  if (target.is === "list") {
    return lists[0] === undefined ? EMPTY : { is: "text", text: lists[0].values.join("\n") };
  }
  const values = lists.map((list) => ({ [target.label]: list.name, [target.values]: list.values }));
  const value = target.is === "named" ? (values[0] ?? {}) : values;
  return fieldsOf(schema, { [target.field]: value })[target.field] ?? EMPTY;
}
