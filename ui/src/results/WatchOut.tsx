/**
 * "What to watch out for" (spec 3 "The answer first"; issue 595): the caveats of a run, which are
 * never its answer, and "Run again with n repeat runs" where the run had too few.
 */
import type { ApiClient } from "../api/client";
import type { Finding, Issue, Project, Run, Summary } from "../api/types";
import type { Route } from "../app/router";
import { IssueList } from "../components/ServiceProblem";
import { FindingList } from "./FindingList";
import { RunAgain } from "./RunAgain";
import { caveatsOf } from "./report";
import { isSimulation, searchesOf } from "./summary";

/** The repeat runs that a run needs for every measure it lists as uncertain, over its options;
 * `null` when it had enough, and for a run that more would not help: a search spends them on
 * every trial, a sketch cuts them, and a chain's are its models' own. */
export function runsNeeded(run: Run, summary: Summary, findings: readonly Finding[]) {
  if (!isSimulation(summary) || searchesOf(summary).length > 0 || summary.fidelity === "sketch")
    return null;
  const needed = findings.flatMap(({ rule, evidence }) =>
    rule === "not_enough_runs" && typeof evidence.n_required === "number"
      ? [evidence.n_required]
      : [],
  );
  if (needed.length === 0 || run.experiment_id === null) return null;
  return { experiment: run.experiment_id, count: Math.max(...needed) };
}

export function WatchOut({
  client,
  project,
  run,
  summary,
  findings,
  issues,
  isOfChain,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  run: Run;
  summary: Summary;
  findings: readonly Finding[];
  issues: Issue[];
  isOfChain: boolean;
  onGo: (route: Route) => void;
}) {
  const caveats = caveatsOf(summary, findings);
  if (caveats.length === 0 && issues.length === 0) return null;
  const needed = isOfChain ? null : runsNeeded(run, summary, caveats);
  return (
    <>
      <h2 className="heading" id="watch-out-heading">
        What to watch out for
      </h2>
      <FindingList labelledBy="watch-out-heading" shown={caveats} {...{ summary, findings }} />
      {needed === null ? null : <RunAgain {...{ client, project, onGo }} {...needed} />}
      {issues.length > 0 ? (
        <div className="problem">
          <IssueList issues={issues} />
        </div>
      ) : null}
    </>
  );
}
