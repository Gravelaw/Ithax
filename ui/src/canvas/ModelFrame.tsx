/**
 * The frame of a screen other than the Canvas that changes the model (the Data and
 * Experiment screens, AKS-120): the same `CanvasSession` class and the same rules as the
 * Canvas (spec 3 "Canvas behaviour", Save and External edits; the AKS-136 and AKS-137
 * readings).
 *
 * 1. One write at a time: while a write or a reload awaits its answer, what is typed in a
 *    field, and a unit picked, waits its turn (`ModelWrites.commit`, `waiting.ts`; issue 872).
 *    Every other control that changes the model is unavailable (`BusyContext`), and a change
 *    tried there is not made and a notice says so.
 * 2. Every action is a plan the session builds from the model shown.
 * 3. A form's draft does not outlive a change to the model shown (`RevisionContext`,
 *    `useDraft`); what is being typed in a field does, unless another client made the change.
 * 4. Names the model holds are read through `own.ts`.
 * 5. Only what was typed is kept to be sent later. What cannot be saved at its turn is told
 *    with its field and its value.
 * 6. Another client's write reloads the model, names the client and lists the changes to
 *    review with Accept and Reject, as the Canvas does.
 *
 * The top bar holds the save state, "N changes to review", Undo, Redo and what the screen adds.
 */
import { type ReactNode, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import type { ApiClient, ApiResult } from "../api/client";
import type { Model, ModelWriteBody, Project, SchemaBody } from "../api/types";
import { ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { useSettings } from "../settings/SettingsContext";

export { useDraft } from "./busy";

import { ModelContexts, ModelNotices, ModelTools, useFrame } from "./frame";
import { isUnfamiliar, learnDomains } from "./notations/registry";
import { type EditPlan, editsWrite } from "./plans";
import { ReviewList } from "./ReviewParts";
import type { Change } from "./review";
import { type CanvasSession, marksOf, type SessionState } from "./session";
import "./screens.css";
import { IssueModel } from "../issues/IssueText";
import { undoSteps, useSession } from "./useSession";
import type { Commit } from "./waiting";

/** Said when a change is tried while a write awaits its answer: it is not made. */
export const WAIT_MODEL = "Not saved: the model was saving. Make the change again.";

/** What a screen inside the frame uses to change the model. */
export interface ModelWrites {
  /** Whether a change is taken now; when not, the wait notice is shown. */
  free(): boolean;
  /** One batch of edits built from the model shown; `null` when nothing was sent. */
  edit(label: string, edits: EditPlan): Promise<ApiResult<ModelWriteBody> | null>;
  /** Saves what was typed in a field, at its turn; `false` when nothing is (`waiting.ts`). */
  commit(change: Commit): boolean;
  /** A one-line notice that goes after 8 seconds. */
  say(text: string): void;
}

/** `GET /v1/schema`, once per screen, and what it says of the domains without a notation. */
export function useSchema(client: ApiClient): ApiResult<SchemaBody> | null {
  const [schema, setSchema] = useState<ApiResult<SchemaBody> | null>(null);
  useEffect(() => {
    let live = true;
    void client.getSchema().then((result) => {
      if (result.kind === "ok") learnDomains(result.data["x-domains"]);
      if (live) setSchema(result);
    });
    return () => {
      live = false;
    };
  }, [client]);
  return schema;
}

export interface ModelScreenProps {
  client: ApiClient;
  project: Project | null;
  /** The top bar's slot for the save state, the review count, Undo and Redo. */
  toolbar: HTMLElement | null;
}

/** What a screen gives the frame round it. */
interface FrameParts {
  /** Whether what it shows depends on the domain, so that it waits for the service to describe
   * one that the interface has no notation for. */
  byDomain?: boolean;
  heading: string;
  /** Why the screen's Run waits, first in the top bar; none for a screen without Run. */
  reason?: (state: SessionState, session: CanvasSession) => ReactNode;
  /** What the screen adds to the top bar, after Undo and Redo. */
  tools?: (parts: {
    state: SessionState;
    session: CanvasSession;
    writes: ModelWrites;
  }) => ReactNode;
  children: (props: {
    state: SessionState;
    model: Model;
    session: CanvasSession;
    writes: ModelWrites;
  }) => ReactNode;
}

/**
 * Loads the project's model in a session of its own and gives it to `children` once it is
 * shown; until then, says what it waits for or what the service said.
 */
export function ModelScreen({
  client,
  project,
  toolbar,
  heading,
  reason,
  tools,
  byDomain,
  children,
}: ModelScreenProps & FrameParts) {
  if (project === null) {
    return (
      <p className="screen-message" role="status">
        Opening the project…
      </p>
    );
  }
  return (
    <SessionFrame
      key={project.id}
      client={client}
      project={project}
      toolbar={toolbar}
      heading={heading}
      reason={reason}
      tools={tools}
      byDomain={byDomain}
    >
      {children}
    </SessionFrame>
  );
}

function SessionFrame({
  client,
  project,
  toolbar,
  heading,
  reason,
  tools: added,
  byDomain = false,
  children,
}: Omit<Parameters<typeof ModelScreen>[0], "project"> & { project: Project }) {
  const { settings } = useSettings();
  const [state, session] = useSession(client, project.id, undoSteps(settings));
  // The component types a rename's references are read from, as on the Canvas, so every
  // screen counts the same marks (issue 263); none until the schema answers.
  const schema = useSchema(client);
  const types = schema?.kind === "ok" ? (schema.data["x-component-types"] ?? null) : null;
  useEffect(() => session?.setTypes(types), [session, types]);
  if (state.status === "unavailable") {
    return (
      <div className="screen-message">
        <ServiceProblem result={state.loadProblem} />
      </div>
    );
  }
  if (state.model === null || session === null) {
    return <Waiting why="A large model takes a few seconds.">Loading the model…</Waiting>;
  }
  if (byDomain && isUnfamiliar(state.model.domain) && schema?.kind !== "ok") {
    // What the model may hold is the service's to say; nothing is shown on a guess.
    return schema === null ? (
      <Waiting why="The service says what a model of this kind holds.">Loading the model…</Waiting>
    ) : (
      <div className="screen-message">
        <ServiceProblem result={schema} />
      </div>
    );
  }
  return (
    <ModelFrame
      state={state}
      model={state.model}
      session={session}
      toolbar={toolbar}
      heading={heading}
      reason={reason}
      tools={added}
    >
      {children}
    </ModelFrame>
  );
}

/**
 * The frame round a model that a session holds: the top bar's tools, the notices and the
 * review list above what the screen shows. The Data and Experiment screens load a session of
 * their own (`ModelScreen`); the Canvas gives it its own for a model it shows as an outline.
 */
export function ModelFrame({
  state,
  model,
  session,
  toolbar,
  heading,
  reason,
  tools: added,
  link,
  onShow,
  shows,
  children,
}: FrameParts & {
  state: SessionState;
  model: Model;
  session: CanvasSession;
  toolbar: HTMLElement | null;
  /** What comes and goes in the top bar with the model (`ModelTools`). */
  link?: ReactNode;
  /** Shows a change of the review list, where the screen can (`ReviewList`). */
  onShow?: (item: Change) => void;
  /** Whether `onShow` can show a change (`ReviewList`). */
  shows?: (item: Change) => boolean;
}) {
  const frame = useFrame(session, state.failing, WAIT_MODEL);
  const { free, say } = frame;
  const [openReview, setOpenReview] = useState(0);

  // "N changes to review" moves the focus to the list.
  useLayoutEffect(() => {
    if (openReview > 0) document.getElementById("review-heading")?.focus();
  }, [openReview]);

  const writes: ModelWrites = useMemo(
    () => ({
      free,
      edit: (label, edits) =>
        free() ? session.write(editsWrite(label, edits)) : Promise.resolve(null),
      commit: (change) => session.commit(change),
      say,
    }),
    [free, say, session],
  );

  const marks = useMemo(() => marksOf(state), [state]);

  const busy = state.busy;

  const tools = (
    <ModelTools
      state={state}
      reason={reason?.(state, session) ?? null}
      link={link}
      changes={marks.length}
      onReview={() => setOpenReview((count) => count + 1)}
      undo={() => {
        if (free()) void session.undo();
      }}
      redo={() => {
        if (free()) void session.redo();
      }}
    >
      {added?.({ state, session, writes })}
    </ModelTools>
  );

  return (
    <IssueModel.Provider value={model}>
      <ModelContexts state={state} session={session} review={frame.review}>
        <div className="model-screen" aria-busy={busy}>
          {toolbar ? createPortal(tools, toolbar) : tools}
          <h1 className="visually-hidden">{heading}</h1>
          <div className="screen-notices" aria-live="polite">
            <ModelNotices
              {...{ state, session, frame }}
              reloaded="The model has been reloaded; undo history was cleared."
            />
          </div>
          {marks.length > 0 ? (
            <div className="screen-review">
              <ReviewList
                marks={marks}
                model={model}
                {...(onShow ? { onShow } : {})}
                {...(shows ? { shows } : {})}
              />
            </div>
          ) : null}
          {children({ state, model, session, writes })}
        </div>
      </ModelContexts>
    </IssueModel.Provider>
  );
}
