/**
 * The problems list under the canvas (`docs/design/canvas-interactions.md` "Validation and
 * error display"): the issues of the last validation, errors first, then warnings, each in
 * the service's order and in the interface's words, with the code and the service's message
 * under "Details" (issue 596). Choosing an entry selects its block; an entry about a parameter opens the
 * parameters, and one about an experiment the Experiment screen. The counts are announced
 * in a polite live region. With no issues it is not seen (issue 1064), and
 * a long list is read a page at a time (issue 752).
 */
import { PencilSimpleIcon, WarningCircleIcon, WarningIcon } from "@phosphor-icons/react";
import { forwardRef, type ReactNode, useId } from "react";
import type { Issue, Model } from "../api/types";
import { PageButtons, placeText, usePages } from "../components/pages";
import { IssueDetails } from "../issues/IssueText";
import { wordsOf } from "../issues/issueWords";
import { Pane } from "../panes/Pane";
import { issueComponent } from "./model";
import { byLook, countsText, isTried, type Look, lookOf, TO_FILL_IN } from "./toFillIn";
import { unsetClass } from "./Unset";

/** What each look is called in the list, and its icon. */
const LOOKS: Readonly<Record<Look, { title: string; icon: ReactNode }>> = {
  error: {
    title: "Error",
    icon: <WarningCircleIcon aria-hidden="true" size={18} weight="fill" />,
  },
  unset: { title: TO_FILL_IN, icon: <PencilSimpleIcon aria-hidden="true" size={18} /> },
  warning: { title: "Warning", icon: <WarningIcon aria-hidden="true" size={18} weight="fill" /> },
};

export const ProblemsList = forwardRef<
  HTMLElement,
  {
    model: Model;
    issues: Issue[];
    checking: boolean;
    onChoose: (issue: Issue, component: string | null) => void;
  }
>(function ProblemsList({ model, issues, checking, onChoose }, ref) {
  const { error, unset, warning } = byLook(issues, model);
  const ordered = [...error, ...unset, ...warning];
  const at = usePages(ordered.length);
  const base = useId();
  // It takes no room then, and still says the counts to a screen reader (issue 1064).
  const isEmpty = issues.length === 0;
  return (
    <Pane
      ref={ref}
      name="problems"
      side="bottom"
      called="the problems list"
      as="section"
      className={isEmpty ? "problems problems-none" : "problems"}
      {...(isEmpty ? {} : { "data-region": "problems" })}
      aria-labelledby="problems-heading"
      tabIndex={-1}
      empty={isEmpty}
      title={
        <>
          <h2 className="subheading" id="problems-heading">
            Problems
          </h2>
          <p className="muted" role="status" aria-live="polite">
            {countsText(issues, model)}
            {checking ? " · Checking…" : ""}
          </p>
        </>
      }
    >
      {at.pages > 1 ? (
        <div className="table-tools problem-pages">
          <span role="status">{placeText(at, ordered.length, "problem")}</span>
          <PageButtons at={at} noun="problem" />
        </div>
      ) : null}
      <ul className="problem-rows">
        {ordered.slice(at.first, at.end).map((issue, place) => {
          const component = issueComponent(issue, model);
          const { text, hint } = wordsOf(issue, model);
          const look = lookOf(issue, model);
          const className = look === "unset" ? unsetClass(isTried(issue)) : look;
          return (
            <li key={`${issue.code} ${issue.path} ${issue.message}`}>
              <button
                type="button"
                className={`problem-row ${className}`}
                onClick={() => onChoose(issue, component)}
              >
                {LOOKS[look].icon}
                <span className="problem-text">
                  <span className="problem-title">
                    {LOOKS[look].title}
                    {component ? <span className="mono"> {component}</span> : null}
                  </span>
                  <span id={`${base}-${at.first + place}`}>{text}</span>
                  {hint ? <span className="hint">{hint}</span> : null}
                </span>
              </button>
              <IssueDetails issue={issue} text={text} of={`${base}-${at.first + place}`} />
            </li>
          );
        })}
      </ul>
    </Pane>
  );
});
