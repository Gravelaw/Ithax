/**
 * The Canvas screen of a `routing` model (`docs/specs/domains/routing.md` "In the app"; issue
 * 627): its depots and stops as tables, and each kind of vehicle as a form. The frame round it
 * is the other screens' (`ModelFrame`), so saving, Undo, Redo and the review of outside changes
 * work as everywhere. What is typed waits its turn while a write awaits its answer, as in a
 * plan's tables; a button's change and a choice do not.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ApiClient } from "../../../api/client";
import type { Issue, Model, Project } from "../../../api/types";
import type { Route } from "../../../app/router";
import { lackingParts } from "../../../issues/routingWords";
import { useLessonFor } from "../../../learn/LearnContext";
import { stepAt } from "../../../learn/lesson";
import { StepCard } from "../../../learn/StepCard";
import { NumbersLink } from "../../../numbers/NumbersLink";
import { LastAnswerCard } from "../../AnswerCard";
import { ModelFrame, type ModelWrites } from "../../ModelFrame";
import { components, issueParameter, issueSetting, issuesByPlace } from "../../model";
import { useModelKeys } from "../../modelKeys";
import { type AskedParameter, issueField, Parameters } from "../../Parameters";
import { ProblemsList } from "../../ProblemsList";
import { NextRun, RunOptions } from "../../RunOptions";
import { targetSent, useRunTarget } from "../../RunTarget";
import { type Change, changeKind } from "../../review";
import { type CanvasSession, marksOf, type SessionState } from "../../session";
import { RunButton, RunReason, useRun } from "../../Toolbar";
import { byLook } from "../../toFillIn";
import { addEdits, type Kind, partsOf, waysOf } from "./fleet";
import { type FleetContext, Places, Strangers, Vehicles } from "./Tables";
import "./fleet.css";

/** A part to turn to and the setting whose field takes the focus, else its name. */
interface Asked {
  /** Its place in the file: two parts of a file made by hand can have one name. */
  place: number;
  setting: string;
}

/** The field asked for, once it is drawn. */
function fieldOf({ place, setting }: Asked): HTMLElement | null {
  const part = document.querySelector(`[data-place="${place}"]`);
  const inside = (name: string) =>
    part?.querySelector<HTMLElement>(`[data-setting="${CSS.escape(name)}"] :is(input, select)`) ??
    null;
  return inside(setting) ?? inside("id");
}

export function FleetScreen({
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
  const [asked, setAsked] = useState<Asked | null>(null);
  const [parameter, setParameter] = useState<AskedParameter | null>(null);
  const marks = useMemo(() => marksOf(state), [state]);
  const { learning } = useLessonFor(project.id);
  const learn = learning ? stepAt(learning.lesson, learning.step).component : null;
  const step = learning ? `${learning.step}:${learn}` : null;
  useEffect(() => {
    if (step === null) return;
    const frame = requestAnimationFrame(() =>
      document.querySelector(".learn-target")?.scrollIntoView?.({ block: "nearest" }),
    );
    return () => cancelAnimationFrame(frame);
  }, [step]);
  useEffect(() => {
    if (asked === null) return;
    // Its page is turned to first (`Tables.tsx`).
    const frame = requestAnimationFrame(() => fieldOf(asked)?.focus());
    return () => cancelAnimationFrame(frame);
  }, [asked]);

  const where = useRunTarget(client);
  const target = targetSent(where, model);
  // It is solved once, so its run names no experiment.
  const run = useRun(session, project.id, null, onGo, target, () => toFirst());
  const undo = useCallback(() => {
    if (session.canWrite()) void session.undo();
  }, [session]);
  const redo = useCallback(() => {
    if (session.canWrite()) void session.redo();
  }, [session]);
  useModelKeys(undo, redo, run);

  const issues = useMemo(() => issuesByPlace(state.issues, model), [state.issues, model]);
  const add = async (writes: ModelWrites, kind: Kind) => {
    const result = await writes.edit(`add a ${kind}`, (shown) => addEdits(shown, kind));
    // Not while another field is typed in: the focus is the user's there.
    const isTyping = document.activeElement?.matches("input, select, textarea");
    if (result?.kind !== "ok" || isTyping) return;
    const added = partsOf(result.data.model, kind).at(-1);
    if (added) setAsked({ place: added.index, setting: "id" });
  };
  const context = (writes: ModelWrites): FleetContext => ({
    model,
    readOnly: state.failing,
    issues,
    marks,
    rowKeys: state.rowKeys,
    asked,
    learn,
    actions: { edit: (label, edits) => void writes.edit(label, edits) },
    add: (kind) => void add(writes, kind),
    commit: (change) => session.commit(change),
  });
  const show = (issue: Issue) => {
    const named = issueParameter(issue);
    if (named !== null) {
      setParameter({ id: named });
      requestAnimationFrame(() => document.getElementById(issueField(issue, named))?.focus());
      return;
    }
    if (issue.path === "/components" || lackingParts(issue, model) !== null) {
      // Of the fleet as a whole: what is lacking, or how much the vehicles carry.
      const lacks = (["depot", "stop", "vehicle"] as const).find(
        (kind) => partsOf(model, kind).length === 0,
      );
      const vehicle = partsOf(model, "vehicle")[0];
      if (lacks !== undefined) document.getElementById(`add-${lacks}`)?.focus();
      else if (vehicle) setAsked({ place: vehicle.index, setting: "capacity" });
      return;
    }
    const place = [...issuesByPlace([issue], model).keys()][0];
    const setting = issueSetting(issue)?.split("/")[1] ?? "id";
    if (place !== undefined) setAsked({ place, setting });
  };
  /** The first thing to fill in: a part that is lacking, as the reason beside Run says, or else a
   * setting. */
  const toFirst = () => {
    const { unset } = byLook(state.issues, model);
    const first = unset.find((issue) => lackingParts(issue, model) !== null) ?? unset[0];
    if (first !== undefined) show(first);
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, as the screen opens
  useEffect(() => {
    if (session.takeFirst()) toFirst();
  }, [session]);
  const shownId = ({ ref, after }: Change) =>
    ref.kind === "list" && ref.key === "components" && after !== undefined ? ref.id : null;
  const all = components(model);
  const ways = all.map(waysOf);
  const [hasDistances, hasTimes] = [
    ways.some(({ distances }) => distances > 0),
    ways.some(({ times }) => times > 0),
  ];

  return (
    <ModelFrame
      state={state}
      model={model}
      session={session}
      toolbar={toolbar}
      heading="Model"
      reason={(now) => (
        <>
          <RunReason state={now} onUnset={toFirst} />
          <NextRun model={model} where={where} />
        </>
      )}
      link={<NumbersLink {...{ client, project, model, onGo }} />}
      tools={({ state: now }) => (
        <>
          <RunButton state={now} onRun={run} />
          <RunOptions model={model} where={where} />
        </>
      )}
      onShow={(item) => {
        const place = all.findIndex(({ id }) => id === shownId(item));
        if (place >= 0) setAsked({ place, setting: "id" });
      }}
      shows={(item) => changeKind(item) !== "removed" && shownId(item) !== null}
    >
      {({ writes }) => {
        const ctx = context(writes);
        return (
          <div className={`plan-screen${learning ? " plan-learning" : ""}`}>
            <div className="plan-centre">
              <section
                className="plan-main"
                data-region="plan"
                aria-labelledby="fleet-heading"
                tabIndex={-1}
              >
                <div className="plan-head">
                  <h2 className="title" id="fleet-heading">
                    Deliveries: stops, vehicles and depots
                  </h2>
                </div>
                <p className="muted">
                  {hasDistances
                    ? "This model gives its distances in tables, from each place to others, so East and North only place the stops on the plot."
                    : "Distances are straight lines between the places. East and North take any one unit, such as km, and a vehicle's speed and its cost of distance go by the same one."}
                  {hasTimes ? " It gives its times in tables too, so no speed is used." : null}
                  {hasDistances || hasTimes
                    ? " Change the tables in the model file or with an assistant."
                    : null}
                </p>
                <Strangers ctx={ctx} />
                <Places
                  ctx={ctx}
                  kind="stop"
                  title="Stops"
                  about="who is visited, once each"
                  none="No stops yet."
                />
                <Vehicles ctx={ctx} />
                <Places
                  ctx={ctx}
                  kind="depot"
                  title="Depots"
                  about="where vehicles start and end"
                  none="No depots yet. Add one first: a vehicle starts there."
                />
                <Parameters
                  model={model}
                  issues={state.issues}
                  readOnly={state.failing}
                  actions={{ ...ctx.actions, commit: ctx.commit }}
                  asked={parameter}
                />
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
                issues={state.issues}
                checking={state.checking}
                onChoose={show}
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
                  present={learn === null || all.some(({ id }) => id === learn)}
                  what="stop, vehicle or depot"
                  target={target}
                  onGo={onGo}
                />
              </div>
            ) : null}
          </div>
        );
      }}
    </ModelFrame>
  );
}
