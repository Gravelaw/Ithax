/**
 * The parts of a routing model as its screen shows them: depots, stops and vehicles
 * (`docs/specs/domains/routing.md` "In the app"; issue 627), the columns of the places, and the
 * edits that a typed value makes. Pure.
 */
import type { Component, Edit, Model } from "../../../api/types";
import { dayTimeText, dayTimeValue } from "../../../results/display";
import { components, nextId, paramOf, pointer, readNumber, shown, valueAt } from "../../model";
import type { RowKeys } from "../../rows";
import { type Commit, GONE_WHY, LOST_WHY } from "../../waiting";
import { TITLES } from "./titles";

export type Kind = "depot" | "stop" | "vehicle";

const KINDS: readonly string[] = ["depot", "stop", "vehicle"] satisfies Kind[];

/** A component with its place in the list that the session's row keys count. */
export interface Part {
  index: number;
  item: Component;
  /** Whether one before it has its name: an edit names its part, so it would change that one. */
  isShadowed: boolean;
}

/** Every part, in the file's order. */
function parts(model: Model): Part[] {
  const seen = new Set<string>();
  return components(model).map((item, index) => {
    const isShadowed = seen.has(item.id);
    seen.add(item.id);
    return { item, index, isShadowed };
  });
}

/** The parts that are none of the three, as a mistyped type makes them. */
export function strangersOf(model: Model): Part[] {
  return parts(model).filter(({ item }) => !KINDS.includes(item.type));
}

export function partsOf(model: Model, kind: Kind): Part[] {
  return parts(model).filter(({ item }) => item.type === kind);
}

/** A setting shown in a table of places. */
export interface Column {
  setting: string;
  title: string;
  /** What an empty cell means. */
  blank?: string;
  /** Whether its values are short numbers. */
  isShort?: boolean;
  /** Whether a plain number in the file lacks its unit; a typed one is given it. */
  hasUnit?: boolean;
  /** The written value as text, and the value that a typed text stands for. */
  show?: (written: string) => string;
  read: (typed: string) => unknown;
}

const timeOfDay = { blank: "any time", hasUnit: true, show: dayTimeText, read: dayTimeValue };

/** "10" of a time is ten minutes. */
const minutes = (typed: string) => (typeof readNumber(typed) === "number" ? `${typed} min` : typed);

const PLACE: readonly Column[] = [
  { setting: "x", title: TITLES.depot.x, isShort: true, read: readNumber },
  { setting: "y", title: TITLES.depot.y, isShort: true, read: readNumber },
];

/** A rate in what one hour gives: "30" of "30 1/h"; in another unit it is as written. */
const perHour = {
  hasUnit: true,
  show: (written: string) => /^(\S+) 1\/h$/.exec(written)?.[1] ?? written,
  read: (typed: string) => (typeof readNumber(typed) === "number" ? `${typed} 1/h` : typed),
};

export const COLUMNS: Readonly<Record<Kind, readonly Column[]>> = {
  depot: PLACE,
  stop: [
    ...PLACE,
    { setting: "demand", title: TITLES.stop.demand, isShort: true, blank: "0", read: readNumber },
    {
      setting: "service",
      title: TITLES.stop.service,
      blank: "0 min",
      hasUnit: true,
      read: minutes,
    },
    { setting: "earliest", title: TITLES.stop.earliest, ...timeOfDay },
    { setting: "latest", title: TITLES.stop.latest, ...timeOfDay },
  ],
  vehicle: [
    { setting: "count", title: TITLES.vehicle.count, blank: "1", read: readNumber },
    { setting: "capacity", title: TITLES.vehicle.capacity, blank: "no limit", read: readNumber },
    { setting: "speed", title: TITLES.vehicle.speed, ...perHour },
    { setting: "earliest", title: TITLES.vehicle.earliest, ...timeOfDay },
    { setting: "latest", title: TITLES.vehicle.latest, ...timeOfDay },
    {
      setting: "max_time",
      title: "Longest time out",
      blank: "no limit",
      hasUnit: true,
      read: minutes,
    },
    {
      setting: "max_distance",
      title: TITLES.vehicle.max_distance,
      blank: "no limit",
      read: readNumber,
    },
    { setting: "fixed_cost", title: TITLES.vehicle.fixed_cost, blank: "0", read: readNumber },
    { setting: "distance_cost", title: TITLES.vehicle.distance_cost, blank: "1", read: readNumber },
    { setting: "time_cost", title: TITLES.vehicle.time_cost, blank: "0", ...perHour },
  ],
};

const PARAMETER = /^=\s*([a-z][a-z0-9_]*)$/;

/** What a cell shows: the value, or "= rate" for one that a parameter holds. A number whose unit
 * the file leaves out is told from one that has it, and so can be typed again. */
export function cellText(column: Column, component: Component): string {
  const value = valueAt(component.params, [column.setting]);
  const parameter = paramOf(value);
  if (parameter !== null) return `= ${parameter}`;
  const written = shown(value);
  if (column.hasUnit && typeof readNumber(written) === "number") return `${written} (no unit)`;
  return column.show?.(written) ?? written;
}

/** What `typed` does to a setting; `null` when that is nothing. */
export function cellEdits(column: Column, component: Component, typed: string): Edit[] | null {
  const text = typed.trim();
  const path = pointer([column.setting]);
  if (text === "") {
    const isSet = valueAt(component.params, [column.setting]) !== undefined;
    return isSet ? [{ edit: "remove_setting", id: component.id, path }] : null;
  }
  const parameter = PARAMETER.exec(text)?.[1];
  const value = parameter === undefined ? column.read(text) : { $param: parameter };
  return [{ edit: "set_setting", id: component.id, path, value }];
}

export function nameEdits(component: Component, typed: string): Edit[] | null {
  const name = typed.trim();
  if (name === "" || name === component.id) return null;
  return [{ edit: "rename_component", id: component.id, new_id: name }];
}

/** How many ways the tables of a place give, of distance and of time. */
export function waysOf(component: Component): { distances: number; times: number } {
  const count = (name: string) => Object.keys(valueAt(component.params, [name]) ?? {}).length;
  return { distances: count("distance_to"), times: count("time_to") };
}

/** A new part with what it cannot do without: a depot stands at 0, 0, and a vehicle starts at the
 * first depot. Where a stop is, only the user knows. */
export function addEdits(model: Model, kind: Kind): Edit[] {
  const depot = partsOf(model, "depot")[0]?.item.id;
  const params = {
    depot: { x: 0, y: 0 },
    stop: {},
    vehicle: depot === undefined ? {} : { start: depot },
  }[kind];
  return [{ edit: "add_component", id: nextId(model, kind), type: kind, params }];
}

/** A field's change, which waits its turn (`waiting.ts`) and finds its part by the row's key. */
export function partCommit(
  rowKeys: RowKeys,
  { index, item }: Pick<Part, "index" | "item">,
  { place, words, typed, label }: { place: string; words: string; typed: string; label: string },
  change: (component: Component) => Edit[] | null,
): Commit {
  const key = rowKeys.components[index] ?? "";
  return {
    field: { place: `${key} ${place}`, words: `${words} of ${item.id}` },
    typed,
    plan: (model, rowKeys) => {
      const part = parts(model)[rowKeys.components.indexOf(key)];
      const edits = part === undefined || part.isShadowed ? null : change(part.item);
      return edits === null ? null : { kind: "edits", label, edits };
    },
    gone: (_, rowKeys) => {
      if (rowKeys.components.includes(key)) return null;
      return rowKeys.lost.has(key) ? LOST_WHY : GONE_WHY;
    },
  };
}
