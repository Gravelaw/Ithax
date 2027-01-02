/**
 * A number of a plan as it is typed and as it is saved (spec 1 "A number of a plan", format 0.23;
 * issue 835): `45`, the name of a parameter or a table, or a product of these, `demand * growth`.
 *
 * What does not read as one is sent as typed, so the service says what is wrong, beside the field.
 */
import type { Model } from "../../../api/types";
import { parameterOf, paramOf, readNumber, shown } from "../../model";
import { hasOwn, own } from "../../own";

/** The table a `{"$table": "id"}` names, or `null`. */
export function tableOf(value: unknown): string | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const id = own(value, "$table");
  return Object.keys(value).length === 1 && typeof id === "string" ? id : null;
}

/** The factors of a `{"product": [...]}`, or `null`. */
export function factorsOf(value: unknown): readonly unknown[] | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const factors = own(value, "product");
  return Object.keys(value).length === 1 && Array.isArray(factors) ? factors : null;
}

/** Said before a table's name where a parameter has the same one. */
const TABLE = "table ";

/** A number, a parameter or, with `tables`, a table; `undefined` for anything else. */
function factor(model: Model, typed: string, tables: boolean): unknown {
  const number = readNumber(typed);
  if (typeof number === "number") return number;
  const name = typed.startsWith(TABLE) ? typed.slice(TABLE.length).trim() : typed;
  if (name === typed && parameterOf(model, name) !== undefined) return { $param: name };
  return tables && hasOwn(model.tables, name) ? { $table: name } : undefined;
}

/** What `typed` is saved as: a number, a reference, a product, or itself. */
export function readAmount(model: Model, typed: string, tables: boolean): unknown {
  const factors = typed.split(/[*×]/).map((part) => factor(model, part.trim(), tables));
  if (factors.includes(undefined)) return readNumber(typed);
  return factors.length === 1 ? factors[0] : { product: factors };
}

/** A number of the plan as a field shows it, which `readAmount` reads back. */
export function amountTyped(model: Model, value: unknown): string {
  if (value === undefined) return "";
  const table = tableOf(value);
  if (table !== null) return parameterOf(model, table) === undefined ? table : TABLE + table;
  const factors = factorsOf(value);
  const isPlain = factors?.every((one) => typeof one === "number" || isNamed(one));
  return factors !== null && isPlain
    ? factors.map((one) => amountTyped(model, one)).join(" * ")
    : shown(value);
}

const isNamed = (value: unknown) => tableOf(value) !== null || paramOf(value) !== null;
