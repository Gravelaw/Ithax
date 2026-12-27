/**
 * An issue or a refusal as the screens show it: the sentence and what to do, and folded under
 * "Details" its code, its path and the service's own message, for a report or a search (issue 596).
 */
import { createContext, useContext, useId } from "react";
import type { Issue, Model } from "../api/types";
import { type Words, wordsOf } from "./issueWords";

/** The model that the issues below are about, whose names their sentences use. */
export const IssueModel = createContext<Model | null>(null);

export function useIssueWords(): (issue: Issue) => Words {
  const model = useContext(IssueModel);
  return (issue) => wordsOf(issue, model);
}

/** `of` is the id of the element that holds `text`, which says whose details these are. */
export function IssueDetails({ issue, text, of }: { issue: Issue; text: string; of: string }) {
  return (
    <details className="issue-details">
      <summary aria-describedby={of}>Details</summary>
      <p className="mono">
        {issue.code}
        {issue.path === "" ? null : ` at ${issue.path}`}
      </p>
      {issue.message === text ? null : <p>{issue.message}</p>}
      {issue.message === text || !issue.hint ? null : <p>{issue.hint}</p>}
    </details>
  );
}

/** The whole of one issue, inside a list's entry. */
export function IssueText({ issue }: { issue: Issue }) {
  const { text, hint } = useIssueWords()(issue);
  const id = useId();
  return (
    <>
      <p id={id}>{text}</p>
      {hint ? <p className="hint">{hint}</p> : null}
      <IssueDetails issue={issue} text={text} of={id} />
    </>
  );
}
