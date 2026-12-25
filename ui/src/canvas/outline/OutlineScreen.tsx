/**
 * The Canvas of a model whose domain has no notation (spec 3 "Canvas behaviour", A domain the
 * Canvas cannot draw; issue 581; `docs/design/wireframes/12-outline.svg`): the model as
 * written, in words, read-only. The frame round it is the other screens' (`ModelFrame`), so
 * the save state, Undo, Redo, and the review of outside changes work as everywhere.
 */
import { useCallback, useMemo, useRef, useState } from "react";
import type { ComponentType, Model, Project } from "../../api/types";
import type { Route } from "../../app/router";
import { Pane } from "../../panes/Pane";
import { ExperimentPicker, experimentShown } from "../ExperimentPicker";
import { ModelFrame } from "../ModelFrame";
import { experiments, issueComponent } from "../model";
import { useModelKeys } from "../modelKeys";
import { notationOf } from "../notations/registry";
import { ProblemsList } from "../ProblemsList";
import { MarkChip } from "../ReviewParts";
import { type Change, changeKind } from "../review";
import { type CanvasSession, marksOf, type SessionState } from "../session";
import { RunButton, RunReason, useRun } from "../Toolbar";
import {
  type Chosen,
  Facts,
  factKey,
  ModelFacts,
  OutlineSections,
  RowLink,
  topMark,
  useAsked,
} from "./OutlineRows";
import { allRows, namedBy, outlineOf, type Row, rowAt } from "./outline";
import "./outline.css";

/** The key of the model's name and description, which `meta` holds. */
const HEADING = factKey("meta");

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

  const asked = useRef<Chosen | null>(null);
  const choose = useCallback((key: string) => {
    const next = { key };
    asked.current = next;
    setChosen(next);
  }, []);
  const show = (path: string) => {
    const row = rows.find((one) => one.path === path);
    if (row !== undefined) choose(row.key);
  };
  /** The key of the first thing shown of the model's top-level `part`, if anything is, as
   * nothing is of an empty list: a row, a single value or the heading. */
  const partKey = (part: string) => {
    const isShown = part === "meta" || outline.facts.some(({ of }) => of === part);
    const row = outline.sections.find(({ key }) => key === part)?.rows[0];
    return row?.key ?? (isShown ? factKey(part) : undefined);
  };
  const changeKey = ({ ref }: Change) => {
    if (ref.kind === "top") return partKey(ref.key);
    const listed = outline.sections.filter(({ key }) => key === ref.key);
    return listed.flatMap((one) => one.rows).find((row) => row.reviewed === ref.id)?.key;
  };
  const showChange = (item: Change) => {
    const key = changeKey(item);
    if (key !== undefined) choose(key);
  };
  const selected = rows.find(({ key }) => key === chosen?.key);
  const metaMark = topMark(marks, "meta");
  const shownRows = { chosen, asked, marks, onShow: show };
  const heading = useRef<HTMLHeadingElement>(null);
  useAsked(shownRows, HEADING, heading);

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
      shows={(item) => changeKind(item) !== "removed" && changeKey(item) !== undefined}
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
                <h2 className="title" id="outline-heading" ref={heading} tabIndex={-1}>
                  {outline.name ?? project.name}
                </h2>
                {metaMark === undefined ? null : <MarkChip kind={changeKind(metaMark)} />}
                {outline.description === null ? null : <p>{outline.description}</p>}
                <ModelFacts facts={outline.facts} {...shownRows} />
              </header>
              <OutlineSections outline={outline} level={3} {...shownRows} />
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
              // A problem of the model itself shows the part it is in.
              choose(row?.key ?? partKey(issue.path.split("/")[1] ?? "") ?? HEADING);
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
