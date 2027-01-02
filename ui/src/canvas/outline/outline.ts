/**
 * A model as written, in words (spec 3 "Canvas behaviour", A domain the Canvas cannot draw;
 * issue 581): its top-level parts in the file's order, each entry a row, each field of an
 * entry a fact. It reads any model, of a domain the interface has never heard of too, so it
 * goes by the shape of what it finds and by the component types the service lists.
 */
import type { ComponentType, Model, SettingDescription } from "../../api/types";
import { counted, plural } from "../../components/counts";
import { isItemText, itemUses } from "../itemExpression";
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
import { reviewId } from "../review";
import { usesIn } from "../sdExpression";

/** A piece of a value's text; with `to`, the path of the row it names. */
export interface Part {
  text: string;
  to?: string;
}

export interface Fact {
  name: string;
  value: Part[];
  /** The paths of the rows its whole value names, those past what is written out too. */
  names: ReadonlySet<string>;
}

/** A single value of the model itself, with its place: `/time_unit`, `/meta/template`. */
export interface ModelFact extends Fact {
  at: string;
}

export interface Row {
  /** Its place in the file, a JSON pointer: `/components/0`. */
  path: string;
  /** What tells it from the others while the file changes: its id, not its place, if it can. */
  key: string;
  /** What the review calls it (`reviewId`); `null` for an entry that is not reviewed alone. */
  reviewed: string | null;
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
  /** The component type its rows are of, in words. */
  kind?: string;
  title: string;
  rows: Row[];
}

export interface Outline {
  name: string | null;
  description: string | null;
  /** The parts of the model that are single values: its time unit, its format version. */
  facts: ModelFact[];
  sections: Section[];
}

type Plain = Record<string, unknown>;
type Types = Readonly<Record<string, ComponentType>>;
/** Where in an entry a value is: its field's name, and the setting it is of, if known. */
interface Place {
  field: string;
  /** The name of the field that holds that field, inside an entry. */
  holder?: string;
  /** Whether the text is a key of the field's value, not the value. */
  isKey?: boolean;
  /** Whether the text is a parameter's name. */
  parameter?: boolean;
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

function linked(text: string, to: string | undefined): Part {
  return to === undefined ? { text } : { text, to };
}

/** An expression as written, each component and parameter it names a link to its row. */
function expressionParts(text: string, link: Link, place: Place): Part[] {
  const parts: Part[] = [];
  let done = 0;
  const kind = place.setting?.kind;
  const uses = isItemText(kind) ? itemUses(text, kind) : usesIn(text);
  for (const { id, parameter, start, end } of uses) {
    const to = link(id, { ...place, parameter });
    if (to === undefined) continue;
    if (start > done) parts.push({ text: text.slice(done, start) });
    parts.push({ text: text.slice(start, end), to });
    done = end;
  }
  if (done < text.length || text === "") parts.push({ text: text.slice(done) || "empty" });
  return parts;
}

/** A value in words, as "exponential, mean 2 min". A key inside it is as written, since a user
 * may have named it. */
function said(value: unknown, link: Link, place: Place, inner = false): Part[] {
  if (value === null || value === undefined) return [{ text: "none" }];
  if (typeof value === "boolean") return [{ text: value ? "yes" : "no" }];
  const param = paramOf(value);
  if (param !== null) return [linked(`$${param}`, link(param, { ...place, parameter: true }))];
  if (typeof value === "string") {
    if (place.setting?.kind === "expression" || isItemText(place.setting?.kind))
      return expressionParts(value, link, place);
    return [linked(value === "" ? "empty" : value, link(value, place))];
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
      const text = said(entry, link, { field: key, holder: place.field, setting: of }, true);
      const called = linked(key, link(key, { ...place, isKey: true }));
      // A distribution is called by its name; elsewhere `dist` can be a name a user gave.
      return key === "dist" && setting?.kind === "distribution"
        ? text
        : called.to === undefined
          ? [{ text: `${key} ` }, ...text]
          : [called, { text: " " }, ...text];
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

/** The outline of `model`, which stands at the place `at` in the file, in the row `within`. */
export function outlineOf(model: Model, types: Types, at = "", within = ""): Outline {
  const rows = named(model, at);
  const component = (id: string) => rows.get("components")?.get(id);
  const parameter = (id: string) => rows.get("parameters")?.get(id);
  const meta = own(model, "meta");
  const text = (key: string) => {
    const value = own(meta, key);
    return typeof value === "string" && value !== "" ? value : null;
  };
  const facts: ModelFact[] = [];
  const sections: Section[] = [];
  for (const [formatKey, value] of Object.entries(model)) {
    const key = formatKey;
    const title = words(formatKey);
    if (key === "domain") {
      const text = notationOf(value).words;
      facts.push({ at: pointer([key]), name: "Domain", value: [{ text }], names: new Set() });
      continue;
    }
    if (key === "meta") {
      const other = Object.entries(isPlain(value) ? value : {}).filter(
        ([name]) => text(name) === null || (name !== "name" && name !== "description"),
      );
      facts.push(
        ...other.map(([name, entry]) => ({
          ...fact(name, entry, () => undefined),
          at: pointer([key, name]),
        })),
      );
      continue;
    }
    const entries = entriesOf(value);
    if (entries === null) {
      facts.push({ ...fact(key, value, () => undefined), at: pointer([key]) });
      continue;
    }
    const noun = entryNoun(model, key);
    const kind = words(noun);
    // The fields of a list's entries and of a parameter are the format's; the keys inside an
    // entry of another map, as the `linear` of a goal, can be names a user gave.
    const byFormat = Array.isArray(value) || key === "parameters";
    const all = entries.map(([index, entry]) => {
      const path = at + pointer([key, index]);
      const id = typeof index === "string" ? index : own(entry, "id");
      // The first entry with an id keeps it as its key; its place is all another one has.
      const isFirst = typeof id === "string" && rows.get(key)?.get(id) === path;
      const place = {
        path,
        key: within + pointer([key, isFirst ? `=${id}` : index]),
        reviewed: reviewId(key, index, entry),
      };
      const read = key === "components" ? readComponent(entry) : null;
      if (read !== null) return componentRow(read, place, types, { component, parameter });
      // A field called `model` names one of `models`, and a connection's end a component's port.
      const link: Link = (id, { field, holder, isKey, parameter: isParameter }) => {
        // A scenario sets parameters by name, and a search varies them.
        const sets = isKey && field === "set" && holder === "scenarios";
        const varies = !isKey && field === "variables" && holder === "search";
        if (isParameter || (key === "experiments" && (sets || varies))) return parameter(id);
        if (isKey) return undefined;
        if (key === "connections") return component(splitEnd(id)?.[0] ?? id);
        // A goal's or a limit's metric is a component's: `till.wait.mean`.
        if (field === "metric" && key !== "links") return component(id.split(".")[0] ?? id);
        return [...rows].find(([list]) => list !== field && singular(list) === field)?.[1].get(id);
      };
      return entryRow(entry, index, { place, kind, types, link, byFormat });
    });
    if (key !== "components") sections.push(...(all.length > 0 ? [{ key, title, rows: all }] : []));
    else {
      for (const type of new Set(all.map((row) => row.kind))) {
        const ofType = all.filter((row) => row.kind === type);
        const called = `${type.charAt(0).toLowerCase()}${type.slice(1)}`;
        sections.push({ key, kind: type, title: `${title}: ${called}`, rows: ofType });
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
  return factOf(words(formatKey), value, link, { field: formatKey });
}

/** A value called `name`, in words, with every row it names, however much of it is written. */
function factOf(name: string, value: unknown, link: Link, place: Place): Fact {
  const names = new Set<string>();
  const noting: Link = (text, at) => {
    const to = link(text, at);
    if (to !== undefined) names.add(to);
    return to;
  };
  return { name, value: said(value, noting, place), names };
}

/** What a row holds of where it is. */
type RowPlace = Pick<Row, "path" | "key" | "reviewed">;

function componentRow(
  item: NonNullable<ReturnType<typeof readComponent>>,
  place: RowPlace,
  types: Types,
  rows: Record<"component" | "parameter", (id: string) => string | undefined>,
): Row {
  const { id, type, params, ui: _, ...rest } = item;
  const settings = own<ComponentType>(types, type)?.settings ?? [];
  const link: Link = (text, { setting, parameter, isKey }) => {
    if (parameter) return rows.parameter(text);
    if (isKey) return undefined;
    const names = setting?.refers_to !== undefined || setting?.kind === "expression";
    return names ? rows.component(text) : undefined;
  };
  const facts = [
    ...Object.entries(rest).map(([name, value]) => fact(name, value, link)),
    ...Object.entries(params).map(([name, value]): Fact => {
      const setting = settings.find((one) => one.name === name);
      const label = setting === undefined ? name : words(setting.name);
      return factOf(label, value, link, { field: name, setting });
    }),
  ];
  return { ...place, id, named: true, kind: typeName(type), facts };
}

/** How much a model inside another holds: a plan's decisions and limits, else its components. */
function heldIn(model: Model): string {
  if (notationOf(own(model, "domain")).canvas !== "plan")
    return plural(components(model).length, "component");
  const count = (key: string) => {
    const entries = own<unknown>(model, key);
    return plural(Array.isArray(entries) ? entries.length : 0, entryNoun(model, key));
  };
  return `${count("variables")} and ${count("constraints")}`;
}

function entryRow(
  entry: unknown,
  index: string | number,
  about: { place: RowPlace; kind: string; types: Types; link: Link; byFormat: boolean },
): Row {
  const { place, kind, types, link, byFormat } = about;
  const id = typeof index === "string" ? index : own(entry, "id");
  const row = {
    ...place,
    id: typeof id === "string" ? id : `${kind} ${Number(index) + 1}`,
    named: typeof id === "string",
    kind,
  };
  if (!isPlain(entry)) return { ...row, facts: [fact("value", entry, link)] };
  const facts: Fact[] = [];
  let inside: Outline | undefined;
  for (const [name, value] of Object.entries(entry)) {
    if (name === "id" && row.named) continue;
    const called = byFormat ? fact(name, value, link) : factOf(name, value, link, { field: name });
    if (isModel(value) && inside === undefined) {
      inside = outlineOf(value, types, place.path + pointer([name]), place.key + pointer([name]));
      const text = `${notationOf(own(value, "domain")).words}, ${heldIn(value)}`;
      facts.push({ ...called, value: [{ text }], names: new Set() });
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
  return rows.filter((row) => row.facts.some(({ names }) => names.has(path)));
}
