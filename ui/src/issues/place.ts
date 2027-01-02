/**
 * Where a model's issue is, in the words of the screen that shows it: "mean of service of till",
 * not `/components/1/params/service/mean` (issue 596). Fields have their labels' words, and what a
 * model lists the nouns of its notation: a plan has decisions and limits.
 */
import type { Model } from "../api/types";
import { settingWords, shown, titled, valueAt } from "../canvas/model";
import { notationOf, nounOf } from "../canvas/notations/registry";
import { fieldsOf } from "../experiment/experiment";

export type Segments = readonly string[];

/** The parts of an issue's path (a JSON pointer, RFC 6901). */
export function partsOf(path: string): string[] {
  return path
    .split("/")
    .slice(1)
    .map((part) => part.replace(/~1/g, "/").replace(/~0/g, "~"));
}

const PARAMETER: ReadonlyMap<string, string> = new Map([
  ["value", "value"],
  ["min", "Min"],
  ["max", "Max"],
  ["unit", "unit"],
  ["type", "type"],
]);

/** A field of an entry of a list of the model, by the name that its screen gives it. */
const ENTRY: ReadonlyMap<string, string> = new Map([
  ["id", "name"],
  ["metric", "metric"],
  ["sense", "goal"],
  ["value", "value"],
  ["op", "sign"],
  ["rhs", "amount"],
  ["lower", "lower bound"],
  ["upper", "upper bound"],
  ["type", "type"],
]);

const SEARCH: ReadonlyMap<string, string> = new Map([
  ["objective", "objective of the search"],
  ["budget", "budget of the search"],
  ["replications", "repeat runs each of the search"],
  ["indifference_zone", "indifference zone of the search"],
]);

/** The settings of a block that hold a value for each name that the user gave. */
const KEYED: ReadonlySet<string> = new Set(["attributes", "initial", "matches", "set"]);

/** The name that the model gives the entry of `list` at `index`, else its place in the list. */
function nameIn(model: Model | null, list: string, index: string): string {
  const id = valueAt(model, [list, index, "id"]);
  return typeof id === "string" && id !== "" ? id : String(Number(index) + 1);
}

function inExperiment(model: Model | null, [index = "", key, ...rest]: Segments): string | null {
  const experiment = nameIn(model, "experiments", index);
  if (key === "scenarios") {
    const at = ["experiments", index, "scenarios", rest[0] ?? "", "id"];
    const option = shown(valueAt(model, at)) || String(Number(rest[0]) + 1);
    if (rest[1] === "set" && rest[2] !== undefined)
      return `value of ${rest[2]} in the scenario ${option}`;
    return `name of the scenario ${option}`;
  }
  if (key === "search") return SEARCH.get(rest[0] ?? "") ?? null;
  if (key === undefined || rest.length > 0) return null;
  if (key === "id") return `name of the experiment ${experiment}`;
  const field = model === null ? undefined : fieldsOf(model).find((one) => one.key === key);
  return field === undefined ? null : `${field.label} of ${experiment}`;
}

/** The place in words, to stand in a sentence; `null` where the screens have no word for it. */
export function placeOf(
  model: Model | null,
  path: string,
  component: string | null = null,
): string | null {
  const [list = "", first, ...rest] = partsOf(path);
  if (first === undefined) return null;
  if (list === "components") {
    // Without the model, as for a run's own warnings, the issue still names its block.
    const id = component ?? nameIn(model, list, first);
    if (rest[0] !== "params" || rest.length < 2) return rest[0] === "id" ? `id of ${id}` : id;
    const [, setting = "", key = ""] = rest;
    // A key of these is a name the user gave, which never begins the words.
    if (rest.length === 3 && setting === "conditions") return `condition of ${key} in ${id}`;
    if (rest.length === 3 && setting === "weights") return `weight of ${key} in ${id}`;
    if (rest.length === 3 && KEYED.has(setting)) return `value of ${key} in ${setting} of ${id}`;
    if (rest.length === 2) {
      const { titleOf } = notationOf(model?.domain);
      const title = titleOf?.(valueAt(model, [list, first, "type"]), setting);
      // In quotes: "Not before" or "How many" would run into the sentence.
      if (title !== undefined) return `"${title}" of ${id}`;
    }
    return settingWords({ id, params: valueAt(model, [list, first, "params"]) }, rest.slice(1));
  }
  if (list === "parameters") {
    const field = PARAMETER.get(rest[0] ?? "");
    return field === undefined ? `parameter ${first}` : `${field} of ${first}`;
  }
  if (list === "experiments") return inExperiment(model, [first, ...rest]);
  if (list === "objective") {
    return first === "linear" && rest[0] !== undefined
      ? `number of ${rest[0]} in the goal`
      : "goal";
  }
  if (list === "sets") {
    return rest[0] === undefined || rest[0] === "alias"
      ? `set ${first}`
      : `name of member ${Number(rest[0]) + 1} of ${first}`;
  }
  if (list === "tables") {
    const names = rest.slice(1);
    if (rest[0] !== "values" || names.length === 0) return `table ${first}`;
    return `number of ${first} for ${names.join(", ")}`;
  }
  if (list !== "variables" && list !== "constraints" && list !== "objectives") return null;
  const entry = `${nounOf(model?.domain, list)} ${nameIn(model, list, first)}`;
  if (rest[0] === "linear" && rest[1] !== undefined) return `number of ${rest[1]} in the ${entry}`;
  const field = ENTRY.get(rest[0] ?? "");
  return field === undefined ? `the ${entry}` : `${field} of the ${entry}`;
}

/** A place that begins a sentence: a name stays as written, since a capital would change it. */
export function opening(place: string): string {
  return / |^goal$/.test(place) ? titled(place) : place;
}
