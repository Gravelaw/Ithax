/**
 * "Run again with n repeat runs" (spec 3 "The answer first"; issue 595): sets the experiment's
 * repeat runs, one undo step, and starts a run of the model as it is now.
 */
import { useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Experiment, Model, Project } from "../api/types";
import type { Route } from "../app/router";
import { notationOf } from "../canvas/notations/registry";
import { editsWrite } from "../canvas/plans";
import type { CanvasSession, SessionState } from "../canvas/session";
import { countAsTry, RunReason, runBlocked } from "../canvas/Toolbar";
import { undoSteps, useSession } from "../canvas/useSession";
import { counted, plural } from "../components/counts";
import { ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { experimentIn, setFieldPlan } from "../experiment/experiment";
import { RunLength } from "../experiment/RunCount";
import { fields } from "../experiment/runCount";
import { useSettings } from "../settings/SettingsContext";

/** What an experiment without `replications` runs (spec 1 "Experiments"). */
const DEFAULT_RUNS = 30;

const NOT_STARTED = "The run was not started.";

interface Props {
  client: ApiClient;
  project: Project;
  experiment: string;
  /** The repeat runs that the finding asks for. */
  count: number;
  onGo: (route: Route) => void;
}

export function RunAgain(props: Props) {
  const { client, project, experiment } = props;
  const { settings } = useSettings();
  const [state, session] = useSession(client, project.id, undoSteps(settings));
  const { model } = state;
  // The run may be a chain's member; the project's model is then the chain, which holds none.
  if (session === null || model === null || notationOf(model.domain).noExperiments !== null)
    return null;
  const found = experimentIn(model, experiment);
  if (found === undefined) {
    return (
      <p>
        The experiment <span className="mono">{experiment}</span> is no longer in the model, so it
        cannot be run again from here.
      </p>
    );
  }
  // The model may have become a search or a sketch since: more repeat runs are no help there.
  if (found.search !== undefined || fields(model.run)?.fidelity === "sketch") return null;
  return <Again {...props} {...{ state, session, model, found }} />;
}

function Again({
  client,
  project,
  experiment,
  count,
  onGo,
  state,
  session,
  model,
  found,
}: Props & { state: SessionState; session: CanvasSession; model: Model; found: Experiment }) {
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const mounted = useMounted();
  const now = typeof found.replications === "number" ? found.replications : DEFAULT_RUNS;
  // Never fewer than the model asks for: it may have been raised since, or the run stopped early.
  const runs = Math.max(count, now);
  const toFirst = () => {
    session.wantFirst();
    onGo({ screen: "canvas", projectId: project.id });
  };
  const start = async () => {
    const waits = runBlocked(session.getState());
    if (waits !== null) {
      countAsTry(session, waits);
      if (waits.pointer === "unset") toFirst();
      return;
    }
    setProblem(null);
    setNotice(null);
    let changed = "";
    if (runs !== now) {
      const label = `${plural(runs, "repeat run")} of ${experiment}`;
      const edits = setFieldPlan(experiment, "replications", runs);
      const written = await session.write(editsWrite(label, edits));
      if (written?.kind !== "ok") {
        setProblem(written);
        setNotice(written === null ? `${NOT_STARTED} Press it again.` : null);
        return;
      }
      changed = `The model now asks for ${plural(runs, "repeat run")}, but the run was not started.`;
    }
    const started = await session.startRun(experiment);
    if (started?.kind === "ok") {
      if (mounted.current) {
        onGo({ screen: "monitor", projectId: project.id, runId: started.data.run_id });
      }
      return;
    }
    setProblem(started);
    setNotice(started === null ? `${changed || NOT_STARTED} Press it again.` : changed);
  };
  const blocked = runBlocked(state);
  return (
    <>
      <div className="button-row">
        <button
          type="button"
          className="secondary"
          aria-disabled={blocked !== null || undefined}
          aria-describedby={blocked === null ? undefined : "run-reason"}
          onClick={() => void start()}
        >
          Run again with {counted(runs)} repeat runs
        </button>
        <RunReason
          state={state}
          onErrors={() => onGo({ screen: "canvas", projectId: project.id })}
          onUnset={toFirst}
        />
      </div>
      <RunLength
        {...{ client, model }}
        projectId={project.id}
        experiment={{ ...found, replications: runs }}
      />
      <div aria-live="polite">{notice ? <p className="notice">{notice}</p> : null}</div>
      <ServiceProblem result={problem} />
    </>
  );
}
