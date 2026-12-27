/**
 * Keeping the worked example's numbers apart from the user's (issue 1031): the first change to
 * the example clears its other entries, and they can be put back beside what was typed since.
 */
import type { CalculatorSchema } from "../api/types";
import { type Draft, type DraftRow, type Fields, fieldsOf } from "./draft";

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
  if (now === alone) return whole;
  if (now.is === "part" && whole.is === "part" && alone.is === "part") {
    if (now.fields === null || whole.fields === null || alone.fields === null) return now;
    return {
      is: "part",
      fields: putBack(now.fields, { whole: whole.fields, alone: alone.fields }),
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
