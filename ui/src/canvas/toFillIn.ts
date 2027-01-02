/**
 * "To fill in" (spec 3 "Canvas behaviour"; issue 600, option A): a required setting that the file
 * does not hold is asked for calmly, and is not shown as an error. It is told from the issues of
 * the last validation alone, and nothing of it is saved. The service still reports the errors.
 *
 * After a first press of Run the same settings are shown with the look of an error, until each is
 * filled in or the screen is loaded again (`tried`, which the session gives its issues).
 */
import type { Issue, Model } from "../api/types";
import { counted, plural } from "../components/counts";
import { foundIn, modelOf } from "../issues/issueWords";
import { partsOf } from "../issues/place";
import { valueAt } from "./model";
import { isMember, isPlain } from "./notations/plan/members";

export const TO_FILL_IN = "To fill in";

/** The settings with an entry for each route of a branch, or for each place that a depot or a
 * customer has a way to: a table that was given and lacks an entry is wrong. */
export const TABLES: ReadonlySet<string> = new Set([
  "weights",
  "matches",
  "conditions",
  "distance_to",
  "time_to",
]);

/** A setting of a block, or a required key of one, that the file does not hold. */
function isAbsent(parts: readonly string[], model: Model): boolean {
  const [list, , part, setting = "", key] = parts;
  if (list !== "components" || part !== "params" || setting === "") return false;
  if (TABLES.has(setting) && key !== undefined) return false;
  return valueAt(model, parts) === undefined;
}

/** A number that a table of a plan has no place for yet, as after a member is added to a set, or a
 * set without members. A key that is no member, and a value of another shape, are wrong. */
function isUnfilled([list, id = "", values, ...names]: readonly string[], model: Model): boolean {
  if (list === "sets") return values === undefined;
  const over = valueAt(model, ["tables", id, "over"]);
  if (list !== "tables" || values !== "values" || !Array.isArray(over)) return false;
  return (
    names.length < over.length &&
    names.every((name, at) => isMember(model, String(over[at]), name)) &&
    isPlain(valueAt(model, [list, id, values, ...names]))
  );
}

/** The codes that can mean "not filled in yet", each with the places where it does. */
export const CODES: ReadonlyMap<string, (parts: readonly string[], model: Model) => boolean> =
  new Map([
    ["E122", isAbsent],
    // A distribution just chosen, without its mean.
    ["E160", isAbsent],
    // A plan with no decisions, and a limit on nothing.
    ["E179", ([list, , part]) => list === "variables" || part === "linear"],
    ["E177", isUnfilled],
    // A routing model without a depot, a stop or a vehicle, as a new one is.
    ["E550", () => true],
  ]);

/** Whether `issue` asks for a value that was never given, and is not about a wrong one. */
export function isToFillIn(issue: Issue, shown: Model | null): boolean {
  const model = modelOf(issue) ?? shown;
  return model !== null && (CODES.get(issue.code)?.(partsOf(issue.path), model) ?? false);
}

export type Look = "error" | "warning" | "unset";

/** How an issue is shown: an error, a warning, or something to fill in. */
export function lookOf(issue: Issue, model: Model | null): Look {
  return isToFillIn(issue, model) ? "unset" : issue.severity;
}

/** The issues of each look, in the service's order. */
export function byLook(issues: readonly Issue[], model: Model | null): Record<Look, Issue[]> {
  const found: Record<Look, Issue[]> = { error: [], warning: [], unset: [] };
  for (const issue of issues) found[lookOf(issue, model)].push(issue);
  return found;
}

/** How many sets or tables have something to fill in, however much. */
function countIn(unset: readonly Issue[], list: string): number {
  const parts = unset.map(({ code, path }) => (code === "E177" ? partsOf(path) : []));
  return new Set(parts.flatMap(([key, id]) => (key === list ? [id] : []))).size;
}

/** "3 settings", or "1 limit", "1 decision" or "2 tables" of a plan. */
export function unsetText(unset: readonly Issue[]): string {
  const limits = unset.filter(({ code, path }) => code === "E179" && path !== "/variables");
  if (limits.length > 0) return plural(limits.length, "limit");
  for (const noun of ["table", "set"]) {
    const count = countIn(unset, `${noun}s`);
    if (count > 0) return plural(count, noun);
  }
  if (unset.every(({ code }) => code === "E550")) return plural(unset.length, "part");
  const isPlan = unset.some(({ code }) => code === "E179");
  return plural(unset.length, isPlan ? "decision" : "setting");
}

/** Whether the last issue counts others that are not listed (spec 1 "Validation": E199, W205,
 *  or an E100 at the whole file after issues at places in it). */
function moreThanListed(issues: readonly Issue[]): boolean {
  const last = issues.at(-1);
  if (last?.path !== "") return false;
  if (last.code === "E199" || last.code === "W205") return true;
  return last.code === "E100" && (issues.at(-2)?.path ?? "") !== "";
}

/** How many of each look are listed; `atLeast` when there are more than that. */
export function issueCounts(
  issues: readonly Issue[],
  model: Model | null,
): { errors: number; warnings: number; unset: number; atLeast: boolean } {
  const { error, warning, unset } = byLook(issues, model);
  const atLeast = moreThanListed(issues);
  // The issue that ends a cut list is no error of the model beside what is only to fill in.
  const isOnlyCut = atLeast && unset.length > 0 && error.length === 1 && error[0]?.path === "";
  return {
    errors: isOnlyCut ? 0 : error.length,
    warnings: warning.length,
    unset: unset.length,
    atLeast,
  };
}

/** "2 errors, 1 to fill in, 1 warning", "At least 2 errors", or "No problems". */
export function countsText(issues: readonly Issue[], model: Model | null): string {
  const { errors, warnings, unset, atLeast } = issueCounts(issues, model);
  const counts = [
    errors ? plural(errors, "error") : null,
    unset ? `${counted(unset)} to fill in` : null,
    warnings ? plural(warnings, "warning") : null,
  ].filter((count) => count !== null);
  return counts.length === 0 ? "No problems" : `${atLeast ? "At least " : ""}${counts.join(", ")}`;
}

/** The issues that were there when Run was pressed. */
const TRIED = new WeakSet<Issue>();

export const isTried = (issue: Issue): boolean => TRIED.has(issue);

/** What an issue is about, by names, which stay as others are added and removed. */
interface About {
  path: string;
  id: string | null;
  rest: string;
}

function aboutOf(issue: Issue, model: Model | null): About {
  const [list = "", index = "", ...rest] = partsOf(issue.path);
  const id = valueAt(model, [list, index, "id"]);
  return {
    path: issue.path,
    id: typeof id === "string" ? id : null,
    rest: JSON.stringify([list, ...rest]),
  };
}

/** Whether the model's list that `path` is in has an entry called `id`. */
function has(model: Model | null, path: string, id: string | null): boolean {
  const entries = valueAt(model, partsOf(path).slice(0, 1));
  return Array.isArray(entries) && entries.some((one) => valueAt(one, ["id"]) === id);
}

/** Whether `was` is now called as `now` is: its name has gone, and one that was not there before
 * stands in its place. */
function isRenamed(was: About, now: About, before: Model | null, model: Model | null): boolean {
  return was.path === now.path && !has(model, was.path, was.id) && !has(before, now.path, now.id);
}

/** What was to fill in when Run was pressed: one for each session. */
export class RunTried {
  private pressed: readonly About[] = [];
  /** The model that they were last found in. */
  private before: Model | null = null;

  /** Run was pressed: the issues, to be shown again with the look of errors. */
  press(issues: readonly Issue[], model: Model | null): Issue[] {
    this.pressed = byLook(issues, model).unset.map((issue) => aboutOf(issue, model));
    return this.mark(issues, model);
  }

  /** The issues of a new validation. One that is filled in is forgotten. */
  mark(issues: readonly Issue[], model: Model | null): Issue[] {
    const left: About[] = [];
    const marked = issues.map((issue) => {
      if (this.pressed.length === 0 || !isToFillIn(issue, model)) return issue;
      const now = aboutOf(issue, model);
      const isPressed = this.pressed.some(
        (was) =>
          was.rest === now.rest && (was.id === now.id || isRenamed(was, now, this.before, model)),
      );
      if (!isPressed) return issue;
      left.push(now);
      // A copy, so that what shows it is drawn again.
      const [copy = issue] = foundIn(modelOf(issue) ?? model, [{ ...issue }]);
      TRIED.add(copy);
      return copy;
    });
    this.pressed = left;
    this.before = model;
    return marked;
  }
}

/** A plan with nothing to decide has only its guide, until Run is pressed. */
export function hasNoDecisions(model: Model | null): boolean {
  return Array.isArray(model?.variables) && model.variables.length === 0;
}

/** The issues that a screen lists: none that an empty plan's guide stands for. They are of the
 * model that was checked, which had no decision yet for a moment after the first is added. */
export function listed(issues: Issue[], model: Model | null): Issue[] {
  return issues.filter(
    (issue) =>
      isTried(issue) || !hasNoDecisions(modelOf(issue) ?? model) || !isToFillIn(issue, model),
  );
}
