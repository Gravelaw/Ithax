/**
 * The expressions and conditions on an item of a process model (spec 2 "Item expressions"; issue
 * 1168), as far as the interface reads them: where they stand in a block's settings, and the
 * parameters that each names. The service's `ithax.model.item_expressions` decides what they mean;
 * the cases both sides must agree on are in `tests/fixtures/rename_cases.json`.
 */
import { own, setOwn } from "./own";
import { isExpression, type Use, usesIn } from "./sdExpression";

/** What this file reads of a setting. */
interface Described {
  name: string;
  kind: string;
  values?: { kind?: string } | undefined;
}

export type ItemText = "item_expression" | "condition";

export function isItemText(kind: string | undefined): kind is ItemText {
  return kind === "item_expression" || kind === "condition";
}

/** The kind of text that a setting holds, or that each entry of it does; `null` for another. */
function textOf(setting: Described): ItemText | null {
  if (isItemText(setting.kind)) return setting.kind;
  return isItemText(setting.values?.kind) ? setting.values.kind : null;
}

// A comparison is read as the first argument of a call with these around it.
const [BEFORE, AFTER] = ["if_then_else(", ", 1, 0)"];
const JOINS = /(?<![$\w])(?:and|or)(?!\w)/g;
const TIME = /(?<![$\w])time(?!\w)/;

/** The comparisons of a condition, each with its place in the text. */
function partsOf(text: string): { part: string; start: number }[] {
  const words = [...text.matchAll(JOINS), null];
  let start = 0;
  return words.map((word) => {
    const found = { part: text.slice(start, word?.index), start };
    start = (word?.index ?? 0) + (word?.[0].length ?? 0);
    return found;
  });
}

/** Whether `part` closes a parenthesis that it did not open, and so the call it is read in. */
function closesMore(part: string): boolean {
  let open = 0;
  for (const each of part) {
    if (each === "(") open += 1;
    if (each === ")") open -= 1;
    if (open < 0) return true;
  }
  return false;
}

/** Each name in `text`, in the order written; `null` for a text that the service refuses. */
function usesOf(text: string, kind: ItemText): Use[] | null {
  if (TIME.test(text)) return null;
  if (kind === "item_expression") return isExpression(text) ? [...usesIn(text)] : null;
  const uses: Use[] = [];
  for (const { part, start } of partsOf(text)) {
    const whole = `${BEFORE}${part}${AFTER}`;
    if (closesMore(part) || !isExpression(whole)) return null;
    const by = start - BEFORE.length;
    uses.push(
      ...usesIn(whole).map((use) => ({ ...use, start: use.start + by, end: use.end + by })),
    );
  }
  return uses;
}

/** Each name in `text`, an attribute or a parameter; none for a text that does not parse. */
export function itemUses(text: string, kind: ItemText): Use[] {
  return usesOf(text, kind) ?? [];
}

/** The parameters that `text` names, without their `$`. */
export function parametersOf(text: string, kind: ItemText): string[] {
  return itemUses(text, kind).flatMap((use) => (use.parameter ? [use.id] : []));
}

/** `text` with the parameter `$from` named `$to`; one that does not parse stays as it is. */
function renamedText(text: string, kind: ItemText, from: string, to: string): string {
  let [out, done] = ["", 0];
  for (const { id, parameter, start, end } of itemUses(text, kind)) {
    if (!parameter || id !== from) continue;
    out += `${text.slice(done, start)}$${to}`;
    done = end;
  }
  return out + text.slice(done);
}

/** Each text of these `settings` that `params` holds, with its kind. */
export function itemTexts(
  settings: readonly Described[],
  params: unknown,
): { text: string; kind: ItemText }[] {
  return settings.flatMap((setting) => {
    const kind = textOf(setting);
    if (kind === null) return [];
    const value = own<unknown>(params, setting.name);
    const held = isItemText(setting.kind) ? [value] : Object.values(value ?? {});
    return held.flatMap((text) => (typeof text === "string" ? [{ text, kind }] : []));
  });
}

/** `value`, of `setting`, with the parameter `from` named `to` in its texts, and by `other` in
 * what is no text; `null` where the setting holds no texts. */
export function renamedIn(
  setting: Described | undefined,
  value: unknown,
  [from, to]: readonly [string, string],
  other: (value: unknown) => unknown,
): unknown {
  const kind = setting === undefined ? null : textOf(setting);
  if (kind === null) return null;
  const renamed = (held: unknown) =>
    typeof held === "string" ? renamedText(held, kind, from, to) : other(held);
  if (isItemText(setting?.kind)) return renamed(value);
  const isTable = typeof value === "object" && value !== null && !Array.isArray(value);
  const isParameter = isTable && Object.keys(value).join() === "$param";
  if (!isTable || isParameter) return other(value);
  const copy: Record<string, unknown> = {};
  for (const [name, held] of Object.entries(value)) setOwn(copy, name, renamed(held));
  return copy;
}
