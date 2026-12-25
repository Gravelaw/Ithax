/**
 * The Canvas of a model whose domain has no notation (spec 3 "Canvas behaviour", A domain the
 * Canvas cannot draw; issue 581; `docs/design/wireframes/12-outline.svg`): the model as
 * written, in words, read-only. The frame round it is the other screens' (`ModelFrame`), so
 * the save state, Undo, Redo, and the review of outside changes work as everywhere.
 */
import { useCallback, useMemo, useState } from "react";
import type { ComponentType, Model, Project } from "../../api/types";
import type { Route } from "../../app/router";
import { Pane } from "../../panes/Pane";
import { ExperimentPicker, experimentShown } from "../ExperimentPicker";
import { ModelFrame } from "../ModelFrame";
import { experiments, issueComponent } from "../model";
import { useModelKeys } from "../modelKeys";
import { notationOf } from "../notations/registry";
import { ProblemsList } from "../ProblemsList";
import type { Change } from "../review";
import { type CanvasSession, marksOf, type SessionState } from "../session";
import { RunButton, RunReason, useRun } from "../Toolbar";
import { type Chosen, Facts, OutlineSections, RowLink } from "./OutlineRows";
import { allRows, namedBy, outlineOf, type Row, rowAt } from "./outline";
import "./outline.css";

export function OutlineScreen({
  project,
  toolbar,
  onGo,
  state,
  model,
  session,
  types,
}: {
  project: Project;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  state: SessionState;
  model: Model;
  session: CanvasSession;
  types: Record<string, ComponentType>;
}) {
  const notation = notationOf(model.domain);
  const outline = useMemo(() => outlineOf(model, types), [model, types]);
  const rows = useMemo(() => allRows(outline), [outline]);
  const marks = useMemo(() => marksOf(state), [state]);
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [experiment, setExperiment] = useState<string | null>(null);

  // A model without experiments of its own runs without one, as a chain does.
  const listed = notation.noExperiments === null ? experiments(model) : [];
  const shown = experimentShown(listed, experiment)?.id;
  const run = useRun(session, project.id, shown ?? null, onGo);
  const undo = useCallback(() => {
    if (session.canWrite()) void session.undo();
  }, [session]);
  const redo = useCallback(() => {
    if (session.canWrite()) void session.redo();
  }, [session]);
  useModelKeys(undo, redo, run);

  const show = useCallback((path: string) => setChosen({ path }), []);
  const showChange = ({ ref }: Change) => {
    const section = outline.sections.find(
      ({ key, rows }) =>
        key === ref.key && (ref.kind === "top" || rows.some(({ id }) => id === ref.id)),
    );
    const row = section?.rows.find(({ id }) => ref.kind === "top" || id === ref.id);
    if (row !== undefined) show(row.path);
  };
  const selected = rows.find(({ path }) => path === chosen?.path);

  return (
    <ModelFrame
      state={state}
      model={model}
      session={session}
      toolbar={toolbar}
      heading="Canvas"
      reason={(now) => (
        <RunReason
          state={now}
          onErrors={() => document.getElementById("problems-heading")?.closest("section")?.focus()}
        />
      )}
      tools={({ state: now }) => (
        <>
          {notation.noExperiments === null ? (
            <ExperimentPicker listed={listed} shown={shown} onChoose={setExperiment} />
          ) : null}
          <RunButton state={now} onRun={run} />
        </>
      )}
      onShow={showChange}
    >
      {() => (
        <div className="outline-screen">
          <div className="outline-body">
            <section
              className="outline-main"
              data-region="outline"
              aria-labelledby="outline-heading"
              tabIndex={-1}
            >
              <p className="notice" role="note">
                Ithax cannot draw {notation.words} models yet. This is the model as it is written.
                To change it, ask an assistant or edit the model file. You can still run it and see
                its results.
              </p>
              <header className="outline-head">
                <h2 className="title" id="outline-heading">
                  {outline.name ?? project.name}
                </h2>
                {outline.description === null ? null : <p>{outline.description}</p>}
                <Facts facts={outline.facts} onShow={show} />
              </header>
              <OutlineSections outline={outline} level={3} {...{ chosen, marks }} onShow={show} />
            </section>
            <Pane
              name="side-panel"
              side="right"
              called="the side panel"
              as="aside"
              className="outline-side"
              data-region="side"
              aria-label="Row details"
              tabIndex={-1}
              title={<p className="muted small">Details</p>}
            >
              <Details row={selected} rows={rows} onShow={show} />
            </Pane>
          </div>
          <ProblemsList
            model={model}
            issues={state.issues}
            checking={state.checking}
            onChoose={(issue) => {
              const component = issueComponent(issue, model);
              const row =
                rowAt(rows, issue.path) ??
                rows.find(({ id, path }) => id === component && path.startsWith("/components/"));
              if (row !== undefined) show(row.path);
            }}
          />
        </div>
      )}
    </ModelFrame>
  );
}

/** The row selected, again, with each setting on a line of its own and the rows that name it. */
function Details({
  row,
  rows,
  onShow,
}: {
  row: Row | undefined;
  rows: readonly Row[];
  onShow: (path: string) => void;
}) {
  if (row === undefined) {
    return <p className="muted">Select a row to read each of its settings here.</p>;
  }
  const naming = namedBy(rows, row.path);
  return (
    <section className="panel-section" aria-labelledby="row-heading">
      <h2 className="heading mono" id="row-heading">
        {row.id}
      </h2>
      <p className="muted">{row.kind}</p>
      <Facts facts={row.facts} onShow={onShow} />
      {naming.length === 0 ? null : (
        <div>
          <h3 className="subheading">Named by</h3>
          <ul className="outline-naming">
            {naming.map(({ id, path }) => (
              <li key={path}>
                <RowLink text={id} to={path} onShow={onShow} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
