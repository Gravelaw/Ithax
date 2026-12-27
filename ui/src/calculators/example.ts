/**
 * Keeping the worked example's numbers apart from the user's (issue 1031): the first change to
 * the example clears its other entries, and they can be put back beside what was typed since.
 */
import type { CalculatorSchema } from "../api/types";
import { type Draft, type DraftRow, type Fields, fieldsOf, kindOf } from "./draft";

/** The form on both sides of the clearing: the example with the change, and the change alone. */
export interface Cleared {
  whole: Fields;
  alone: Fields;
}

/** `changed` with every entry that is still the one of `example` emptied: a row not touched goes. */
export function changeAlone(schema: CalculatorSchema, example: Fields, changed: Fields): Fields {
  const empty = fieldsOf(schema, {});
  return Object.fromEntries(
    Object.entries(changed).map(([name, draft]) => {
      const field = schema.properties?.[name];
      const was = example[name];
      const blank = empty[name];
      if (field === undefined || was === undefined || blank === undefined) return [name, draft];
      return [name, draft === was ? blank : draftAlone(field, was, draft)];
    }),
  );
}

function draftAlone(schema: CalculatorSchema, was: Draft, now: Draft): Draft {
  if (was.is === "part" && now.is === "part" && was.fields !== null && now.fields !== null) {
    return { is: "part", fields: changeAlone(schema, was.fields, now.fields) };
  }
  if (was.is !== "rows" || now.is !== "rows") return now;
  const before = byKey(was.rows);
  const rows = now.rows.flatMap((row) => {
    const old = before.get(row.key);
    if (old === undefined) return [row];
    if (old === row) return [];
    return [{ ...row, fields: changeAlone(schema.items ?? {}, old.fields, row.fields) }];
  });
  return { is: "rows", rows };
}

/** Whether nothing is entered in it: a part ticked and left empty counts as one not ticked. */
function isBlank(draft: Draft): boolean {
  if (draft.is === "part") return Object.values(draft.fields ?? {}).every(isBlank);
  if (draft.is === "rows") return draft.rows.length === 0;
  return draft.is === "text" && draft.text.trim() === "";
}

/**
 * Whether a list in one box, which is changed a number at a time, still has the example's first
 * or last entry, or two of its neighbours side by side. A list typed or pasted in its place has
 * none of these, short of a chance.
 */
export function keepsList(schema: CalculatorSchema, example: Fields, now: Fields): boolean {
  return Object.entries(schema.properties ?? {}).some(([name, field]) => {
    const [was, draft] = [example[name], now[name]];
    if (was?.is === "text" && draft?.is === "text") {
      if (kindOf(field) !== "names" && kindOf(field) !== "numbers") return false;
      const [before, after] = [entriesOf(was.text), entriesOf(draft.text)];
      if (after.length === 0) return false;
      const pairs = new Set(before.slice(1).map((entry, at) => `${before[at]} ${entry}`));
      return (
        before[0] === after[0] ||
        before.at(-1) === after.at(-1) ||
        after.slice(1).some((entry, at) => pairs.has(`${after[at]} ${entry}`))
      );
    }
    if (was?.is === "part" && draft?.is === "part") {
      return keepsList(field, was.fields ?? {}, draft.fields ?? {});
    }
    if (was?.is !== "rows" || draft?.is !== "rows") return false;
    const before = byKey(was.rows);
    return draft.rows.some((row) =>
      keepsList(field.items ?? {}, before.get(row.key)?.fields ?? {}, row.fields),
    );
  });
}

const entriesOf = (text: string) => text.split(/[\s,;]+/).filter((entry) => entry !== "");

const byKey = (rows: DraftRow[]) => new Map(rows.map((row) => [row.key, row]));

/** `now` with the example's entries put back where nothing was entered since they were cleared. */
export function putBack(now: Fields, { whole, alone }: Cleared): Fields {
  return Object.fromEntries(
    Object.entries(now).map(([name, draft]) => {
      const [before, after] = [whole[name], alone[name]];
      if (before === undefined || after === undefined) return [name, draft];
      return [name, draftBack(draft, before, after)];
    }),
  );
}

function draftBack(now: Draft, whole: Draft, alone: Draft): Draft {
  if (isBlank(now) ? isBlank(alone) : now === alone) return whole;
  if (now.is === "part" && whole.is === "part" && alone.is === "part") {
    const { fields } = whole;
    if (now.fields === null || fields === null) return now;
    if (alone.fields === null) {
      // Cleared whole, then ticked again: what is still empty in it is the example's.
      const entries = Object.entries(now.fields);
      return {
        is: "part",
        fields: Object.fromEntries(
          entries.map(([name, own]) => [name, isBlank(own) ? (fields[name] ?? own) : own]),
        ),
      };
    }
    return {
      is: "part",
      fields: putBack(now.fields, { whole: fields, alone: alone.fields }),
    };
  }
  if (now.is !== "rows" || whole.is !== "rows" || alone.is !== "rows") return now;
  const [current, cleared] = [byKey(now.rows), byKey(alone.rows)];
  const old = whole.rows.flatMap((row) => {
    const [kept, after] = [current.get(row.key), cleared.get(row.key)];
    if (after === undefined) return [row];
    // One that was changed, and then removed by the user, stays away.
    if (kept === undefined) return [];
    const parts = { whole: row.fields, alone: after.fields };
    return [{ ...kept, fields: putBack(kept.fields, parts) }];
  });
  const known = byKey(whole.rows);
  return { is: "rows", rows: [...old, ...now.rows.filter((row) => !known.has(row.key))] };
}
