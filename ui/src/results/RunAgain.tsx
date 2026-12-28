/**
 * "Run again with ..." on Results: one button that makes a change to the model, one undo step,
 * and starts a run of the model as it is now. A run that had too few repeat runs asks for more
 * (spec 3 "The answer first"; issue 595), a search that ended at the end of its range for a wider
 * one (issue 1134).
 */
import { type ReactNode, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Experiment, Finding, Model, Project } from "../api/types";
import type { Route } from "../app/router";
import { notationOf } from "../canvas/notations/registry";
import { own } from "../canvas/own";
import { type EditPlan, editsWrite } from "../canvas/plans";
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
import { timeSeconds } from "./display";
import { parameterValue, trialValueText } from "./TrialsTable";

/** What an experiment without `replications` runs (spec 1 "Experiments"). */
const DEFAULT_RUNS = 30;

const NOT_STARTED = "The run was not started.";

interface Place {
  client: ApiClient;
  project: Project;
  experiment: string;
  onGo: (route: Route) => void;
}

interface Opened {
  state: SessionState;
  session: CanvasSession;
  model: Model;
  found: Experiment;
}

/** What the button changes: the name of the undo step, its edits, and what the model then has. */
interface Change {
  label: string;
  edits: EditPlan;
  made: string;
}

/** The project's session and the experiment that ran, for `children`, where it can run again. */
function InModel({
  client,
  project,
  experiment,
  children,
}: Place & { children: (opened: Opened) => ReactNode }) {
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
  return children({ state, session, model, found });
}

/** Run the model as it is now, for a run that another build made (issue 1137); `experiment` is
 * `null` for a model that has none. A chain runs whole, for the run of a member too. */
export function RunAsNow({
  experiment,
  ...place
}: Omit<Place, "experiment"> & { experiment: string | null }) {
  const { client, project, onGo } = place;
  const { settings } = useSettings();
  const [state, session] = useSession(client, project.id, undoSteps(settings));
  const { model } = state;
  if (session === null || model === null) return null;
  const { noExperiments, hasTarget, words } = notationOf(model.domain);
  const isWhole = experiment === null || noExperiments !== null;
  if (!isWhole) {
    return (
      <InModel {...place} experiment={experiment}>
        {(opened) => (
          <ChangeAndRun
            {...{ ...place, ...opened, experiment }}
            name="Run it again"
            change={null}
          />
        )}
      </InModel>
    );
  }
  // What takes no target is made of models that run one after another.
  const name = hasTarget ? "Run it again" : `Run the whole ${words} again`;
  return (
    <ChangeAndRun {...{ project, onGo, state, session, name }} experiment={null} change={null} />
  );
}

/** Run again with `count` repeat runs, those that the finding asks for. */
export function RunAgain({ count, ...place }: Place & { count: number }) {
  return (
    <InModel {...place}>
      {(opened) => {
        const { model, found } = opened;
        // The model may have become a search or a sketch since: more repeat runs are no help there.
        if (found.search !== undefined || fields(model.run)?.fidelity === "sketch") return null;
        const now = typeof found.replications === "number" ? found.replications : DEFAULT_RUNS;
        // Never fewer than the model asks for: it may have been raised since, or the run stopped
        // early.
        const runs = Math.max(count, now);
        const change =
          runs === now
            ? null
            : {
                label: `${plural(runs, "repeat run")} of ${place.experiment}`,
                edits: setFieldPlan(place.experiment, "replications", runs),
                made: `The model now asks for ${plural(runs, "repeat run")}`,
              };
        return (
          <ChangeAndRun
            {...{ ...place, ...opened, change }}
            name={`Run again with ${counted(runs)} repeat runs`}
          >
            <RunLength
              {...{ client: place.client, model }}
              projectId={place.project.id}
              experiment={{ ...found, replications: runs }}
            />
          </ChangeAndRun>
        );
      }}
    </InModel>
  );
}

/** An end of a searched parameter's range that the best setting was at, and the one to try next,
 * in SI units (spec 4 `optimization_result`, `at_end`). */
export interface RangeEnd {
  parameter: string;
  end: "min" | "max";
  next: number;
}

/** The ends of ranges that a run's search ended at. Of several options' searches, those of the
 * first that has no answer, which the headline names, else of the first: the service has checked
 * that the model may have each option's ends together, not all of them. */
export function rangeEnds(findings: readonly Finding[]): RangeEnd[] {
  const ended = findings.filter(
    ({ rule, evidence }) => rule === "optimization_result" && Array.isArray(evidence.at_end),
  );
  const found = ended.find(({ evidence }) => Array.isArray(evidence.cannot_keep_up)) ?? ended[0];
  return (found?.evidence.at_end as RangeEnd[] | undefined) ?? [];
}

/** A number, or a time or a rate as the model file writes it, in SI units; `null` for others. */
export function siValue(value: unknown): number | null {
  if (typeof value === "number") return value;
  const rate = typeof value === "string" ? /^(.+) 1\/([a-z]+)$/.exec(value) : null;
  if (rate === null) return timeSeconds(value);
  const [every, count] = [timeSeconds(`1 ${rate[2]}`), Number(rate[1])];
  return every === null || !Number.isFinite(count) ? null : count / every;
}

/** The bound to allow: the finding's, or the model's where it has been moved further since. */
function boundOf(model: Model, { parameter, end, next }: RangeEnd): number {
  const now = siValue(own(own(model.parameters, parameter), end));
  if (now === null) return next;
  return end === "max" ? Math.max(now, next) : Math.min(now, next);
}

/** Run again with a wider range for each of `ends`. */
export function SearchFurther({ ends, ...place }: Place & { ends: readonly RangeEnd[] }) {
  return (
    <InModel {...place}>
      {(opened) => {
        const { model, found } = opened;
        const left = ends.filter(({ parameter }) => own(model.parameters, parameter) !== undefined);
        if (found.search === undefined || left.length === 0) return null;
        const words = left
          .map((item) => {
            const value = trialValueText(
              own(model.parameters, item.parameter),
              boundOf(model, item),
            );
            return `${item.parameter} ${item.end === "max" ? "up" : "down"} to ${value}`;
          })
          .join(" and ");
        const edits: EditPlan = (now) =>
          left.map((item) => ({
            edit: "set_parameter",
            id: item.parameter,
            [item.end]: parameterValue(own(now.parameters, item.parameter), boundOf(now, item)),
          }));
        const change = { label: `allow ${words}`, edits, made: `The model now allows ${words}` };
        return (
          <ChangeAndRun
            {...{ ...place, ...opened, change }}
            name={`Run again and allow ${words}`}
          />
        );
      }}
    </InModel>
  );
}

function ChangeAndRun({
  project,
  experiment,
  onGo,
  state,
  session,
  name,
  change,
  children,
}: Omit<Place, "client" | "experiment"> &
  Pick<Opened, "state" | "session"> & {
    experiment: string | null;
    name: string;
    /** `null` where the model asks for it already. */
    change: Change | null;
    children?: ReactNode;
  }) {
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const mounted = useMounted();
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
    if (change !== null) {
      const written = await session.write(editsWrite(change.label, change.edits));
      if (written?.kind !== "ok") {
        setProblem(written);
        setNotice(written === null ? `${NOT_STARTED} Press it again.` : null);
        return;
      }
      changed = `${change.made}, but the run was not started.`;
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
          {name}
        </button>
        <RunReason
          state={state}
          onErrors={() => onGo({ screen: "canvas", projectId: project.id })}
          onUnset={toFirst}
        />
      </div>
      {children}
      <div aria-live="polite">{notice ? <p className="notice">{notice}</p> : null}</div>
      <ServiceProblem result={problem} />
    </>
  );
}
