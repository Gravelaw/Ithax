/**
 * What the Canvas and Experiment screens put in the top bar for any model (spec 3 "Canvas
 * behaviour", Save and Run; owner review choice 9): the save state, Run, and why it waits.
 */

import { CheckCircleIcon, PlayIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { type ReactNode, useCallback, useRef } from "react";
import type { RunTarget } from "../api/types";
import type { Route } from "../app/router";
import { plural } from "../components/counts";
import { useMounted } from "../components/useMounted";
import { Seconds } from "../components/Waiting";
import { lackingParts } from "../issues/routingWords";
import { components } from "./model";
import { notationOf } from "./notations/registry";
import type { CanvasSession, SessionState } from "./session";
import { byLook, hasNoDecisions, issueCounts, listed, unsetText } from "./toFillIn";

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
): { reason: string; pointer: "errors" | "unset" | "busy" | "empty" } | null {
  if (state.failing) {
    return { reason: "Not saved: the service is not answering. Retrying.", pointer: "busy" };
  }
  if (state.starting) return { reason: STARTING, pointer: "busy" };
  if (state.saving) return { reason: "Saving…", pointer: "busy" };
  if (state.checking) return { reason: "Checking…", pointer: "busy" };
  const issues = listed(state.issues, state.model);
  const { errors, atLeast } = issueCounts(issues, state.model);
  const { unset } = byLook(issues, state.model);
  const least = atLeast ? "At least " : "";
  if (errors > 0) {
    const one = errors === 1 && !atLeast;
    const fix = `${least}${plural(errors, "error")}`;
    return {
      reason:
        unset.length === 0
          ? `${fix}. Fix ${one ? "it" : "them"} to run.`
          : `${fix} to fix and ${unsetText(unset)} to fill in before you can run.`,
      pointer: "errors",
    };
  }
  if (hasNoDecisions(state.model)) return { reason: "Add a decision to run.", pointer: "unset" };
  const lacking = unset
    .map((issue) => lackingParts(issue, state.model))
    .find((parts) => parts !== null);
  if (lacking !== undefined) return { reason: `Add ${lacking} to run.`, pointer: "unset" };
  if (unset.length > 0) {
    return {
      reason: `${least}${unsetText(unset)} to fill in before you can run.`,
      pointer: "unset",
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

/** A press of a button that runs, while the model waits for settings, is a try of Run: what is to
 * fill in has the look of an error from then on (issue 600). */
export function countAsTry(session: CanvasSession, blocked: ReturnType<typeof runBlocked>): void {
  if (blocked?.pointer === "unset" || blocked?.pointer === "errors") session.tryRun();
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
  onUnset?: () => void,
): () => void {
  // `onUnset` goes to the first setting to fill in, which a press of Run asks for.
  const mounted = useMounted();
  const latest = useRef(onUnset);
  latest.current = onUnset;
  return useCallback(() => {
    const blocked = runBlocked(session.getState());
    if (blocked !== null) {
      countAsTry(session, blocked);
      if (blocked.pointer === "unset") latest.current?.();
      return;
    }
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
 * visits it where it is drawn (WCAG 2.4.3). The count of errors goes to them where `onErrors` can, and the settings to fill in to the first.
 */
export function RunReason({
  state,
  onErrors,
  onUnset,
}: {
  state: SessionState;
  onErrors?: () => void;
  /** Goes to the first setting to fill in. */
  onUnset: () => void;
}) {
  const blocked = runBlocked(state);
  if (blocked === null) return null;
  const error = blocked.pointer === "errors";
  const look = `run-reason${error ? " run-reason-error" : ""}`;
  const go = error ? onErrors : blocked.pointer === "unset" ? onUnset : undefined;
  return go !== undefined ? (
    <button type="button" id="run-reason" className={`link ${look}`} onClick={go}>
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
export function SaveState({ state, reason }: { state: SessionState; reason: ReactNode }) {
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
