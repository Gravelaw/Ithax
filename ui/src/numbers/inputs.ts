/**
 * The numbers a template asks for (spec 4 "Template package", `inputs`; issue 599): what the
 * model holds at each now, and the edit that sets it. Each is found again whenever it is read, as
 * the model may have changed since the template made it: a setting may use a parameter now, a
 * limit may stand at another place in its list, or be gone.
 */
import type { Edit, Model, TemplateInput } from "../api/types";
import {
  components,
  parameterOf,
  paramOf,
  pointer,
  RATE_UNITS,
  readNumber,
  settingEdit,
  shown,
  splitQuantity,
  TIME_UNITS,
  typedQuantity,
  valueAt,
} from "../canvas/model";
import { componentIn } from "../canvas/plans";
import type { Commit } from "../canvas/waiting";
import { GONE_WHY } from "../canvas/waiting";
import { fieldsText } from "../charts/histogram";

/** Where the value goes in an input's label. */
export const BLANK = "…";

type Segments = (string | number)[];

/** Where in the model a value is: a parameter's, a block's setting, or a place of the file. */
type Site =
  | { in: "parameter"; id: string }
  | { in: "block"; id: string; segments: Segments }
  | { in: "model"; segments: Segments };

export interface Held {
  site: Site;
  value: unknown;
  /** The model file's path of the place, whose issues are the input's. */
  path: string;
}

/** The parts of a JSON Pointer; a whole number is a place in a list where it meets one. */
function parts(path: string): string[] {
  return path
    .split("/")
    .slice(1)
    .map((part) => part.replaceAll("~1", "/").replaceAll("~0", "~"));
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** `path` in `model`, an item of a list found by the id it had in the template's own model. */
function followed(path: string, model: Model, original: Model): Segments | null {
  const found: Segments = [];
  let [now, then]: unknown[] = [model, original];
  for (const part of parts(path)) {
    if (!Array.isArray(now)) {
      found.push(part);
      [now, then] = [valueAt(now, [part]), valueAt(then, [part])];
      continue;
    }
    const was = valueAt(then, [Number(part)]);
    const at =
      isRecord(was) && "id" in was
        ? now.findIndex((item) => isRecord(item) && item.id === was.id)
        : Number(part);
    if (now[at] === undefined) return null;
    found.push(at);
    [now, then] = [now[at], was];
  }
  return now === undefined ? null : found;
}

function read(model: Model, site: Site): Held | null {
  if (site.in === "parameter") {
    const value = parameterOf(model, site.id)?.value;
    return value === undefined ? null : { site, value, path: pointer(["parameters", site.id]) };
  }
  if (site.in === "model") {
    const value = valueAt(model, site.segments);
    return value === undefined ? null : { site, value, path: pointer(site.segments) };
  }
  const component = componentIn(model, site.id);
  const value = valueAt(component?.params, site.segments);
  const index = components(model).findIndex((item) => item.id === site.id);
  return value === undefined
    ? null
    : { site, value, path: pointer(["components", index, "params", ...site.segments]) };
}

/** What the model holds at an input's place, or `null` where that is gone. */
export function heldAt(model: Model, original: Model, input: TemplateInput): Held | null {
  const { place } = input;
  if (place.edit === "set_parameter") return read(model, { in: "parameter", id: place.id });
  if (place.edit === "set_path") {
    const segments = followed(place.path, model, original);
    return segments === null ? null : read(model, { in: "model", segments });
  }
  return read(model, { in: "block", id: place.id, segments: parts(place.path) });
}

/** The one number of what is held: itself, a distribution's only one, or the parameter's that it
 * uses; `null` where there is no one number to type. */
export function numberOf(model: Model, held: Held): Held | null {
  const parameter = paramOf(held.value);
  if (parameter !== null) return plain(read(model, { in: "parameter", id: parameter }));
  if (!isRecord(held.value)) return plain(held);
  const keys = Object.keys(held.value).filter((key) => key !== "dist");
  const [key] = keys;
  if (keys.length !== 1 || key === undefined || held.site.in === "parameter") return null;
  const inside = read(model, { ...held.site, segments: [...held.site.segments, key] });
  if (inside === null) return null;
  return paramOf(inside.value) === null ? plain(inside) : numberOf(model, inside);
}

/** What is held, where that is one number or text. */
function plain(held: Held | null): Held | null {
  return typeof held?.value === "number" || typeof held?.value === "string" ? held : null;
}

/** What is held in words, where it is no one number. */
export function heldWords(value: unknown): string {
  if (!isRecord(value)) return shown(value);
  const { data } = value;
  if (isRecord(data)) return `as in ${shown(data.column)} of ${shown(data.file)}`;
  const fields = fieldsText(value);
  return `${shown(value.dist)}${fields === "" ? "" : `, ${fields}`}`;
}

export interface Typed {
  /** The number as text, and its unit with those to choose from, where it has one. */
  text: string;
  unit: string | null;
  units: readonly string[];
}

export function typedOf(value: unknown): Typed {
  for (const units of [TIME_UNITS, RATE_UNITS]) {
    const split = splitQuantity(value, units);
    if (split !== null) return { text: split.number, unit: split.unit, units };
  }
  return { text: shown(value), unit: null, units: [] };
}

function editOf(model: Model, { site }: Held, value: unknown): Edit | null {
  if (site.in === "parameter") return { edit: "set_parameter", id: site.id, value };
  if (site.in === "model") return { edit: "set_path", path: pointer(site.segments), value };
  const component = componentIn(model, site.id);
  return component === undefined ? null : settingEdit(component, site.segments, value);
}

/** The label with `text` in its blank. */
export function filled(input: TemplateInput, text: string): string {
  return input.label.replace(BLANK, () => text);
}

/** The text typed for an input, or the unit picked beside the number that it holds. */
export type Change = { text: string } | { unit: string };

/** The change to an input, made from what the model holds when its turn comes. */
export function inputCommit(original: Model, input: TemplateInput, change: Change): Commit {
  const now = (model: Model): Held | null => {
    const held = heldAt(model, original, input);
    return held === null ? null : numberOf(model, held);
  };
  // A value whose unit could not be read is typed again in the template's.
  const usual = typedOf(now(original)?.value);
  const written = (value: unknown): unknown => {
    const held = typedOf(value);
    if ("unit" in change) return held.unit === null ? value : `${held.text} ${change.unit}`;
    if (typeof value !== "string") return readNumber(change.text);
    const { unit, units } = held.unit === null ? usual : held;
    return unit === null ? change.text.trim() : typedQuantity(change.text, unit, units);
  };
  return {
    field: { place: JSON.stringify(input.place), words: `"${input.label}"` },
    typed: "unit" in change ? change.unit : change.text,
    plan: (model) => {
      const held = now(model);
      if (held === null || ("text" in change && change.text.trim() === "")) return null;
      const value = written(held.value);
      const edit = value === held.value ? null : editOf(model, held, value);
      return edit === null
        ? null
        : { kind: "edits", label: filled(input, shown(value)), edits: [edit] };
    },
    gone: (model) => (now(model) === null ? GONE_WHY : null),
  };
}
