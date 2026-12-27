/**
 * The Canvas screen of an `optimization` model, a plan (spec 3 "Screens" 2 and "Canvas
 * behaviour", Optimization models; `docs/design/canvas-interactions.md` "The model and the
 * canvas"; owner review choice 4; `docs/design/wireframes/09-optimization.svg`).
 *
 * Two views of the same model, with a switch: the Table view, where the decisions
 * (variables), the goal (objective) and the limits (constraints) are added, edited and
 * removed, each change one batch of `set_path` and `remove_path` edits (`plan.ts`) and one
 * undo step; and the Diagram view, which draws each decision as a card linked to the goal
 * and the limits that use it. Saving, undo and redo, validation, Run, the review of an
 * outside change and the one-write rule are the Canvas's own (`CanvasSession`): while a
 * write awaits its answer no button changes the plan, and a field's change waits its turn.
 */
import { GraphIcon, TableIcon } from "@phosphor-icons/react";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import type { ApiClient } from "../../../api/client";
import type { Model, Project } from "../../../api/types";
import type { Route } from "../../../app/router";
import { useLessonFor } from "../../../learn/LearnContext";
import { StepCard } from "../../../learn/StepCard";
import { LastAnswerCard } from "../../AnswerCard";
import { hasExpression } from "../../expression";
import { ModelContexts, ModelNotices, ModelTools, useFrame } from "../../frame";
import { useModelKeys } from "../../modelKeys";
import { ProblemsList } from "../../ProblemsList";
import { editsWrite } from "../../plans";
import { ReviewList } from "../../ReviewParts";
import { NextRun, RunOptions } from "../../RunOptions";
import { targetSent, useRunTarget } from "../../RunTarget";
import { type CanvasSession, marksOf, type SessionState } from "../../session";
import { RunButton, RunReason, useRun, WAIT } from "../../Toolbar";
import { planCommit } from "../../waiting";
import { Diagram } from "./Diagram";
import { constraintsOf, isIndexed, variablesOf } from "./plan";
import {
  type Build,
  Decisions,
  declared,
  Goal,
  Limits,
  type PlanContext,
  SolverLimits,
} from "./Table";
import { everyNothingToDecide, WarningMark } from "./warnings";

type View = "table" | "diagram";

export function PlanScreen({
  client,
  project,
  toolbar,
  onGo,
  state,
  model,
  session,
}: {
  client: ApiClient;
  project: Project;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  state: SessionState;
  model: Model;
  session: CanvasSession;
}) {
  const readOnly = state.failing;
  const busy = state.busy;
  const locked = readOnly || busy;
  const [view, setView] = useState<View>("table");
  const frame = useFrame(session, readOnly, WAIT);
  const { free } = frame;
  const [focusPath, setFocusPath] = useState<string | null>(null);
  const marks = useMemo(
    () => marksOf({ baseline: state.baseline, model, types: state.types }),
    [state.baseline, model, state.types],
  );
  // A Learn lesson on this project: the step card, and the row its step highlights.
  const { learning } = useLessonFor(project.id);
  const learnTarget = learning
    ? (learning.lesson.steps[learning.step] ?? learning.lesson.exercise).component
    : null;
  const stepKey = learning ? `${learning.step}:${learnTarget}` : null;

  // Each Learn step shows the Table view and scrolls its row into view.
  useEffect(() => {
    if (stepKey === null) return;
    setView("table");
    const frame = requestAnimationFrame(() =>
      document.querySelector(".learn-target")?.scrollIntoView?.({ block: "nearest" }),
    );
    return () => cancelAnimationFrame(frame);
  }, [stepKey]);

  // Opens a field (from the Diagram view, the problems list or a new row) once it is drawn:
  // the field its path names, else the nearest one above it.
  useEffect(() => {
    if (focusPath === null || view !== "table") return;
    const frame = requestAnimationFrame(() => {
      const field = (path: string) =>
        document.querySelector<HTMLElement>(
          `[data-path="${CSS.escape(path)}"] input, select[data-path="${CSS.escape(path)}"]`,
        );
      // The field the path names, else the nearest above it, else that row's name.
      let path = focusPath;
      while (path !== "") {
        const found = field(path) ?? field(`${path}/id`);
        if (found) {
          found.focus();
          break;
        }
        path = path.slice(0, path.lastIndexOf("/"));
      }
      setFocusPath(null);
    });
    return () => cancelAnimationFrame(frame);
  }, [focusPath, view]);

  const edit = useCallback(
    (label: string, change: Build) => {
      if (!free()) return;
      const before = session.getState().model;
      void session.write(editsWrite(label, change)).then((result) => {
        // A new row's name takes the focus.
        if (result?.kind !== "ok" || before === null) return;
        for (const key of ["variables", "constraints"]) {
          const was = Array.isArray(before[key]) ? before[key].length : 0;
          const now = Array.isArray(result.data.model[key])
            ? (result.data.model[key] as unknown[]).length
            : 0;
          // Not while another field is typed in: the focus is the user's there.
          const typing = document.activeElement?.matches("input, select, textarea");
          if (now === was + 1 && !typing) setFocusPath(`/${key}/${now - 1}/id`);
        }
      });
    },
    [free, session],
  );

  const commit = useCallback<PlanContext["commit"]>(
    (...change) => session.commit(planCommit(state.rowKeys, ...change)),
    [session, state.rowKeys],
  );

  // An optimization model's run takes no experiment (spec 3 `POST .../runs`).
  const where = useRunTarget(client);
  const run = useRun(session, project.id, null, onGo, targetSent(where, model));
  const undo = useCallback(() => {
    if (!locked) void session.undo();
  }, [session, locked]);
  const redo = useCallback(() => {
    if (!locked) void session.redo();
  }, [session, locked]);

  useModelKeys(undo, redo, run);

  const open = (path: string) => {
    setView("table");
    setFocusPath(path);
  };

  const tools = (
    <ModelTools
      state={state}
      reason={
        <>
          <RunReason state={state} />
          <NextRun model={model} where={where} />
        </>
      }
      changes={marks.length}
      onReview={() => {
        requestAnimationFrame(() => document.getElementById("review-heading")?.focus());
      }}
      undo={undo}
      redo={redo}
      keys
    >
      <RunButton state={state} onRun={run} />
      <RunOptions model={model} where={where} />
    </ModelTools>
  );

  const indexed = isIndexed(model);
  const nonlinear = hasExpression(model);
  const ctx: PlanContext = {
    model,
    indexed,
    readsAs: indexed || nonlinear,
    issues: state.issues,
    readOnly,
    marks,
    edit,
    commit,
    keys: state.rowKeys,
    learn: learnTarget,
  };
  const present =
    learnTarget === null ||
    (declared(learnTarget) === "objective"
      ? model.objective !== undefined
      : [...variablesOf(model), ...constraintsOf(model)].some(
          (row) => row.item.id === declared(learnTarget),
        ));
  const views: ReactNode =
    view === "table" ? (
      <div className="plan-table-view">
        <Decisions ctx={ctx} />
        <Goal ctx={ctx} />
        <Limits ctx={ctx} />
        <SolverLimits ctx={ctx} />
      </div>
    ) : (
      <div className="plan-diagram-box">
        <Diagram model={model} issues={state.issues} onOpen={open} />
      </div>
    );

  return (
    <ModelContexts state={state} session={session} review={frame.review}>
      <div className={`plan-screen${learning ? " plan-learning" : ""}`} aria-busy={busy}>
        {toolbar ? createPortal(tools, toolbar) : tools}
        <h1 className="visually-hidden">Model</h1>
        <div className="plan-centre">
          <div className="canvas-notices" aria-live="polite">
            <ModelNotices {...{ state, session, frame }} />
          </div>
          <section
            className="plan-main"
            data-region="plan"
            aria-labelledby="plan-heading"
            tabIndex={-1}
          >
            <div className="plan-head">
              <h2 className="title" id="plan-heading">
                Plan: decisions, a goal and limits
              </h2>
              <WarningMark messages={everyNothingToDecide(state.issues, model)} />
              <fieldset className="view-switch">
                <legend className="visually-hidden">View</legend>
                <button
                  type="button"
                  aria-pressed={view === "table"}
                  onClick={() => setView("table")}
                >
                  <TableIcon aria-hidden="true" size={16} />
                  Table
                </button>
                <button
                  type="button"
                  aria-pressed={view === "diagram"}
                  onClick={() => setView("diagram")}
                >
                  <GraphIcon aria-hidden="true" size={16} />
                  Diagram
                </button>
              </fieldset>
            </div>
            {nonlinear ? (
              <p className="notice" data-testid="nonlinear-notice">
                This plan is nonlinear: its goal or some limits are expressions, read out beside
                them. Change an expression in the model file or with an assistant.
              </p>
            ) : null}
            {indexed ? (
              <p className="notice" data-testid="indexed-notice">
                This plan is indexed: some decisions and limits repeat over sets, with numbers from
                tables. The views show them as written; change their sets, tables and terms in the
                model file or with an assistant. A run solves every repeat, and Results names each
                one, as in ship[north,city].
              </p>
            ) : null}
            <ReviewList
              marks={marks}
              model={model}
              shows={(item) =>
                item.after !== undefined &&
                ((item.ref.kind === "top" && item.ref.key === "objective") ||
                  (item.ref.kind === "list" &&
                    (item.ref.key === "variables" || item.ref.key === "constraints")))
              }
              onShow={(item) => {
                const ref = item.ref;
                if (ref.kind === "top") open("/objective/sense");
                else if (ref.kind === "list") {
                  const rows = ref.key === "variables" ? variablesOf(model) : constraintsOf(model);
                  const found = rows.find((row) => row.item.id === ref.id);
                  if (found) open(`/${ref.key}/${found.index}/id`);
                }
              }}
            />
            {views}
          </section>
          <LastAnswerCard
            client={client}
            projectId={project.id}
            revision={state.revision}
            onGo={onGo}
            region="plan"
          />
          <ProblemsList
            model={model}
            issues={state.issues}
            checking={state.checking}
            onChoose={(issue) => open(issue.path)}
          />
        </div>
        {learning ? (
          <div className="side-column">
            <StepCard
              learning={learning}
              model={model}
              state={state}
              session={session}
              present={present}
              what="part of the plan"
              target={targetSent(where, model)}
              onGo={onGo}
            />
          </div>
        ) : null}
      </div>
    </ModelContexts>
  );
}
