/**
 * What the user has typed into a calculator, and the inputs it sends (issue 783).
 *
 * The form is drawn from the JSON Schema of the calculator's inputs (`GET /v1/calculators`), so a
 * new calculator needs no code here. A draft holds the text as typed; `inputsOf` turns it into
 * the request. Text that is no number is sent as it is: the service checks every input, and its
 * issue names the place, which `placeOf` finds on the form.
 */
import type { CalculatorSchema } from "../api/types";
import { planNumber } from "../results/display";

export interface DraftRow {
  /** Tells the rows apart while they are added and removed. */
  key: number;
  fields: Fields;
}

export interface Fields {
  [name: string]: Draft;
}

/** `own` is a number typed in place of one of a choice's options. */
export type Draft =
  | { is: "text"; text: string }
  | { is: "own"; text: string }
  | { is: "part"; fields: Fields | null }
  | { is: "rows"; rows: DraftRow[] };

export type FieldKind =
  "choice" | "choice_or_number" | "part" | "rows" | "names" | "numbers" | "number" | "text";

/** The kind of field a schema is drawn as. */
export function kindOf(schema: CalculatorSchema): FieldKind {
  if (schema.anyOf !== undefined) return "choice_or_number";
  if (schema.oneOf !== undefined) return "choice";
  if (schema.type === "object") return "part";
  if (schema.type === "array") {
    if (schema.items?.type === "object") return "rows";
    return schema.items?.type === "string" ? "names" : "numbers";
  }
  return schema.type === "number" || schema.type === "integer" ? "number" : "text";
}

/** The options of a choice, also where a number may be given instead. */
export function optionsOf(schema: CalculatorSchema): { const: string; title: string }[] {
  return schema.oneOf ?? schema.anyOf?.find((item) => item.oneOf !== undefined)?.oneOf ?? [];
}

let lastKey = 0;

function given(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

/** The draft of an object's fields, from `value`'s where it has them. */
export function fieldsOf(schema: CalculatorSchema, value: unknown): Fields {
  const values = given(value);
  return Object.fromEntries(
    Object.entries(schema.properties ?? {}).map(([name, field]) => {
      const optional = !(schema.required ?? []).includes(name);
      return [name, draftOf(field, values[name], optional)];
    }),
  );
}

export function newRow(schema: CalculatorSchema, value?: unknown): DraftRow {
  lastKey += 1;
  return { key: lastKey, fields: fieldsOf(schema.items ?? {}, value) };
}

function draftOf(schema: CalculatorSchema, value: unknown, optional: boolean): Draft {
  switch (kindOf(schema)) {
    case "part":
      return {
        is: "part",
        fields: optional && value === undefined ? null : fieldsOf(schema, value),
      };
    case "rows": {
      const rows = Array.isArray(value) ? value : [];
      return { is: "rows", rows: rows.map((row) => newRow(schema, row)) };
    }
    case "names":
    case "numbers":
      return { is: "text", text: Array.isArray(value) ? value.join("\n") : "" };
    case "choice_or_number":
      return typeof value === "number"
        ? { is: "own", text: String(value) }
        : { is: "text", text: value === undefined ? "" : String(value) };
    default:
      return { is: "text", text: value === undefined ? "" : String(value) };
  }
}

const DECIMAL = /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i;

/** A number as typed, or the text itself when it is none. */
function numberOf(text: string): number | string {
  const value = DECIMAL.test(text) ? Number(text) : Number.NaN;
  // Too small for a number is not 0: the service refuses the text and says so.
  const lost = value === 0 && /[1-9]/.test(text.split(/e/i)[0] ?? "");
  return Number.isFinite(value) && !lost ? value : text;
}

/** What a field sends; `undefined` where it was left empty. */
function sentOf(schema: CalculatorSchema, draft: Draft): unknown {
  if (draft.is === "part") {
    return draft.fields === null ? undefined : inputsOf(schema, draft.fields);
  }
  if (draft.is === "rows") {
    return draft.rows.map((row) => inputsOf(schema.items ?? {}, row.fields));
  }
  const text = draft.text.trim();
  // A number of one's own that was chosen but not typed is a problem, not the default.
  if (draft.is === "own") return numberOf(text);
  if (text === "") return undefined;
  switch (kindOf(schema)) {
    case "names":
      return text
        .split("\n")
        .map((name) => name.trim())
        .filter((name) => name !== "");
    case "numbers":
      return text.split(/[\s;]+/).map((part) => numberOf(part.replace(/,$/, "")));
    case "number":
      return numberOf(text);
    default:
      return text;
  }
}

/** The inputs that a form's fields give. */
export function inputsOf(schema: CalculatorSchema, fields: Fields): Record<string, unknown> {
  const inputs: Record<string, unknown> = {};
  for (const [name, field] of Object.entries(schema.properties ?? {})) {
    const draft = fields[name];
    const value = draft === undefined ? undefined : sentOf(field, draft);
    if (value !== undefined) inputs[name] = value;
  }
  return inputs;
}

/**
 * The deepest place of the form that holds `path`, a JSON Pointer into the request such as
 * `/inputs/events/0/probability`: an issue about one number of a list is shown at the list.
 */
export function placeOf(schema: CalculatorSchema, fields: Fields, path: string): string {
  const parts = path.split("/").slice(2);
  let place = "/inputs";
  let shown: Fields | null = fields;
  let within: CalculatorSchema = schema;
  while (parts.length > 0 && shown !== null) {
    const name = parts.shift() ?? "";
    const field: CalculatorSchema | undefined = within.properties?.[name];
    const draft: Draft | undefined = shown[name];
    if (field === undefined || draft === undefined) return place;
    place = `${place}/${name}`;
    if (draft.is === "part") {
      shown = draft.fields;
      within = field;
    } else if (draft.is === "rows" && parts.length > 0) {
      const at = parts.shift() ?? "";
      const row: DraftRow | undefined = draft.rows[Number(at)];
      if (row === undefined) return place;
      place = `${place}/${at}`;
      shown = row.fields;
      within = field.items ?? {};
    } else return place;
  }
  return place;
}

const RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹";

/** A number below a millionth as `2.5 × 10⁻²¹`, where its zeros could not be counted. */
function tinyText(value: number): string {
  const [figures = "", power = ""] = value.toExponential(5).split("e-");
  const raised = Array.from(power, (digit) => RAISED[Number(digit)]).join("");
  return `${Number(figures)} × 10⁻${raised}`;
}

/** A number just below 1, a reliability say, with the figures that tell it from 1. */
function nearOneText(value: number): string {
  let figures = 6;
  while (figures < 17 && Number(value.toPrecision(figures)) === 1) figures += 1;
  return String(Number(value.toPrecision(Math.min(figures + 2, 17))));
}

/** A cell of an answer: a number with at least six figures, and never rounded to 0 or 1. */
export function cellText(value: number | string | null): string {
  if (value === null) return "none";
  if (typeof value === "string") return value;
  if (value !== 0 && Math.abs(value) < 1e-6) return tinyText(value);
  if (value < 1 && Number(value.toPrecision(6)) === 1) return nearOneText(value);
  return planNumber(value);
}

/** A heading with its unit, where it has one: `Mean (h)`. */
export function headed(title: string, unit: string | null): string {
  return unit === null || unit === "1" ? title : `${title} (${unit})`;
}

/** `human_reliability` in words: "Human reliability". */
export function domainWords(domain: string): string {
  const words = domain.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
