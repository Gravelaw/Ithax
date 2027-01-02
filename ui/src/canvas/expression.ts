/**
 * A nonlinear `expression` (spec 1 "Nonlinear expressions", format 0.5) read in words for
 * the Plan view: `x1 × x4 × (x1 + x2 + x3) - 3`, and as its formula is typed
 * (`notations/plan/formula.ts`; issue 853). A node of no known form reads "?": the service reports
 * it as E520.
 */
import type { Model } from "../api/types";
import { parameterOf, shown } from "./model";
import { hasOwn, own } from "./own";

export const FUNCTIONS = ["exp", "log", "sqrt", "abs", "sin", "cos"] as const;

/** How deep an expression is read; a deeper one ends in "…" (no file is this deep). */
const DEPTH = 200;

/**
 * How tightly a node binds: a sum loosest, then a product or division, then a power or a
 * negative number, then an atom (a variable, a number from 0 up, a function's call).
 */
type Strength = 0 | 1 | 2 | 3;

interface Read {
  text: string;
  strength: Strength;
}

const UNKNOWN: Read = { text: "?", strength: 3 };

function isPlain(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** `read` in brackets when it binds more loosely than its place needs. */
function at(read: Read, needs: Strength): string {
  return read.strength < needs ? `(${read.text})` : read.text;
}

/** The sets of the decision `name`; `null` where the plan has none of that name. */
export function overOf(model: Model, name: string): readonly string[] | null {
  const list: unknown[] = Array.isArray(model.variables) ? model.variables : [];
  const found = list.find((item) => own(item, "id") === name);
  if (found === undefined) return null;
  const over = own(found, "over");
  return Array.isArray(over) ? over.map(String) : [];
}

/** `months - 1`, the member before (issue 1158). */
export function lagged(set: string, lag: number): string {
  return lag === 0 ? set : `${set} ${lag > 0 ? "-" : "+"} ${Math.abs(lag)}`;
}

const inSets = (name: string, sets: readonly unknown[]) =>
  sets.length === 0 ? name : `${name}[${sets.map(String).join(", ")}]`;

/** A decision, a parameter or a table by its name, or a sum over sets; `null` for anything else.
 * A name that one before it in that order has too says what it is. */
function readNamed(model: Model, node: Record<string, unknown>, depth: number): Read | null {
  const read = (text: string): Read => ({ text, strength: 3 });
  const variable = own(node, "variable");
  if (typeof variable === "string") {
    const index = own(node, "index");
    if (!Array.isArray(index)) return read(inSets(variable, overOf(model, variable) ?? []));
    const places = index.map((place: unknown) => {
      const lag = own(place, "lag");
      return typeof lag === "number" ? lagged(String(own(place, "set")), lag) : place;
    });
    const isLagged = index.some((place) => isPlain(place) && own(place, "lag") !== 0);
    const outside = own(node, "outside");
    const text = inSets(variable, places);
    if (!isLagged || outside === undefined) return read(text);
    return read(`${text.slice(0, -1)} else ${at(readNode(model, outside, depth + 1), 2)}]`);
  }
  const parameter = own(node, "$param");
  if (typeof parameter === "string") {
    return read(overOf(model, parameter) === null ? parameter : `parameter ${parameter}`);
  }
  const table = own(node, "$table");
  if (typeof table === "string") {
    const over = own(own(model.tables, table), "over");
    const isTaken = overOf(model, table) !== null || parameterOf(model, table) !== undefined;
    return read(inSets(isTaken ? `table ${table}` : table, Array.isArray(over) ? over : []));
  }
  const sum = own(node, "sum_over");
  const sets = own(sum, "sets");
  if (!Array.isArray(sets)) return null;
  const of = readNode(model, own(sum, "of"), depth + 1).text;
  const where = own(sum, "where");
  const filter = typeof where === "string" ? ` in ${where}` : "";
  return read(`sum(${sets.map(String).join(", ")}${filter}: ${of})`);
}

/** The parts of a sum with their signs: `a - 2 × b + c`. */
function signed(parts: readonly Read[]): string {
  return parts
    .map((part, place) => {
      const text = at(part, 1);
      if (place === 0) return text;
      return text.startsWith("-") ? ` - ${text.slice(1)}` : ` + ${text}`;
    })
    .join("");
}

function readOperator(model: Model, node: Record<string, unknown>, depth: number): Read {
  const list = (key: string) => {
    const items = own(node, key);
    return Array.isArray(items) && items.length > 0
      ? items.map((item) => readNode(model, item, depth + 1))
      : null;
  };
  const one = [list("sum"), list("product")].find((parts) => parts?.length === 1)?.[0];
  if (one) return one;
  const sum = list("sum");
  if (sum) return { text: signed(sum), strength: 0 };
  const product = list("product");
  if (product) {
    const isNegated = product[0]?.text === "-1" && !/^[-\d]/.test(product[1]?.text ?? "");
    const text = (isNegated ? product.slice(1) : product).map((part) => at(part, 2)).join(" × ");
    return { text: isNegated ? `-${text}` : text, strength: 1 };
  }
  const divide = list("divide");
  if (divide?.length === 2) {
    const [top, bottom] = divide as [Read, Read];
    return { text: `${at(top, 2)} / ${at(bottom, 2)}`, strength: 1 };
  }
  const power = list("power");
  if (power?.length === 2) {
    const [base, exponent] = power as [Read, Read];
    // A power's base and exponent are atoms: (x^2)^3, (-2)^2, x^(-1) (review of pull request 454).
    return { text: `${at(base, 3)}^${at(exponent, 3)}`, strength: 2 };
  }
  const name = FUNCTIONS.find((key) => hasOwn(node, key));
  if (name)
    return { text: `${name}(${readNode(model, own(node, name), depth + 1).text})`, strength: 3 };
  return UNKNOWN;
}

function readNode(model: Model, node: unknown, depth: number): Read {
  if (depth > DEPTH) return { text: "…", strength: 3 };
  if (typeof node === "number") return { text: shown(node), strength: node < 0 ? 2 : 3 };
  if (!isPlain(node)) return UNKNOWN;
  return readNamed(model, node, depth) ?? readOperator(model, node, depth);
}

/** The expression in words, `?` at each node of no known form; `model` gives each decision and
 * table over sets those sets. */
export function expressionText(expression: unknown, model: Model = {}): string {
  return readNode(model, expression, 0).text;
}

/** Whether the goal or a limit holds an `expression` (a nonlinear plan). */
export function hasExpression(model: Model): boolean {
  if (hasOwn(model.objective, "expression")) return true;
  const limits = own(model, "constraints");
  return Array.isArray(limits) && limits.some((limit) => hasOwn(limit, "expression"));
}
