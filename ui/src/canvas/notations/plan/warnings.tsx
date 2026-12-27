import type { Issue, Model } from "../../../api/types";
import { wordsOf } from "../../../issues/issueWords";

/**
 * The messages of the E179 issues a card warns of (#80, D2): a plan with no decisions, on
 * every card, and for a limit its own empty `linear`.
 */
export function nothingToDecide(issues: Issue[], model: Model, own?: string): string[] {
  return issues
    .filter((issue) => issue.code === "E179" && (issue.path === "/variables" || issue.path === own))
    .map((issue) => wordsOf(issue, model).text);
}

/** Every E179 message, for the plan's own mark: a limit with no coefficient stops the run
 *  as surely as a plan with no decisions (review of pull request 167). */
export function everyNothingToDecide(issues: Issue[], model: Model): string[] {
  return issues.filter((issue) => issue.code === "E179").map((issue) => wordsOf(issue, model).text);
}

/** A warning mark, its messages as the tooltip (#80, D2). */
export function WarningMark({ messages }: { messages: string[] }) {
  if (messages.length === 0) return null;
  const text = messages.join("\n");
  return (
    <span className="badge badge-warning" role="img" aria-label={`Warning: ${text}`} title={text}>
      <span className="badge-mark badge-triangle" aria-hidden="true">
        !
      </span>
    </span>
  );
}
