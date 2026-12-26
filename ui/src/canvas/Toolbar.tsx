/**
 * What the Canvas and Experiment screens put in the top bar for any model (spec 3 "Canvas
 * behaviour", Save and Run; owner review choice 9): the save state, Run, and why it waits.
 */

import { CheckCircleIcon, PlayIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { type ReactNode, useCallback } from "react";
import type { RunTarget } from "../api/types";
import type { Route } from "../app/router";
import { plural } from "../components/counts";
import { useMounted } from "../components/useMounted";
import { Seconds } from "../components/Waiting";
import { components, issueCounts } from "./model";
import { notationOf } from "./notations/registry";
import type { CanvasSession, SessionState } from "./session";

export const NOTICE_MS = 8000;
/** Said when a change is tried while a write awaits its answer: it is not made. */
export const WAIT = "Not saved: the canvas was saving. Make the change again.";

/** Said while `POST .../runs` awaits its answer (AKS-138). */
export const STARTING = "Starting the run…";

/** Said when Run is pressed while the model is saved or checked: nothing is started. */
export const RUN_WAIT = "Not started: the model was being saved or checked. Press Run again.";

/** Said when the model has no blocks (W204; #95, owner decision 188, option A). */
export const EMPTY_MODEL = "Add a block to run the model.";

/**
 * Why Run is not available, and which pointer it shows (owner review choice 9). An empty
 * process model is told by the service's W204 in the last validation, so the rule is the
 * service's (#95; owner decision 188, option A).
 */
export function runBlocked(
  state: SessionState,
): { reason: string; pointer: "errors" | "busy" | "empty" } | null {
  if (state.failing) {
    return { reason: "Not saved: the service is not answering. Retrying.", pointer: "busy" };
  }
  if (state.starting) return { reason: STARTING, pointer: "busy" };
  if (state.saving) return { reason: "Saving…", pointer: "busy" };
  if (state.checking) return { reason: "Checking…", pointer: "busy" };
  const { errors, atLeast } = issueCounts(state.issues);
  if (errors > 0) {
    const one = errors === 1 && !atLeast;
    return {
      reason: `${atLeast ? "At least " : ""}${plural(errors, "error")}. Fix ${one ? "it" : "them"} to run.`,
      pointer: "errors",
    };
  }
  if (state.issues.some((issue) => issue.code === "W204")) {
    return { reason: EMPTY_MODEL, pointer: "empty" };
  }
  const { first } = notationOf(state.model?.domain);
  if (first !== undefined && components(state.model).length === 0) {
    return { reason: `Add a ${first} to run the model.`, pointer: "empty" };
  }
  return null;
}

/**
 * What Run does: it starts a run of `experiment` (`null` for a plan, which has none), and
 * opens the Run monitor at it. A refusal is the session's, which the screen's notices show
 * (spec 3 "Run monitor, Results and Settings").
 */
export function useRun(
  session: CanvasSession,
  projectId: string,
  experiment: string | null,
  onGo: (route: Route) => void,
  target: RunTarget | null = null,
): () => void {
  const mounted = useMounted();
  return useCallback(() => {
    if (runBlocked(session.getState()) !== null) return;
    void session.startRun(experiment, target).then((result) => {
      if (result?.kind === "ok" && mounted.current) {
        onGo({ screen: "monitor", projectId, runId: result.data.run_id });
      }
    });
  }, [session, onGo, projectId, experiment, target, mounted]);
}

/**
 * Why Run waits, which describes it. It comes and goes, and so does the save state: both stand
 * first in the bar, so that Undo and what follows it keep their places (issue 799), and Tab
 * visits it where it is drawn (WCAG 2.4.3). The count of errors goes to them where `onErrors` can.
 */
export function RunReason({ state, onErrors }: { state: SessionState; onErrors?: () => void }) {
  const blocked = runBlocked(state);
  if (blocked === null) return null;
  const error = blocked.pointer === "errors";
  const look = `run-reason${error ? " run-reason-error" : ""}`;
  return error && onErrors !== undefined ? (
    <button type="button" id="run-reason" className={`link ${look}`} onClick={onErrors}>
      {blocked.reason}
    </button>
  ) : (
    <span id="run-reason" className={look}>
      {blocked.reason}
      {state.checking && !state.saving ? <Seconds /> : null}
    </span>
  );
}

/** Run, described by the `RunReason` of its bar while it waits. */
export function RunButton({
  state,
  what,
  onRun,
}: {
  state: SessionState;
  /** What is run, for the pointer. */
  what?: string;
  onRun: () => void;
}) {
  const blocked = runBlocked(state);
  return (
    <button
      type="button"
      className="primary run"
      aria-disabled={blocked !== null}
      aria-describedby={blocked ? "run-reason" : undefined}
      data-blocked={blocked?.pointer}
      title={blocked?.reason ?? what}
      onClick={onRun}
    >
      <PlayIcon aria-hidden="true" size={16} weight="fill" />
      Run
    </button>
  );
}

/** The start of a bar: why its Run waits, `null` in a bar without Run, then the save state. */
export function SaveState({
  state,
  reason = <RunReason state={state} />,
}: {
  state: SessionState;
  reason?: ReactNode;
}) {
  return (
    <>
      {reason}
      <Saved state={state} />
    </>
  );
}

function Saved({ state }: { state: SessionState }) {
  if (state.failing) {
    return (
      <span className="save-state save-failing" role="status">
        <WarningCircleIcon aria-hidden="true" size={16} weight="fill" />
        Not saved: the service is not answering. Retrying.
      </span>
    );
  }
  if (state.saving) {
    return (
      <span className="save-state" role="status">
        Saving…
        <Seconds />
      </span>
    );
  }
  return (
    <span className="save-state save-saved" role="status" title={`Revision ${state.revision}`}>
      <CheckCircleIcon aria-hidden="true" size={16} weight="fill" />
      Saved
    </span>
  );
}
