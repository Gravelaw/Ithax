/**
 * A model as written, in words (spec 3 "Canvas behaviour", A domain the Canvas cannot draw;
 * issue 581): its top-level parts in the file's order, each entry a row, each field of an
 * entry a fact. It reads any model, of a domain the interface has never heard of too, so it
 * goes by the shape of what it finds and by the component types the service lists.
 */
import type { ComponentType, Model, SettingDescription } from "../../api/types";
import { counted, plural } from "../../components/counts";
import {
  components,
  paramOf,
  pointer,
  readComponent,
  singular,
  splitEnd,
  typeName,
  words,
} from "../model";
import { notationOf, nounOf } from "../notations/registry";
import { hasOwn, own } from "../own";

/** A piece of a value's text; with `to`, the path of the row it names. */
export interface Part {
  text: string;
  to?: string;
}

export interface Fact {
  name: string;
  value: Part[];
}

export interface Row {
  /** Its place in the file, a JSON pointer: `/components/0`. */
  path: string;
  /** Its name; an entry without one is called by its place, "Link 1". */
  id: string;
  named: boolean;
  /** What it is: "Stock", "Parameter", "Link". */
  kind: string;
  facts: Fact[];
  /** The model it holds, as each model of a chain does. */
  inside?: Outline;
}

export interface Section {
  /** The model's top-level key its rows are entries of. */
  key: string;
  title: string;
  rows: Row[];
}

export interface Outline {
  name: string | null;
  description: string | null;
  /** The parts of the model that are single values: its time unit, its format version. */
  facts: Fact[];
  sections: Section[];
}

type Plain = Record<string, unknown>;
type Types = Readonly<Record<string, ComponentType>>;
/** Where in an entry a value is: its field's name, and the setting it is of, if known. */
interface Place {
  field: string;
  setting?: SettingDescription | undefined;
}
/** The path of the row a text names, at its place. */
type Link = (text: string, place: Place) => string | undefined;

/** How many entries of one value are written out; the rest are counted. */
const ENTRIES = 100;

function isPlain(value: unknown): value is Plain {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isModel(value: unknown): value is Model {
  return isPlain(value) && (hasOwn(value, "domain") || components(value).length > 0);
}

function joined(parts: Part[][]): Part[] {
  const shown = parts.slice(0, ENTRIES);
  const more = parts.length - shown.length;
  const all = more > 0 ? [...shown, [{ text: `${counted(more)} more` }]] : shown;
  return all.flatMap((part, index) => (index === 0 ? part : [{ text: ", " }, ...part]));
}

/** A value in words, as "exponential, mean 2 min". A key inside it is as written, since a user
 * may have named it. */
function said(value: unknown, link: Link, place: Place, inner = false): Part[] {
  if (value === null || value === undefined) return [{ text: "none" }];
  if (typeof value === "boolean") return [{ text: value ? "yes" : "no" }];
  const param = paramOf(value);
  if (param !== null) return [{ text: `$${param}` }];
  if (typeof value === "string") {
    const to = link(value, place);
    return [to === undefined ? { text: value === "" ? "empty" : value } : { text: value, to }];
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return [{ text: "none" }];
    return joined(value.map((entry) => said(entry, link, place, true)));
  }
  if (!isPlain(value)) return [{ text: String(value) }];
  const entries = Object.entries(value);
  if (entries.length === 0) return [{ text: "none" }];
  const parts = joined(
    entries.map(([key, entry]) => {
      const { setting } = place;
      const of = setting?.fields?.find(({ name }) => name === key) ?? setting?.values;
      const text = said(entry, link, { field: key, setting: of }, true);
      return key === "dist" ? text : [{ text: `${key} ` }, ...text];
    }),
  );
  return inner ? [{ text: "(" }, ...parts, { text: ")" }] : parts;
}

/** The entries of a model's list or named map, each with its place; `null` for a single value. */
function entriesOf(value: unknown): [string | number, unknown][] | null {
  if (Array.isArray(value)) return value.map((entry, index) => [index, entry]);
  // A map of single values, as `run` is, reads best on one line.
  if (isPlain(value) && Object.values(value).some(isPlain)) return Object.entries(value);
  return null;
}

/** The path of each named entry of the model, by its top-level key and then its name. */
function named(model: Model, at: string): Map<string, Map<string, string>> {
  const found = new Map<string, Map<string, string>>();
  for (const [key, value] of Object.entries(model)) {
    const ids = new Map<string, string>();
    for (const [index, entry] of entriesOf(value) ?? []) {
      const id = typeof index === "string" ? index : own(entry, "id");
      if (typeof id === "string" && !ids.has(id)) ids.set(id, at + pointer([key, index]));
    }
    found.set(key, ids);
  }
  return found;
}

export function outlineOf(model: Model, types: Types, at = ""): Outline {
  const rows = named(model, at);
  const component = (id: string) => rows.get("components")?.get(id);
  const meta = own(model, "meta");
  const text = (key: string) => {
    const value = own(meta, key);
    return typeof value === "string" && value !== "" ? value : null;
  };
  const facts: Fact[] = [];
  const sections: Section[] = [];
  for (const [formatKey, value] of Object.entries(model)) {
    const key = formatKey;
    const title = words(formatKey);
    if (key === "domain") {
      facts.push({ name: "Domain", value: [{ text: notationOf(value).words }] });
      continue;
    }
    if (key === "meta") {
      const other = Object.entries(isPlain(value) ? value : {}).filter(
        ([name]) => text(name) === null || (name !== "name" && name !== "description"),
      );
      facts.push(...other.map(([name, entry]) => fact(name, entry, () => undefined)));
      continue;
    }
    const entries = entriesOf(value);
    if (entries === null) {
      facts.push(fact(key, value, () => undefined));
      continue;
    }
    const noun = entryNoun(model, key);
    const kind = words(noun);
    // The fields of a list's entries and of a parameter are the format's; the keys inside an
    // entry of another map, as the `linear` of a goal, can be names a user gave.
    const byFormat = Array.isArray(value) || key === "parameters";
    const all = entries.map(([index, entry]) => {
      const path = at + pointer([key, index]);
      const read = key === "components" ? readComponent(entry) : null;
      if (read !== null) return componentRow(read, path, types, component);
      // A field called `model` names one of `models`, and a connection's end a component's port.
      const link: Link = (id, { field }) => {
        if (key === "connections") return component(splitEnd(id)?.[0] ?? id);
        return [...rows].find(([list]) => list !== field && singular(list) === field)?.[1].get(id);
      };
      return entryRow(entry, index, { path, kind, types, link, byFormat });
    });
    if (key !== "components") sections.push(...(all.length > 0 ? [{ key, title, rows: all }] : []));
    else {
      for (const type of new Set(all.map((row) => row.kind))) {
        const ofType = all.filter((row) => row.kind === type);
        sections.push({ key, title: `${title}: ${type.toLowerCase()}`, rows: ofType });
      }
    }
  }
  return { name: text("name"), description: text("description"), facts, sections };
}

/** What an entry of `key` is called: "link" of `links`, or the domain's word for it. */
function entryNoun(model: Model, key: string): string {
  const noun = nounOf(model.domain, key);
  return noun === key ? singular(key) : noun;
}

/** A field whose name is the model format's, as `time_step` is. */
function fact(formatKey: string, value: unknown, link: Link): Fact {
  return { name: words(formatKey), value: said(value, link, { field: formatKey }) };
}

function componentRow(
  item: NonNullable<ReturnType<typeof readComponent>>,
  path: string,
  types: Types,
  component: (id: string) => string | undefined,
): Row {
  const { id, type, params, ui: _, ...rest } = item;
  const settings = own<ComponentType>(types, type)?.settings ?? [];
  const link: Link = (text, { setting }) => (setting?.refers_to ? component(text) : undefined);
  const facts = [
    ...Object.entries(rest).map(([name, value]) => fact(name, value, link)),
    ...Object.entries(params).map(([name, value]): Fact => {
      const setting = settings.find((one) => one.name === name);
      const label = setting === undefined ? name : words(setting.name);
      return { name: label, value: said(value, link, { field: name, setting }) };
    }),
  ];
  return { path, id, named: true, kind: typeName(type), facts };
}

function entryRow(
  entry: unknown,
  index: string | number,
  about: { path: string; kind: string; types: Types; link: Link; byFormat: boolean },
): Row {
  const { path, kind, types, link, byFormat } = about;
  const id = typeof index === "string" ? index : own(entry, "id");
  const row = {
    path,
    id: typeof id === "string" ? id : `${kind} ${Number(index) + 1}`,
    named: typeof id === "string",
    kind,
  };
  if (!isPlain(entry)) return { ...row, facts: [fact("value", entry, link)] };
  const facts: Fact[] = [];
  let inside: Outline | undefined;
  for (const [name, value] of Object.entries(entry)) {
    if (name === "id" && row.named) continue;
    const called = byFormat
      ? fact(name, value, link)
      : { name, value: said(value, link, { field: name }) };
    if (isModel(value) && inside === undefined) {
      inside = outlineOf(value, types, path + pointer([name]));
      const held = components(value).length;
      const text = `${notationOf(own(value, "domain")).words}, ${plural(held, "component")}`;
      facts.push({ ...called, value: [{ text }] });
      continue;
    }
    facts.push(called);
  }
  return { ...row, facts, ...(inside === undefined ? {} : { inside }) };
}

/** Every row of an outline, those of the models inside it too, in the order shown. */
export function allRows(outline: Outline): Row[] {
  return outline.sections.flatMap(({ rows }) =>
    rows.flatMap((row) => (row.inside === undefined ? [row] : [row, ...allRows(row.inside)])),
  );
}

/** The row a place in the file is in: the innermost one that holds `path`. */
export function rowAt(rows: readonly Row[], path: string): Row | undefined {
  return rows
    .filter((row) => path === row.path || path.startsWith(`${row.path}/`))
    .reduce<Row | undefined>(
      (best, row) => (best !== undefined && best.path.length > row.path.length ? best : row),
      undefined,
    );
}

/** The rows that name the row at `path`. */
export function namedBy(rows: readonly Row[], path: string): Row[] {
  return rows.filter((row) => row.facts.some(({ value }) => value.some(({ to }) => to === path)));
}
