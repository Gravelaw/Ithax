/**
 * The expressions and conditions on an item of a process model (spec 2 "Item expressions"; issue
 * 1168), as far as the interface reads them: where they stand in a block's settings, and the
 * parameters that each names. The service's `ithax.model.item_expressions` decides what they mean;
 * the cases both sides must agree on are in `tests/fixtures/rename_cases.json`.
 */
import { own, setOwn } from "./own";
import { renamedExpression, usesIn } from "./sdExpression";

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

/** The comparisons of a condition, each with the word after it. */
function partsOf(text: string): { text: string; word: string }[] {
  const words = [...text.matchAll(JOINS), null];
  let start = 0;
  return words.map((word) => {
    const part = { text: text.slice(start, word?.index), word: word?.[0] ?? "" };
    start = (word?.index ?? 0) + part.word.length;
    return part;
  });
}

const wrapped = (part: string) => `${BEFORE}${part}${AFTER}`;

/** The parameters that `text` names, without their `$`. */
export function parametersOf(text: string, kind: ItemText): string[] {
  const texts = kind === "condition" ? partsOf(text).map((part) => wrapped(part.text)) : [text];
  return texts.flatMap((each) => usesIn(each).flatMap((use) => (use.parameter ? [use.id] : [])));
}

/** `text` with the parameter `$from` named `$to`; one that does not parse stays as it is. */
function renamedText(text: string, kind: ItemText, from: string, to: string): string {
  if (TIME.test(text)) return text;
  if (kind === "item_expression") return renamedExpression(text, from, to, true);
  const parts = partsOf(text);
  // One that names nothing and one that cannot be read are told apart by a name put beside it.
  const isRead = (part: string) => usesIn(wrapped(`$a + ${part}`)).length > 0;
  if (!parts.every((part) => isRead(part.text))) return text;
  return parts
    .map(({ text: part, word }) => {
      const all = renamedExpression(wrapped(part), from, to, true);
      return all.slice(BEFORE.length, -AFTER.length) + word;
    })
    .join("");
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

/** `value`, of `setting`, with the parameter `from` named `to` in its texts; `null` where the
 * setting holds none. */
export function renamedIn(
  setting: Described | undefined,
  value: unknown,
  from: string,
  to: string,
): unknown {
  const kind = setting === undefined ? null : textOf(setting);
  if (kind === null) return null;
  const renamed = (text: unknown) =>
    typeof text === "string" ? renamedText(text, kind, from, to) : text;
  if (isItemText(setting?.kind)) return renamed(value);
  if (typeof value !== "object" || value === null || Array.isArray(value)) return value;
  const copy: Record<string, unknown> = {};
  for (const [name, text] of Object.entries(value)) setOwn(copy, name, renamed(text));
  return copy;
}
