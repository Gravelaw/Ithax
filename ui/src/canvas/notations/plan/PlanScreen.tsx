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
import {
  type ClipboardEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import { createPortal } from "react-dom";
import type { ApiClient } from "../../../api/client";
import type { Model, Project } from "../../../api/types";
import type { Route } from "../../../app/router";
import { useLessonFor } from "../../../learn/LearnContext";
import { stepAt } from "../../../learn/lesson";
import { StepCard } from "../../../learn/StepCard";
import { NumbersLink } from "../../../numbers/NumbersLink";
import { LastAnswerCard } from "../../AnswerCard";
import { hasExpression } from "../../expression";
import { ModelContexts, ModelNotices, ModelTools, useFrame } from "../../frame";
import { pointer } from "../../model";
import { useModelKeys } from "../../modelKeys";
import { hasOwn, own } from "../../own";
import { ProblemsList } from "../../ProblemsList";
import { editsWrite } from "../../plans";
import { ReviewList } from "../../ReviewParts";
import { NextRun, RunOptions } from "../../RunOptions";
import { targetSent, useRunTarget } from "../../RunTarget";
import { type CanvasSession, marksOf, type SessionState } from "../../session";
import { RunButton, RunReason, useRun, WAIT } from "../../Toolbar";
import { byLook, hasNoDecisions, listed } from "../../toFillIn";
import { planCommit } from "../../waiting";
import { Sets, Tables } from "./DataTables";
import { Diagram } from "./Diagram";
import { emptyCellPath, grownBy } from "./data";
import { Filters } from "./Filters";
import { PlanParameters } from "./PlanParameters";
import { cellsOf, filteredPaste, pasteEdits } from "./paste";
import { constraintsOf, isIndexed, isPlanned, solveWithScip, variablesOf } from "./plan";
import { Scenarios } from "./Scenarios";
import {
  ADD_DECISION,
  type Build,
  Decisions,
  declared,
  Goal,
  Limits,
  type PlanContext,
  SolverLimits,
} from "./Table";

type View = "table" | "diagram";

/** The blank plan's guide to its first decision (spec 3 "An empty plan"). */
function EmptyPlan() {
  return (
    <div className="plan-empty" role="note" aria-label="An empty plan">
      <p className="subheading">Start with a decision</p>
      <p>
        A decision is something you can choose, such as how many tables to make. Add one, say in the
        goal what it is worth, then add the limits that hold you back.
      </p>
      <p className="muted small">Or start from a template on Home.</p>
    </div>
  );
}

/** What a plan with a formula is solved by, and what it then does without. */
function SolverOfFormulas({ ctx }: { ctx: PlanContext }) {
  const { model } = ctx;
  return (
    <div className="notice" data-testid="nonlinear-notice">
      <p>
        This plan has a formula, which the solver SCIP takes. It finds the best plan, and gives no
        shadow prices.
        {hasOwn(model, "trade_off") ? " It cannot weigh several goals yet." : ""}
      </p>
      {own(model.run, "engine") === "scip" ? null : (
        <p>
          <button
            type="button"
            className="secondary small-button"
            disabled={ctx.readOnly}
            onClick={() => ctx.edit("solve with SCIP", solveWithScip)}
          >
            Solve with SCIP
          </button>
        </p>
      )}
    </div>
  );
}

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
  const { free, say } = frame;
  const [focusPath, setFocusPath] = useState<string | null>(null);
  // The path of the field to show, for the page that it is on: a new object for each time.
  const [asked, setAsked] = useState<PlanContext["asked"]>(null);
  const show = useCallback((path: string) => {
    setFocusPath(path);
    setAsked({ path });
  }, []);
  // Whether "Write a formula" was pressed: a plan that has one shows the fields in any case.
  const [writes, setWrites] = useState(false);
  const [isWorded, setWorded] = useState(false);
  const marks = useMemo(
    () => marksOf({ baseline: state.baseline, model, types: state.types, told: state.told }),
    [state.baseline, model, state.types, state.told],
  );
  // A Learn lesson on this project: the step card, and the row its step highlights.
  const { learning } = useLessonFor(project.id);
  const learnTarget = learning ? stepAt(learning.lesson, learning.step).component : null;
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
          ["input", "> button"]
            .map((control) => `[data-path="${CSS.escape(path)}"] ${control}`)
            .concat(`select[data-path="${CSS.escape(path)}"]`)
            .join(", "),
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
    (label: string, change: Build, then?: string) => {
      if (!free()) return;
      const before = session.getState().model;
      void session.write(editsWrite(label, change)).then((result) => {
        // A new row's name takes the focus.
        if (result?.kind !== "ok" || before === null) return;
        const path = then ?? grownBy(before, result.data.model);
        // Not while another field is typed in: the focus is the user's there.
        const typing = document.activeElement?.matches("input, select, textarea");
        if (path !== null && !typing) show(path);
      });
    },
    [free, session, show],
  );

  const commit = useCallback<PlanContext["commit"]>(
    (...change) => session.commit(planCommit(state.rowKeys, ...change)),
    [session, state.rowKeys],
  );

  /** A block of spreadsheet cells fills the table from the field with the focus on; one cell is
   * the field's own paste. */
  const onPaste = (event: ClipboardEvent<HTMLElement>) => {
    const path = (event.target as Element).closest<HTMLElement>("[data-path]")?.dataset.path;
    const cells = cellsOf(event.clipboardData.getData("text/plain"));
    if (path === undefined || cells === null || readOnly) return;
    const found = (event.target as Element).closest<HTMLElement>("[data-filtered]")?.dataset;
    const paste =
      found === undefined ? pasteEdits(model, path, cells) : filteredPaste(found.filtered);
    if (paste === null) return;
    // The field itself, told by `preventDefault`, then forgets what was typed in it; it keeps
    // that when nothing is pasted, so it is not told.
    event.preventDefault();
    if ("refused" in paste) say(paste.refused);
    if ("refused" in paste || !free()) {
      event.stopPropagation();
      return;
    }
    edit(paste.label, (now) => {
      const again = pasteEdits(now, path, cells);
      return again !== null && "edits" in again ? again.edits : null;
    });
  };

  // An optimization model's run takes no experiment (spec 3 `POST .../runs`).
  const where = useRunTarget(client);
  const issues = listed(state.issues, model);
  // The first thing to fill in: a limit's first number, or a plan's first decision.
  const [first] = byLook(issues, model).unset;
  const toFirst = () => {
    const [decision] = variablesOf(model);
    if (decision === undefined) {
      setView("table");
      requestAnimationFrame(() => document.getElementById(ADD_DECISION)?.focus());
    } else if (first?.code === "E177") {
      open(first.path);
    } else if (first !== undefined) {
      open(`${first.path}${pointer([String(decision.item.id)])}`);
    }
  };
  const run = useRun(session, project.id, null, onGo, targetSent(where, model), toFirst);
  const undo = useCallback(() => {
    if (!locked) void session.undo();
  }, [session, locked]);
  const redo = useCallback(() => {
    if (!locked) void session.redo();
  }, [session, locked]);

  useModelKeys(undo, redo, run);

  const open = (path: string) => {
    setView("table");
    show(emptyCellPath(model, path));
  };

  const tools = (
    <ModelTools
      state={state}
      reason={
        <>
          <RunReason state={state} onUnset={toFirst} />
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
      link={<NumbersLink {...{ client, project, model, onGo }} />}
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
    readsAs: indexed || nonlinear || isWorded || isPlanned(model),
    issues,
    readOnly,
    marks,
    edit,
    commit,
    asked,
    keys: state.rowKeys,
    learn: learnTarget,
    formulas: nonlinear || writes,
    onFormulas: () => {
      setWrites(true);
      setAsked({ path: "/objective/expression" });
      setFocusPath("/objective/expression");
    },
    words: isWorded,
    onWords: () => {
      setWorded(true);
      setFocusPath("/constraints/0/soft/penalty");
    },
    actions: {
      edit: (label, edits) =>
        edit(label, (now) => (typeof edits === "function" ? edits(now) : edits)),
      commit: (change) => session.commit(change),
    },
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
      <div className="plan-table-view" onPasteCapture={onPaste}>
        {readOnly ? null : (
          <p className="muted small">
            Numbers in a spreadsheet? Copy the cells and paste them into a field here: they fill it
            and the fields to the right and below.
          </p>
        )}
        <Decisions ctx={ctx} />
        <Goal ctx={ctx} />
        <Limits ctx={ctx} />
        <Sets ctx={ctx} />
        <Filters ctx={ctx} />
        <Tables ctx={ctx} />
        <PlanParameters ctx={ctx} />
        <Scenarios ctx={ctx} />
        <SolverLimits ctx={ctx} />
      </div>
    ) : (
      <div className="plan-diagram-box">
        <Diagram model={model} issues={issues} onOpen={open} />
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
            {nonlinear ? <SolverOfFormulas ctx={ctx} /> : null}
            {indexed ? (
              <p className="notice" data-testid="indexed-notice">
                This plan is indexed: some decisions and limits repeat over sets, with numbers from
                tables. Change the sets and the tables below the limits; add a term, which says how
                a table counts, in the model file or with an assistant. A run solves every repeat,
                and Results names each one, as in ship[north,city].
              </p>
            ) : null}
            <ReviewList
              marks={marks}
              model={model}
              shows={(item) =>
                item.after !== undefined &&
                ((item.ref.kind === "top" && item.ref.key === "objective") ||
                  item.ref.kind === "map" ||
                  (item.ref.kind === "list" &&
                    (item.ref.key === "variables" || item.ref.key === "constraints")))
              }
              onShow={(item) => {
                const ref = item.ref;
                if (ref.kind === "top") open("/objective/sense");
                else if (ref.kind === "map") open(pointer([ref.key, ref.id]));
                else if (ref.kind === "list") {
                  const rows = ref.key === "variables" ? variablesOf(model) : constraintsOf(model);
                  const found = rows.find((row) => row.item.id === ref.id);
                  if (found) open(`/${ref.key}/${found.index}/id`);
                }
              }}
            />
            {hasNoDecisions(model) ? <EmptyPlan /> : null}
            {views}
          </section>
          <LastAnswerCard
            client={client}
            checking={state.checking}
            projectId={project.id}
            revision={state.revision}
            onGo={onGo}
            region="plan"
          />
          <ProblemsList
            model={model}
            issues={issues}
            checking={state.checking}
            onChoose={(issue) => open(issue.path)}
          />
        </div>
        {learning ? (
          <div className="side-column">
            <StepCard
              client={client}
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
