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

export const TO_FILL_IN = "To fill in";

/** The settings with an entry for each route of a branch: one that lacks a route's is wrong. */
export const KEYED_BY_ROUTES: ReadonlySet<string> = new Set(["weights", "matches"]);

/** A setting of a block, or a required key of one, that the file does not hold. */
function isAbsent(parts: readonly string[], model: Model): boolean {
  const [list, , part, setting = "", key] = parts;
  if (list !== "components" || part !== "params" || setting === "") return false;
  if (KEYED_BY_ROUTES.has(setting) && key !== undefined) return false;
  return valueAt(model, parts) === undefined;
}

/** The codes that can mean "not filled in yet", each with the places where it does. */
export const CODES: ReadonlyMap<string, (parts: readonly string[], model: Model) => boolean> =
  new Map([
    ["E122", isAbsent],
    // A distribution just chosen, without its mean.
    ["E160", isAbsent],
    // A plan with no decisions, and a limit on nothing.
    ["E179", ([list, , part]) => list === "variables" || part === "linear"],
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

/** "3 settings", or "1 limit" of a plan. */
export function unsetText(unset: readonly Issue[]): string {
  return plural(unset.length, unset.every(({ code }) => code === "E179") ? "limit" : "setting");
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
  return {
    errors: error.length,
    warnings: warning.length,
    unset: unset.length,
    atLeast: moreThanListed(issues),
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
function keyOf(issue: Issue, model: Model | null): string {
  const [list = "", index = "", ...rest] = partsOf(issue.path);
  const id = valueAt(model, [list, index, "id"]);
  return JSON.stringify([list, typeof id === "string" ? id : index, ...rest]);
}

/** What was to fill in when Run was pressed: one for each session. */
export class RunTried {
  private keys: ReadonlySet<string> = new Set();

  /** Run was pressed: the issues, to be shown again with the look of errors. */
  press(issues: readonly Issue[], model: Model | null): Issue[] {
    const { unset } = byLook(issues, model);
    this.keys = new Set(unset.map((issue) => keyOf(issue, model)));
    return this.mark(issues, model);
  }

  /** The issues of a new validation. One that is filled in is forgotten. */
  mark(issues: readonly Issue[], model: Model | null): Issue[] {
    const left = new Set<string>();
    const marked = issues.map((issue) => {
      const key = isToFillIn(issue, model) ? keyOf(issue, model) : null;
      if (key === null || !this.keys.has(key)) return issue;
      left.add(key);
      // A copy, so that what shows it is drawn again.
      const [copy = issue] = foundIn(modelOf(issue) ?? model, [{ ...issue }]);
      TRIED.add(copy);
      return copy;
    });
    this.keys = left;
    return marked;
  }
}

/** A plan with nothing to decide has only its guide, until Run is pressed. */
export function hasNoDecisions(model: Model | null): boolean {
  return Array.isArray(model?.variables) && model.variables.length === 0;
}

/** The issues that a screen lists: none that an empty plan's guide stands for. */
export function listed(issues: Issue[], model: Model | null): Issue[] {
  if (!hasNoDecisions(model)) return issues;
  return issues.filter((issue) => !isToFillIn(issue, model) || isTried(issue));
}
