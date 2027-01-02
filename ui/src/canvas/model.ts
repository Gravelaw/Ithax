/**
 * Reading a `process` model for the Canvas, and building the edits of its actions. Nothing
 * here judges the model: validation is the service's (spec 1 "Validation"), and the issues
 * shown are the service's own.
 */

import type {
  Component,
  ComponentType,
  Connection,
  Edit,
  Experiment,
  Issue,
  Model,
  Parameter,
  SettingDescription,
} from "../api/types";
import type { Box } from "./graph/box";
import { hasOwn, own } from "./own";

/** The palette's groups and the block shapes (`docs/design/design-system.md` "Block styles"). */
export type Category = "flow" | "work" | "resource" | "other";

export const GROUPS: readonly { category: Category; label: string; types: readonly string[] }[] = [
  {
    category: "flow",
    label: "Flow",
    types: ["source", "sink", "delay", "assign", "measure", "branch"],
  },
  {
    category: "work",
    label: "Work",
    types: ["server", "queue", "batch", "unbatch", "assemble", "store"],
  },
  {
    category: "resource",
    label: "Resources",
    types: ["resource_pool", "schedule", "opening_hours", "failure"],
  },
];

export function categoryOf(type: string): Category {
  return GROUPS.find((group) => group.types.includes(type))?.category ?? "other";
}

/** The block size that the places in a model are for; the drawing may be larger (`GraphNotation.spread`). */
export const BLOCK_WIDTH = 176;
export const BLOCK_HEIGHT = 64;
export const GRID = 8;

/*
 * The parts of a model, as the Canvas reads them. A file edited by hand can hold anything the
 * schema refuses (E100) at any place, and the Canvas still opens to list its problems (issue
 * 751), so every screen reads the parts here, where each is what its type says: an entry with
 * no text to name it by is left out, and a field of the wrong kind reads as if it were absent.
 */

function isPlain(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Reads a list by `read`, which gives `null` for an entry to leave out. A list in order is
 * given as it is; what is made of another is kept, so that a drawing sees the same objects. */
function reader<T extends object>(read: (entry: unknown) => T | null): (list: unknown) => T[] {
  const kept = new WeakMap<unknown[], T[]>();
  return (list) => {
    if (!Array.isArray(list)) return [];
    const known = kept.get(list);
    if (known !== undefined) return known;
    const found = list.map(read);
    const inOrder = found.every((entry, index) => entry !== null && entry === list[index]);
    const parts = inOrder ? list : found.filter((entry) => entry !== null);
    kept.set(list, parts);
    return parts;
  };
}

/** A component as it can be drawn, itself when all its fields are of their kinds; `null` when
 * it has no id. A type that is not text is "unknown", which no engine has. */
export function readComponent(entry: unknown): Component | null {
  if (!isPlain(entry) || typeof entry.id !== "string") return null;
  const { id, type, params, label, ui, ...rest } = entry;
  const labelled = label === undefined || typeof label === "string";
  const placed = ui === undefined || isPlain(ui);
  if (typeof type === "string" && isPlain(params) && labelled && placed) {
    return entry as unknown as Component;
  }
  return {
    ...rest,
    id,
    type: typeof type === "string" ? type : "unknown",
    params: isPlain(params) ? params : {},
    ...(labelled && label !== undefined ? { label } : {}),
    ...(isPlain(ui) ? { ui } : {}),
  };
}

const readComponents = reader(readComponent);

const readConnections = reader((entry) =>
  isPlain(entry) && typeof entry.from === "string" && typeof entry.to === "string"
    ? (entry as unknown as Connection)
    : null,
);

const readExperiments = reader((entry) =>
  isPlain(entry) && typeof entry.id === "string" ? (entry as Experiment) : null,
);

export function components(model: Model | null): Component[] {
  return readComponents(model?.components);
}

export function connections(model: Model | null): Connection[] {
  return readConnections(model?.connections);
}

/** The experiments that have an id; `/experiments/<n>` counts the model's own list. */
export function experiments(model: Model | null): Experiment[] {
  return readExperiments(model?.experiments);
}

/** The file's own list of experiments, whatever its entries are: `/experiments/<n>` counts it. */
export function experimentEntries(model: Model | null): unknown[] {
  const listed: unknown = model?.experiments;
  return Array.isArray(listed) ? listed : [];
}

/** Changes the parameters that `model` holds, in place; none where it holds no object of them. */
export function changeParameters(
  model: Model,
  change: (held: Record<string, unknown>) => Record<string, unknown>,
): void {
  const map: unknown = model.parameters;
  if (typeof map === "object" && map !== null && !Array.isArray(map))
    model.parameters = change(map as Record<string, unknown>) as NonNullable<Model["parameters"]>;
}

/** The parameters that are objects, by id. */
export function parameters(model: Model | null): [string, Parameter][] {
  const map: unknown = model?.parameters;
  if (!isPlain(map)) return [];
  return Object.entries(map).filter((entry): entry is [string, Parameter] => isPlain(entry[1]));
}

/** The parameter `id`, when the model has it and it is an object. */
export function parameterOf(model: Model | null, id: string): Parameter | undefined {
  const found: unknown = own(model?.parameters, id);
  return isPlain(found) ? (found as unknown as Parameter) : undefined;
}

/** Every name the parameters hold, those left out of `parameters` too: none is free to use. */
export function parameterNames(model: Model | null): string[] {
  const map: unknown = model?.parameters;
  return isPlain(map) ? Object.keys(map) : [];
}

/**
 * `<type>_<n>` with `n` one more than the highest number any component id of that form
 * uses (owner review choice 5), so a deleted block's id is not given to the next one.
 */
export function nextId(model: Model, type: string): string {
  const pattern = new RegExp(`^${type.replace(/[^a-z0-9_]/g, "")}_(\\d+)$`);
  let highest = 0;
  for (const component of components(model)) {
    const found = pattern.exec(component.id);
    if (found) highest = Math.max(highest, Number(found[1]));
  }
  return `${type}_${highest + 1}`;
}

export function snap(value: number): number {
  return Math.round(value / GRID) * GRID;
}

export interface Point {
  x: number;
  y: number;
}

/** The place that `ui`, or a place kept inside one, holds; `undefined` when it holds none. */
export function pointAt(ui: unknown): Point | undefined {
  const x = own(ui, "x");
  const y = own(ui, "y");
  return typeof x === "number" && typeof y === "number" ? { x, y } : undefined;
}

/** A component's position: its `ui` when it holds one, else a place in a grid by order. */
export function positionOf(component: Component, index: number): Point {
  const held = pointAt(component.ui);
  if (held) return held;
  return { x: 40 + (index % 4) * 224, y: 40 + Math.floor(index / 4) * 120 };
}

/** The edit that places a component, keeping any other key its `ui` holds. */
export function moveEdit(component: Component, to: Point): Edit {
  return { edit: "set_ui", id: component.id, ui: { ...(component.ui ?? {}), x: to.x, y: to.y } };
}

/** `set_ui` for each moved block, from its `ui` in `model` (the model a write is sent on). */
export function movesIn(model: Model, positions: ReadonlyMap<string, Point>): Edit[] {
  const edits: Edit[] = [];
  for (const [id, at] of positions) {
    const component = components(model).find((item) => item.id === id);
    if (component) edits.push(moveEdit(component, at));
  }
  return edits;
}

const FAR: ReadonlyMap<string, string> = new Map([
  ["from", "to"],
  ["to", "from"],
]);

/** What the other end of a flow or a transition is set to, for a setting that is an end: no line
 * runs from an item to itself, so it is not offered. */
export function farEnd(component: Component, setting: string): unknown {
  const far = FAR.get(setting);
  return far === undefined ? undefined : own(component.params, far);
}

/** The id of the side panel's field for a setting of a component. */
export const fieldOf = (component: string, segments: readonly (string | number)[]): string =>
  `field-${component}${pointer(segments)}`;

type Size = Pick<Box, "width" | "height">;

/** Where a new item goes when added from the keyboard: down 24 px until it overlaps none. */
export function freePlace(placed: Iterable<Box>, centre: Point, { width, height }: Size): Point {
  const others = [...placed];
  let at = { x: snap(centre.x - width / 2), y: snap(centre.y - height / 2) };
  const overlaps = ({ x, y }: Point) =>
    others.some(
      (other) =>
        x < other.x + other.width &&
        other.x < x + width &&
        y < other.y + other.height &&
        other.y < y + height,
    );
  for (let tries = 0; tries < 1000 && overlaps(at); tries += 1) at = { ...at, y: at.y + 24 };
  return at;
}

/** A connection end, split at its first dot (spec 1). */
export function splitEnd(end: string): [string, string] | null {
  const dot = end.indexOf(".");
  if (dot <= 0 || dot === end.length - 1) return null;
  return [end.slice(0, dot), end.slice(dot + 1)];
}

/** A component's ports: its type's inputs and outputs, a branch's routes as outputs and an
 * assemble's parts as inputs. */
export function portsOf(
  component: Component,
  type: ComponentType | undefined,
): { inputs: string[]; outputs: string[] } {
  if (type === undefined) return { inputs: [], outputs: [] };
  let outputs = type.outputs;
  if (type.outputs_from !== null) {
    const listed = own(component.params, type.outputs_from);
    outputs = Array.isArray(listed)
      ? listed.filter((item): item is string => typeof item === "string")
      : [];
  }
  let inputs = type.inputs;
  if (type.inputs_from) {
    // An assemble's input ports are the keys of its `parts` (issue 354).
    const parts = own(component.params, type.inputs_from);
    inputs =
      typeof parts === "object" && parts !== null && !Array.isArray(parts)
        ? Object.keys(parts)
        : [];
  }
  return { inputs, outputs };
}

/** What kind of reference line a setting draws (`design-system.md` "Line styles"). */
export type ReferenceKind = "pool" | "repair" | "schedule" | "failure";

export interface Reference {
  /** The resource block the line starts at, and the block it names. */
  from: string;
  to: string;
  kind: ReferenceKind;
}

/** A server's `pool` and `pools`, a `failure`'s `repair_pool`, a `schedule`'s or `failure`'s `target`
 * and each of the `targets` of `opening_hours`, where both blocks exist. */
export function references(model: Model): Reference[] {
  const all = components(model);
  const ids = new Set(all.map((component) => component.id));
  const found: Reference[] = [];
  for (const component of all) {
    const { pool, pools } = component.params;
    const taken = component.type === "server" ? [pool, ...Object.keys(pools ?? {})] : [];
    for (const from of new Set(taken)) {
      if (typeof from === "string" && ids.has(from)) {
        found.push({ from, to: component.id, kind: "pool" });
      }
    }
    const { target, repair_pool } = component.params;
    if (component.type === "failure" && typeof repair_pool === "string" && ids.has(repair_pool)) {
      found.push({ from: repair_pool, to: component.id, kind: "repair" });
    }
    if (
      (component.type === "schedule" || component.type === "failure") &&
      typeof target === "string" &&
      ids.has(target)
    ) {
      found.push({ from: component.id, to: target, kind: component.type });
    }
    for (const opened of openedBy(component)) {
      if (ids.has(opened)) found.push({ from: component.id, to: opened, kind: "schedule" });
    }
  }
  return found;
}

/** The blocks that an `opening_hours` block names, each once; none for any other block. */
export function openedBy({ type, params }: Component): string[] {
  const targets = type === "opening_hours" ? params.targets : [];
  const names = Array.isArray(targets) ? targets : [];
  return [...new Set(names.filter((name): name is string => typeof name === "string"))];
}

/** The component an issue is about: by its `path` (`/components/<i>`), else its `component`. */
export function issueComponent(issue: Issue, model: Model | null): string | null {
  const found = /^\/components\/(\d+)(\/|$)/.exec(issue.path);
  if (found) {
    // By the file's own list, which counts the entries the Canvas leaves out.
    const component = readComponent(valueAt(model?.components, [Number(found[1])]));
    if (component) return component.id;
  }
  return issue.component;
}

/** The issues of each component (`issueComponent`), read once for all of them: a model can have
 *  thousands of both (issue 752). */
export function issuesByComponent(issues: Issue[], model: Model | null): Map<string, Issue[]> {
  return grouped(issues, (issue) => issueComponent(issue, model));
}

/** The issues of each component by its place in `components`, for a file in which two have one
 * name; one that names no place is the first's of its name. */
export function issuesByPlace(issues: Issue[], model: Model | null): Map<number, Issue[]> {
  const drawn = components(model);
  const list: unknown = model?.components;
  let read = 0;
  // An entry that cannot be read has no place among the ones drawn.
  const places = (Array.isArray(list) ? list : []).map((entry) =>
    readComponent(entry) === null ? null : read++,
  );
  return grouped(issues, (issue) => {
    const at = /^\/components\/(\d+)(?:\/|$)/.exec(issue.path)?.[1];
    if (at !== undefined) return places[Number(at)] ?? null;
    const named = drawn.findIndex(({ id }) => id === issue.component);
    return named < 0 ? null : named;
  });
}

/** The parameter an issue is about: `/parameters/<id>` and what is inside it. */
export function issueParameter(issue: Issue): string | null {
  const found = /^\/parameters\/([^/]+)/.exec(issue.path)?.[1];
  return found?.replace(/~1/g, "/").replace(/~0/g, "~") ?? null;
}

/** The issues of each parameter, read once for all of them. */
export function issuesByParameter(issues: Issue[]): Map<string, Issue[]> {
  return grouped(issues, issueParameter);
}

function grouped<Key>(issues: Issue[], key: (issue: Issue) => Key | null): Map<Key, Issue[]> {
  const found = new Map<Key, Issue[]>();
  for (const issue of issues) {
    const of = key(issue);
    if (of === null) continue;
    const listed = found.get(of);
    if (listed === undefined) found.set(of, [issue]);
    else listed.push(issue);
  }
  return found;
}

/** The setting an issue points at inside a component's `params`: `/service/mean`, or null. */
export function issueSetting(issue: Issue): string | null {
  const found = /^\/components\/\d+\/params(\/.*)$/.exec(issue.path);
  return found?.[1] ?? null;
}

/** One of a list's entries named in the singular: "pieces" "piece", "classes" "class". */
export function singular(name: string): string {
  // What a shop has several of in its opening hours (issue 823).
  if (/^hours$/i.test(name)) return name.startsWith("H") ? "Opening" : "opening";
  if (/(series|species)$/.test(name)) return name;
  if (name.length > 3 && name.endsWith("ies")) return `${name.slice(0, -3)}y`;
  // "classes", "boxes", "matches"; not "cases" or "sizes", whose e is the word's own.
  if (/(ss|x|zz|ch|sh)es$/.test(name)) return name.slice(0, -2);
  return name.endsWith("s") && !name.endsWith("ss") && name.length > 1 ? name.slice(0, -1) : name;
}

/**
 * A place in `root` in plain words, not a JSON pointer (issue 264, M10-53): its parts from
 * the innermost out, joined by "of", as "unit_cost of tables". An entry of a list `root`
 * holds is named by its place, "capacity of shift 1"; every key is as written, since a user
 * may have named it ("product_types of sets", "2 of parts"). Where `root` holds nothing
 * there, a number is read as a place. The pointer stays `pointer(segments)`. A block's
 * settings, whose first part is a name from the component type, use `settingPlaceWords`.
 */
export function placeWords(root: unknown, segments: readonly (string | number)[]): string {
  return wordsOf(root, segments, false);
}

/**
 * `placeWords` within a block's `params`: the first part is a setting's name from the
 * component type, so it is put in words ("time to repair"); every later key is as written
 * (three reviews of pull request 521).
 */
export function settingPlaceWords(params: unknown, segments: readonly (string | number)[]): string {
  return itemTypeWords(segments) ?? wordsOf(params, segments, true);
}

/** A place in the item types of a server or a sink (issue 1164): "mean of the service time of
 * cake", "set-up time of cake after bread"; `null` outside them. */
function itemTypeWords(segments: readonly (string | number)[]): string | null {
  const [setting, part, name, field, ...rest] = segments.map(String);
  if (setting !== "types" || part === undefined) return null;
  const inner = (place: string, more: readonly string[]) => [...more].reverse().concat(place);
  if (part !== "each") {
    const more = [name, field, ...rest].filter((one) => one !== undefined);
    const place = part === "setup" ? "set-up time of the item types" : `${part} of the item types`;
    return inner(place, more).join(" of ");
  }
  if (name === undefined) return "list of item types";
  if (field === undefined) return `item type ${name}`;
  if (field === "setup_after") {
    const [earlier, ...more] = rest;
    const after = earlier === undefined ? "after another type" : `after ${earlier}`;
    return inner(`set-up time of ${name} ${after}`, more).join(" of ");
  }
  const what = { equals: "number", service: "service time", setup: "set-up time" }[field] ?? field;
  return inner(`${what} of ${name}`, rest).join(" of ");
}

function wordsOf(
  root: unknown,
  segments: readonly (string | number)[],
  settingFirst: boolean,
): string {
  const parts: string[] = [];
  let here = root;
  segments.forEach((segment, at) => {
    const text = String(segment);
    const list = parts.at(-1);
    // Where nothing is held to read (a block renamed or removed since), a number after a
    // name is taken as a place too, "shift 1", never the 0-based index.
    const listed = Array.isArray(here) || here === undefined || here === null;
    if (listed && list !== undefined && /^\d+$/.test(text)) {
      parts[parts.length - 1] = `${singular(list)} ${Number(text) + 1}`;
    } else parts.push(at === 0 && settingFirst ? text.replace(/_/g, " ") : text);
    here = valueAt(here, [segment]);
  });
  return parts.reverse().join(" of ");
}

/** A block's setting in plain words, ending in the block: "mean of service of till". */
export function settingWords(
  component: { id: string; params?: unknown },
  segments: readonly (string | number)[],
): string {
  return `${settingPlaceWords(component.params, segments)} of ${component.id}`;
}

/** JSON Pointer tokens (RFC 6901). */
export function pointer(segments: readonly (string | number)[]): string {
  return segments
    .map((segment) => `/${String(segment).replace(/~/g, "~0").replace(/\//g, "~1")}`)
    .join("");
}

export function valueAt(root: unknown, segments: readonly (string | number)[]): unknown {
  let value: unknown = root;
  for (const segment of segments) {
    if (Array.isArray(value)) value = value[Number(segment)];
    else if (typeof value === "object" && value !== null) value = own(value, String(segment));
    else return undefined;
  }
  return value;
}

function nest(segments: readonly (string | number)[], value: unknown): unknown {
  let nested = value;
  for (const segment of [...segments].reverse()) {
    nested = typeof segment === "number" ? [nested] : { [segment]: nested };
  }
  return nested;
}

/**
 * The `set_setting` that puts `value` at `segments` inside a component's `params`. Every
 * segment but the last must exist (spec 3 "Model edits"), so the edit is sent at the first
 * segment that is missing, holding the rest.
 */
export function settingEdit(
  component: Component,
  segments: readonly (string | number)[],
  value: unknown,
): Edit {
  let depth = 0;
  let here: unknown = component.params;
  while (depth < segments.length - 1) {
    const next = valueAt(here, [segments[depth] as string | number]);
    if (typeof next !== "object" || next === null) break;
    here = next;
    depth += 1;
  }
  return {
    edit: "set_setting",
    id: component.id,
    path: pointer(segments.slice(0, depth + 1)),
    value: nest(segments.slice(depth + 1), value),
  };
}

const NUMBER = /^-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?$/;

/** Whether `value`, read from `typed`, is written as another whole number than the one typed. */
function isRounded(typed: string, value: number): boolean {
  if (!/^-?[0-9]+$/.test(typed) || Number.isSafeInteger(value)) return false;
  return String(value) !== typed && BigInt(value) !== BigInt(typed);
}

/**
 * A typed number, read by spec 1's number grammar; text that is not one is sent as it was
 * typed, so the service, not the interface, says what is wrong with it.
 */
export function readNumber(text: string): unknown {
  const trimmed = text.trim();
  if (NUMBER.test(trimmed)) {
    const value = Number(trimmed);
    // A whole number that the browser would round (issue 873) is sent as typed, too.
    if (Number.isFinite(value) && !isRounded(trimmed, value)) return value;
  }
  return text;
}

export const TIME_UNITS = ["s", "min", "h", "d"] as const;

/** `"2 min"` as number text and unit; `null` for anything else. */
export function splitQuantity(
  value: unknown,
  units: readonly string[] = TIME_UNITS,
): { number: string; unit: string } | null {
  if (typeof value !== "string") return null;
  const space = value.indexOf(" ");
  if (space <= 0 || value.indexOf(" ", space + 1) >= 0) return null;
  const unit = value.slice(space + 1);
  return units.includes(unit) ? { number: value.slice(0, space), unit } : null;
}

/** The units a rate is typed in, per hour first, with their words (issue 424). */
export const RATE_UNITS = ["1/h", "1/min", "1/s", "1/d"] as const;

/** A unit as its menu shows it: `1/h` as "per hour", a time unit as it is. */
export function unitLabel(unit: string): string {
  const per: Record<string, string> = { s: "second", min: "minute", h: "hour", d: "day" };
  const of = unit.startsWith("1/") ? per[unit.slice(2)] : undefined;
  return of === undefined ? unit : `per ${of}`;
}

/** What a unit is typed as, beside its symbol, for a time; a rate is "per" or "/" one. */
const TYPED_UNITS: Readonly<Record<string, string>> = {
  s: "s sec secs second seconds",
  min: "min mins minute minutes",
  h: "h hr hrs hour hours",
  d: "d day days",
};

/** A typed number, then what is written after it: a word, or `/h` or `1/h` for a rate. */
const TYPED_QUANTITY = /^([+-]?\d*\.?\d+(?:e[+-]?\d+)?)\s*((?:(?:1\s*)?\/|[a-z]).*)$/i;

/**
 * What a field with a unit menu writes for the text typed in it (issue 597): "3" takes the
 * menu's unit, and "3 min", "3min", "3 minutes" and "30 per hour" their own. A unit that is not
 * one of `units` is sent as it was typed, so that the service says what is wrong.
 */
export function typedQuantity(text: string, unit: string, units: readonly string[]): string {
  const typed = text.trim();
  // A plain number first: the "e3" of 1e3 is not a unit.
  const found = typeof readNumber(typed) === "number" ? null : TYPED_QUANTITY.exec(typed);
  if (found === null) return `${typed} ${unit}`;
  const said = (found[2] ?? "").toLowerCase();
  const rate = /^(?:(?:1\s*)?\/|per\s)\s*(.*)$/.exec(said);
  const word = rate?.[1] ?? said;
  const symbol = TIME_UNITS.find((name) => TYPED_UNITS[name]?.split(" ").includes(word));
  const own = rate === null ? symbol : `1/${symbol}`;
  return own !== undefined && units.includes(own) ? `${found[1]} ${own}` : typed;
}

/**
 * The unit a time that has no value is offered in (issue 597): that of the last time in the
 * list of the model's blocks, or minutes.
 */
export function offeredTimeUnit(model: Model | null): string {
  for (const component of [...components(model)].reverse()) {
    const unit = lastTimeUnit(component.params);
    if (unit !== null) return unit;
  }
  return "min";
}

function lastTimeUnit(value: unknown): string | null {
  if (typeof value === "string") {
    const split = splitQuantity(value);
    return split !== null && typeof readNumber(split.number) === "number" ? split.unit : null;
  }
  if (typeof value !== "object" || value === null) return null;
  for (const held of Object.values(value).reverse()) {
    const unit = lastTimeUnit(held);
    if (unit !== null) return unit;
  }
  return null;
}

/** `{"$param": id}`'s id, or null. */
export function paramOf(value: unknown): string | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const keys = Object.keys(value);
  const id = (value as Record<string, unknown>).$param;
  return keys.length === 1 && typeof id === "string" ? id : null;
}

/** A value as one line of text, for the type line and summaries. */
export function shown(value: unknown): string {
  if (value === undefined) return "";
  const param = paramOf(value);
  if (param !== null) return param;
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

/** The unit of a model's `time_unit`, which its rates are read in (spec 5); `null` where it has
 * none. */
export function timeUnit(model: Model): string | null {
  return hasOwn(model, "time_unit") ? shown(own(model, "time_unit")) : null;
}

/** With a capital, to begin a heading: "Block" of "block". */
export function titled(noun: string): string {
  return `${noun.charAt(0).toUpperCase()}${noun.slice(1)}`;
}

/** A block type in words, as the interface shows it: `resource_pool` → "Resource pool" (#91). */
export function typeName(type: string): string {
  return words(type);
}

/** The block's type line: the type and one key setting (`design-system.md` "Block styles"). */
export function typeLine(component: Component): string {
  const type = typeName(component.type);
  const params = component.params;
  if (component.type === "measure") {
    const { value, since } = params;
    const measured = [
      ...(value === undefined ? [] : [shown(value)]),
      ...(since === undefined ? [] : [`time since ${shown(since)}`]),
    ];
    return [type, measured.join(", ") || "count"].join(" · ");
  }
  if (component.type === "opening_hours") {
    const count = openedBy(component).length;
    return count === 0 ? type : `${type} · ${count} ${count === 1 ? "block" : "blocks"}`;
  }
  if (component.type === "assign") {
    const names = Object.keys(own<object>(params, "set") ?? {});
    return names.length === 0 ? type : `${type} · ${names.join(", ")}`;
  }
  const key: Record<string, string> = {
    source: "interarrival",
    server: "capacity",
    delay: "time",
    queue: "capacity",
    batch: "size",
    store: "initial",
    resource_pool: "capacity",
    schedule: "target",
    failure: "target",
    branch: "rule",
  };
  const name = own<string>(key, component.type);
  const value = name === undefined ? undefined : own(params, name);
  if (name === undefined || value === undefined) return type;
  if (component.type === "source" && typeof value === "object" && value !== null) {
    const mean = (value as Record<string, unknown>).mean;
    if (mean !== undefined) return `${type} · every ${shown(mean)}`;
    return `${type} · ${shown((value as Record<string, unknown>).dist)}`;
  }
  if (typeof value === "object" && value !== null && paramOf(value) === null) {
    return `${type} · ${shown((value as Record<string, unknown>).dist ?? name)}`;
  }
  // A rule is one of a few words, which say enough by themselves beside the routes' names.
  if (component.type === "branch") return `${type} · ${shown(value).replace(/_/g, " ")}`;
  const joiner = paramOf(value) !== null ? " = " : " ";
  return `${type} · ${name}${joiner}${shown(value)}`;
}

/** The fields of each spec 1 distribution, and whether each is a time. */
export const DISTRIBUTIONS: Record<string, readonly { name: string; time: boolean }[]> = {
  constant: [{ name: "value", time: true }],
  exponential: [{ name: "mean", time: true }],
  uniform: [
    { name: "min", time: true },
    { name: "max", time: true },
  ],
  triangular: [
    { name: "min", time: true },
    { name: "mode", time: true },
    { name: "max", time: true },
  ],
  normal: [
    { name: "mean", time: true },
    { name: "sd", time: true },
  ],
  lognormal: [
    { name: "mean", time: true },
    { name: "sd", time: true },
  ],
  weibull: [
    { name: "shape", time: false },
    { name: "scale", time: true },
  ],
  empirical: [],
};

/** Words for a setting's name: `queue_capacity` → "Queue capacity". */
export function words(name: string): string {
  const text = name.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const isFilled = (value: unknown): boolean =>
  typeof value === "string" ||
  (typeof value === "object" && value !== null && Object.keys(value).length > 0);

const takesUnits = ({ pool, pools }: Record<string, unknown>): boolean =>
  isFilled(pool) || isFilled(pools);

/** When a setting that builds on others has something to say (issues 924 and 1180). */
type Asks = (params: Record<string, unknown>, model: Model) => boolean;
const HAS_A_SAY: ReadonlyMap<string, Asks> = new Map<string, Asks>([
  // One unit of one pool is the short way to say what `pools` says.
  ["pool", ({ pools }) => !isFilled(pools)],
  ["pools", (_, model) => components(model).some(({ type }) => type === "resource_pool")],
  ["keep", takesUnits],
  ["release_at_end", takesUnits],
  ["repair_pool", (_, model) => components(model).some(({ type }) => type === "resource_pool")],
  ["repair_first", ({ repair_pool }) => isFilled(repair_pool)],
  ["interrupts", ({ discipline }) => discipline === "priority"],
  [
    "give_back",
    (own, model) => components(model).some(({ params }) => params !== own && isFilled(params.keep)),
  ],
]);

/**
 * Whether the panel shows a setting: not one where there is nothing to choose, and not one that belongs to another choice of the setting
 * its `required_when` names (a branch's `weights` under the `attribute` rule; issue 427),
 * unless it holds a value, which stays in view to be seen and cleared.
 */
export function isShown(
  setting: SettingDescription,
  params: Record<string, unknown>,
  model?: Model,
): boolean {
  if (model !== undefined && params[setting.name] === undefined) {
    if (!(HAS_A_SAY.get(setting.name)?.(params, model) ?? true)) return false;
  }
  const when = setting.required_when;
  if (when === undefined || params[setting.name] !== undefined) return true;
  const chosen = params[when[0]];
  return chosen === undefined || chosen === when[1];
}

/** Whether a setting is required now (`required`, or `required_when` its condition holds). */
export function isRequired(setting: SettingDescription, params: Record<string, unknown>): boolean {
  if (setting.required) return true;
  const when = setting.required_when;
  return when !== undefined && params[when[0]] === when[1];
}

/** The parameters a search can vary: those with both a `min` and a `max` (spec 1). */
export function searchable(model: Model): string[] {
  return parameters(model)
    .filter(([, parameter]) => parameter.min !== undefined && parameter.max !== undefined)
    .map(([name]) => name);
}

/** The parameters that the search of `experiment` changes: those it names, else every one it can
 * (spec 1 "Experiments"); none without a search. */
export function searchedBy(model: Model, experiment: Experiment | undefined): string[] {
  const search = own<{ variables?: unknown }>(experiment, "search");
  if (search === undefined) return [];
  if (!Array.isArray(search?.variables)) return searchable(model);
  return search.variables.filter((name): name is string => typeof name === "string");
}

export interface Scenario {
  id: string;
  set: Record<string, unknown>;
}

/** The scenarios of an experiment that a screen can show. */
export function scenariosOf(experiment: Experiment | undefined): Scenario[] {
  const listed = experiment?.scenarios;
  if (!Array.isArray(listed)) return [];
  return listed.filter(
    (item): item is Scenario =>
      typeof item === "object" &&
      item !== null &&
      typeof (item as Scenario).id === "string" &&
      typeof (item as Scenario).set === "object" &&
      (item as Scenario).set !== null &&
      !Array.isArray((item as Scenario).set),
  );
}
