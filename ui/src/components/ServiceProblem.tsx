/**
 * What the service said when it refused a request: its spec 1 issue objects, each in the
 * interface's words with the service's own under "Details" (`issues/IssueText.tsx`; issue 596).
 */
import { WarningCircleIcon } from "@phosphor-icons/react";
import type { ApiResult } from "../api/client";
import type { Issue } from "../api/types";
import { IssueText } from "../issues/IssueText";

export const LOST_CONTACT = "Lost contact with the engine service.";

export function IssueList({ issues }: { issues: Issue[] }) {
  return (
    <ul className="issues">
      {issues.map((issue) => (
        <li
          key={`${issue.code} ${issue.path} ${issue.message}`}
          className={`issue ${issue.severity}`}
        >
          <WarningCircleIcon aria-hidden="true" size={18} weight="fill" />
          <div>
            <IssueText issue={issue} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** A refusal that lists no issues, as one. */
function bare({ code, message }: { code: string; message: string }): Issue {
  return { code, message, severity: "error", component: null, path: "", hint: "" };
}

/** The problem of a result that is not `ok`; nothing for an `ok` one. `about` says first what
 * it is about, where the screen shows more than one thing it could be (issue 754). */
export function ServiceProblem({
  result,
  about,
}: {
  result: ApiResult<unknown> | null;
  about?: string | undefined;
}) {
  if (result === null || result.kind === "ok") return null;
  if (result.kind === "failed") {
    return (
      <div className="problem" role="alert">
        {about !== undefined ? <p className="problem-about">{about}</p> : null}
        <p>{LOST_CONTACT}</p>
      </div>
    );
  }
  return (
    <div className="problem" role="alert">
      {about !== undefined ? <p className="problem-about">{about}</p> : null}
      {result.issues.length > 0 ? (
        <IssueList issues={result.issues} />
      ) : (
        <IssueText issue={bare(result.error)} />
      )}
    </div>
  );
}
