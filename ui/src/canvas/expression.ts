/**
 * A nonlinear `expression` (spec 1 "Nonlinear expressions", format 0.5) read in words for
 * the Plan view: `x1 × x4 × (x1 + x2 + x3) + x3`. The view shows it and does not edit it
 * (issue 414). A node of no known form reads "?": the service reports it as E520.
 */
import type { Model } from "../api/types";
import { shown } from "./model";
import { hasOwn, own } from "./own";

const FUNCTIONS = ["exp", "log", "sqrt", "abs", "sin", "cos"] as const;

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

function list(node: Record<string, unknown>, key: string, depth: number): Read[] | null {
  const items = own(node, key);
  return Array.isArray(items) && items.length > 0
    ? items.map((item) => readNode(item, depth + 1))
    : null;
}

function readOperator(node: Record<string, unknown>, depth: number): Read {
  const sum = hasOwn(node, "sum") ? list(node, "sum", depth) : null;
  if (sum) return { text: sum.map((part) => at(part, 1)).join(" + "), strength: 0 };
  const product = hasOwn(node, "product") ? list(node, "product", depth) : null;
  if (product) return { text: product.map((part) => at(part, 2)).join(" × "), strength: 1 };
  const divide = hasOwn(node, "divide") ? list(node, "divide", depth) : null;
  if (divide?.length === 2) {
    const [top, bottom] = divide as [Read, Read];
    return { text: `${at(top, 2)} / ${at(bottom, 2)}`, strength: 1 };
  }
  const power = hasOwn(node, "power") ? list(node, "power", depth) : null;
  if (power?.length === 2) {
    const [base, exponent] = power as [Read, Read];
    // A power's base and exponent are atoms: (x^2)^3, (-2)^2, x^(-1) (review of pull request 454).
    return { text: `${at(base, 3)}^${at(exponent, 3)}`, strength: 2 };
  }
  const name = FUNCTIONS.find((key) => hasOwn(node, key));
  if (name) return { text: `${name}(${readNode(own(node, name), depth + 1).text})`, strength: 3 };
  return UNKNOWN;
}

function readNode(node: unknown, depth: number): Read {
  if (depth > DEPTH) return { text: "…", strength: 3 };
  if (typeof node === "number") return { text: shown(node), strength: node < 0 ? 2 : 3 };
  if (!isPlain(node)) return UNKNOWN;
  if (hasOwn(node, "variable")) {
    const name = own(node, "variable");
    return typeof name === "string" ? { text: name, strength: 3 } : UNKNOWN;
  }
  return readOperator(node, depth);
}

/** The expression in words, `?` at each node of no known form. */
export function expressionText(expression: unknown): string {
  return readNode(expression, 0).text;
}

/** Whether the goal or a limit holds an `expression` (a nonlinear plan). */
export function hasExpression(model: Model): boolean {
  if (hasOwn(model.objective, "expression")) return true;
  const limits = own(model, "constraints");
  return Array.isArray(limits) && limits.some((limit) => hasOwn(limit, "expression"));
}
