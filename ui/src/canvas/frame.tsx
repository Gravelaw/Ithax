/**
 * What every screen that shows a model has round it (spec 3 "Canvas behaviour", Save, Undo and
 * redo, External edits), written once: the top bar's tools, the notices, and the review's
 * actions. The graph canvas, the plan, the outline, and the Data and Experiment screens
 * (`ModelFrame.tsx`) each place them where their layout has them.
 */
import { ArrowUUpLeftIcon, ArrowUUpRightIcon } from "@phosphor-icons/react";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import type { ApiResult } from "../api/client";
import { Notice } from "../components/Notice";
import { Presence } from "../components/Presence";
import { LOST_CONTACT, ServiceProblem } from "../components/ServiceProblem";
import { RevisionContext } from "./busy";
import {
  OutsideNotice,
  type ReviewActions,
  ReviewContext,
  ReviewCount,
  ReviewNotice,
  Saving,
  UnsavedNotices,
} from "./ReviewParts";
import { type CanvasSession, clientsOf, type SessionState } from "./session";
import { NOTICE_MS, SaveState } from "./Toolbar";

/** What a screen says and does with the session it shows. */
export interface FrameActions {
  /** The one-line notice shown, which goes after 8 seconds, or at the next one. */
  notice: string | null;
  say: (text: string | null) => void;
  /** Whether a change can be made now; while a write awaits its answer, says to wait. */
  free: () => boolean;
  review: ReviewActions;
}

/** `wait` is said when a change is tried while a write awaits its answer: it is not made. */
export function useFrame(session: CanvasSession, readOnly: boolean, wait: string): FrameActions {
  const [notice, say] = useState<string | null>(null);
  useEffect(() => {
    if (notice === null) return;
    const timer = setTimeout(() => say(null), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);
  const free = useCallback(() => {
    if (session.getState().busy) say(wait);
    return session.canWrite();
  }, [session, wait]);
  const review: ReviewActions = useMemo(
    () => ({
      accept: (key) => {
        if (free()) session.accept(key);
      },
      reject: (key) => {
        if (free()) void session.reject(key);
      },
      acceptAll: () => {
        if (free()) session.acceptAll();
      },
      rejectAll: () => {
        if (free()) void session.rejectAll();
      },
      readOnly,
    }),
    [free, session, readOnly],
  );
  return { notice, say, free, review };
}

/** The top bar: the save state, the review's count, Undo, Redo and what the screen adds. */
export function ModelTools({
  state,
  reason,
  changes,
  onReview,
  undo,
  redo,
  keys = false,
  link,
  children,
}: {
  state: SessionState;
  /** Why Run waits (`SaveState`). */
  reason: ReactNode;
  /** How many changes there are to review. */
  changes: number;
  onReview: () => void;
  undo: () => void;
  redo: () => void;
  /** Whether the screen has the keys for undo and redo, which their pointers then name. */
  keys?: boolean;
  /** What comes and goes with the model: before Undo, so that no other button moves. */
  link?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="canvas-tools">
      <SaveState state={state} reason={reason} />
      <ReviewCount count={changes} onOpen={onReview} />
      {link}
      {[
        { word: "Undo", label: state.undoLabel, act: undo, key: "Ctrl+Z", Glyph: ArrowUUpLeftIcon },
        {
          word: "Redo",
          label: state.redoLabel,
          act: redo,
          key: "Ctrl+Shift+Z",
          Glyph: ArrowUUpRightIcon,
        },
      ].map(({ word, label, act, key, Glyph }) => (
        <button
          key={word}
          type="button"
          className="secondary tool"
          aria-label={label ? `${word}: ${label}` : word}
          title={
            label
              ? `${word}: ${label}${keys ? ` (${key})` : ""}`
              : `Nothing to ${word.toLowerCase()}`
          }
          disabled={label === null || state.failing}
          aria-disabled={state.busy || undefined}
          onClick={act}
        >
          <Glyph aria-hidden="true" size={16} />
          <span>{word}</span>
        </button>
      ))}
      {children}
    </div>
  );
}

/** What the screen says above the model: a lost service, an outside change, a refusal. */
export function ModelNotices({
  state,
  session,
  frame: { notice, say },
  reloaded,
  refusal = state.refusal,
}: {
  state: SessionState;
  session: CanvasSession;
  frame: FrameActions;
  /** What the screen did after an outside change, where it is not the Canvas. */
  reloaded?: string;
  /** The refusal shown here: the session's, unless the screen shows it elsewhere. */
  refusal?: ApiResult<unknown> | null;
}) {
  const [dismissed, setDismissed] = useState(0);
  return (
    <>
      {state.failing ? (
        <Notice kind="error">Not saved: the service is not answering. Retrying.</Notice>
      ) : null}
      {state.eventsClosed !== null ? <Notice kind="error">{LOST_CONTACT}</Notice> : null}
      <Presence>
        {state.outside !== null && state.outside.seq !== dismissed ? (
          <OutsideNotice
            outside={state.outside}
            clients={clientsOf(state)}
            {...(reloaded === undefined ? {} : { reloaded })}
            onDismiss={() => setDismissed(state.outside?.seq ?? 0)}
          />
        ) : null}
      </Presence>
      <ReviewNotice notice={state.reviewNotice} session={session} />
      <UnsavedNotices state={state} session={session} />
      <ServiceProblem result={refusal} />
      <Presence>
        {notice !== null ? <Notice onDismiss={() => say(null)}>{notice}</Notice> : null}
      </Presence>
    </>
  );
}

/** What the controls inside a Canvas screen know of the session (`busy.ts`, `ReviewParts.tsx`). */
export function ModelContexts({
  state,
  session,
  review,
  children,
}: {
  state: SessionState;
  session: CanvasSession;
  review: ReviewActions;
  children: ReactNode;
}) {
  return (
    <Saving state={state} session={session}>
      <RevisionContext.Provider value={state.revision}>
        <ReviewContext.Provider value={review}>{children}</ReviewContext.Provider>
      </RevisionContext.Provider>
    </Saving>
  );
}
