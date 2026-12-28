/**
 * The Canvas of a model whose domain has no notation (spec 3 "Canvas behaviour", A domain the
 * Canvas cannot draw; issue 581; `docs/design/wireframes/12-outline.svg`): the model as
 * written, in words, read-only. The frame round it is the other screens' (`ModelFrame`), so
 * the save state, Undo, Redo, and the review of outside changes work as everywhere.
 */
import {
  type KeyboardEvent,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { ApiClient } from "../../api/client";
import type { ComponentType, Issue, Model, Project } from "../../api/types";
import type { Route } from "../../app/router";
import { Pane } from "../../panes/Pane";
import { LastAnswerCard } from "../AnswerCard";
import { experimentShown } from "../ExperimentPicker";
import { ModelFrame } from "../ModelFrame";
import { experiments, issueComponent } from "../model";
import { useModelKeys } from "../modelKeys";
import { notationOf } from "../notations/registry";
import { ProblemsList } from "../ProblemsList";
import { MarkChip } from "../ReviewParts";
import { NextRun, RunOptions } from "../RunOptions";
import { targetSent, useRunTarget } from "../RunTarget";
import { type Change, changeKind } from "../review";
import { type CanvasSession, marksOf, type SessionState } from "../session";
import { RunButton, RunReason, useRun } from "../Toolbar";
import { byLook } from "../toFillIn";
import {
  type Chosen,
  Facts,
  ModelFacts,
  markAt,
  OutlineSections,
  RowLink,
  useAsked,
} from "./OutlineRows";
import { allRows, namedBy, outlineOf, type Row, rowAt } from "./outline";
import "./outline.css";

/** The key of the heading, which shows the model's name and, under it, its description. */
const HEADING = "/meta";
const HEADED = ["/meta/name", "/meta/description"];

export function OutlineScreen({
  client,
  project,
  toolbar,
  onGo,
  state,
  model,
  session,
  types,
}: {
  client: ApiClient;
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
  const where = useRunTarget(client);
  const run = useRun(session, project.id, shown ?? null, onGo, targetSent(where, model), () =>
    toFirst(),
  );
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
  // A name that is no text stands with the other values, and the heading does not show it.
  const headed = HEADED.filter((place) => outline.facts.every(({ at }) => at !== place));
  const headingMark = (among: readonly Change[]) =>
    headed.map((at) => markAt(among, at)).find((mark) => mark !== undefined);
  const nameMark = headingMark(marks);
  const firstRow = (part: string) => outline.sections.find(({ key }) => key === part)?.rows[0];
  /** The key of the first thing that shows a change, if anything does: nothing shows a list
   * that was emptied, or a value that was taken out. */
  const changeKey = (item: Change) => {
    const { ref } = item;
    if (ref.kind === "top") {
      if (headingMark([item]) !== undefined) return HEADING;
      const value = outline.facts.find(({ at }) => markAt([item], at) !== undefined);
      return value?.at ?? firstRow(ref.key)?.key;
    }
    const listed = outline.sections.filter(({ key }) => key === ref.key);
    return listed.flatMap((one) => one.rows).find((row) => row.reviewed === ref.id)?.key;
  };
  const showChange = (item: Change) => {
    const key = changeKey(item);
    if (key !== undefined) choose(key);
  };
  const chooseIssue = (issue: Issue) => {
    const component = issueComponent(issue, model);
    const row =
      rowAt(rows, issue.path) ??
      rows.find(({ id, path }) => id === component && path.startsWith("/components/"));
    // A problem of the model itself shows the value or the list it is in, or the heading.
    const value = outline.facts.find(({ at }) => `${issue.path}/`.startsWith(`${at}/`));
    const part = firstRow(issue.path.split("/")[1] ?? "");
    choose(row?.key ?? value?.at ?? part?.key ?? HEADING);
  };
  const toFirst = () => {
    const [first] = byLook(state.issues, model).unset;
    if (first !== undefined) chooseIssue(first);
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, as the screen opens
  useEffect(() => {
    if (session.takeFirst()) toFirst();
  }, [session]);
  const selected = rows.find(({ key }) => key === chosen?.key);
  /** Lets the row go, and with it its details. The keyboard goes back to its name, or to the rows
   * where its page is turned or the model it is in is closed. */
  const close = () => {
    const name = main.current?.querySelector<HTMLElement>(".outline-name[aria-current]");
    if (name) name.focus();
    else if (!main.current?.contains(document.activeElement)) main.current?.focus();
    setChosen(null);
    // The rows are wider now, so the name may stand elsewhere.
    requestAnimationFrame(() => name?.scrollIntoView?.({ block: "nearest" }));
  };
  // A row that a script or an undo takes away takes its details with it, and the keyboard with them.
  const last = useRef<string | null>(null);
  useLayoutEffect(() => {
    const gone = selected === undefined && chosen !== null && chosen.key === last.current;
    last.current = selected?.key ?? null;
    if (!gone) return;
    setChosen(null);
    if (document.activeElement === document.body) main.current?.focus();
  }, [selected, chosen]);
  const closeOnEscape = (event: KeyboardEvent) => {
    // Escape also ends a drag of the divider and closes the pane's size menu.
    const isOwn = (event.target as Element).closest(".pane-divider, .pane-sizes") !== null;
    const isHeld = selected !== undefined && !event.defaultPrevented && !isOwn;
    if (event.key === "Escape" && isHeld) close();
  };
  const shownRows = { chosen, asked, marks, onShow: show };
  const heading = useRef<HTMLHeadingElement>(null);
  const main = useRef<HTMLElement>(null);
  useAsked(shownRows, HEADING, heading);
  const hasOptions = notation.hasTarget;
  const choice = { model, experiments: { listed, shown, onChoose: setExperiment }, where };

  return (
    <ModelFrame
      state={state}
      model={model}
      session={session}
      toolbar={toolbar}
      heading="Model"
      reason={(now) => (
        <>
          <RunReason
            state={now}
            onErrors={() =>
              document.getElementById("problems-heading")?.closest("section")?.focus()
            }
            onUnset={toFirst}
          />
          {hasOptions ? <NextRun {...choice} /> : null}
        </>
      )}
      tools={({ state: now }) => (
        <>
          <RunButton state={now} onRun={run} />
          {hasOptions ? <RunOptions {...choice} /> : null}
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
              ref={main}
              onKeyDown={closeOnEscape}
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
                {nameMark === undefined ? null : <MarkChip kind={changeKind(nameMark)} />}
                {outline.description === null ? null : <p>{outline.description}</p>}
                <ModelFacts facts={outline.facts} {...shownRows} />
              </header>
              <OutlineSections outline={outline} level={3} {...shownRows} />
            </section>
            {selected === undefined ? null : (
              <Pane
                name="side-panel"
                side="right"
                called="the side panel"
                as="aside"
                className="outline-side"
                data-region="side"
                aria-label="Row details"
                tabIndex={-1}
                collapses={false}
                onClose={close}
                onKeyDown={closeOnEscape}
                title={<p className="muted small">Details</p>}
              >
                <Details row={selected} rows={rows} onShow={show} />
              </Pane>
            )}
          </div>
          <LastAnswerCard
            client={client}
            checking={state.checking}
            projectId={project.id}
            revision={state.revision}
            onGo={onGo}
            region="outline"
          />
          <ProblemsList
            model={model}
            issues={state.issues}
            checking={state.checking}
            onChoose={chooseIssue}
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
  row: Row;
  rows: readonly Row[];
  onShow: (path: string) => void;
}) {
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
