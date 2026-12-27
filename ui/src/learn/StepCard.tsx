/**
 * The lesson's step card (spec 4 "Learn and Build modes"; `docs/design/canvas-interactions.md`
 * "Learn mode on the canvas"; `docs/design/wireframes/01b-canvas-learn.svg`; AKS-124).
 *
 * "Step k of n", the step's heading and text, Back and Next, and "Exit lesson". Before the
 * exercise comes "Run it": the learner runs the model as it is, and the card gives its answer
 * (issue 598). The last
 * step is the exercise: its Change text, each of the exercise's edits with the value the
 * model shown holds and the value it sets, "Make the change" (the edits as one batch, one
 * undo step, under the Save rule), the choices under "What do you think will happen?",
 * and Run, available once the change is made, a choice is picked and the Canvas's Run
 * rule allows a run. Run starts the template's experiment (none for an `optimization`
 * model) and opens the Run monitor. The right choice is not shown here.
 */
import { ArrowLeftIcon, ArrowRightIcon, CheckCircleIcon, PlayIcon } from "@phosphor-icons/react";
import { useCallback, useId, useLayoutEffect, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import type { Model, RunTarget } from "../api/types";
import type { Route } from "../app/router";
import { notationOf } from "../canvas/notations/registry";
import { editsWrite } from "../canvas/plans";
import type { CanvasSession, SessionState } from "../canvas/session";
import { countAsTry, runBlocked, WAIT } from "../canvas/Toolbar";
import { useMounted } from "../components/useMounted";
import { type Learning, useLearning, type Version } from "./LearnContext";
import {
  changeMade,
  changeRows,
  type Inline,
  isOwnVersion,
  paragraphs,
  RUN_IT,
  stepAt,
  stepsOf,
  valueText,
} from "./lesson";
import { answerOf } from "./measure";
import { failed, type LessonRun, useLessonRun } from "./useLessonRun";

/** Why the step card's Run waits, before the Canvas's own reasons. */
export const MAKE_THE_CHANGE = "Make the change to run.";
/** Why "Next" waits at "Run it". */
export const RUN_FIRST = "Run the model to go on.";
export const CHOOSE_FIRST = "Choose what you think will happen to run.";

function Text({ text }: { text: string }) {
  return (
    <>
      {paragraphs(text).map((parts: Inline[], index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: paragraphs have no other identity
        <p key={index}>
          {parts.map((part, at) =>
            part.code ? (
              // biome-ignore lint/suspicious/noArrayIndexKey: parts have no other identity
              <code key={at}>{part.text}</code>
            ) : (
              part.text
            ),
          )}
        </p>
      ))}
    </>
  );
}

/** Whether the model shown holds the exercise's change. */
export function exerciseMade(learning: Learning, model: Model): boolean {
  const edits = learning.template.exercise?.edits ?? [];
  return changeMade(model, edits) ?? learning.sent;
}

/** What the model shown is to the lesson. */
function versionOf(learning: Learning, model: Model): Version {
  if (exerciseMade(learning, model)) return "exercised";
  return isOwnVersion(learning.original, model) ? "own" : "original";
}

/** Said beside a first run of anything but the lesson's own model. */
const OF_WHICH: Record<Version, string | null> = {
  original: null,
  own: "You have changed the model, so this run is of your version of it.",
  exercised: "The model already has the exercise's change, so both of your runs will have it.",
};

/** Whether the run has not ended yet, as far as is known. */
function isGoing(run: LessonRun | null): boolean {
  return run !== null && run.body === null && run.state !== "gone" && !failed(run);
}

/** What the run of the model as it is says, and what there is to know of it until then. */
function FirstRun({
  learning,
  run,
  of,
  onGo,
}: {
  learning: Learning;
  run: LessonRun | null;
  /** The model that ran, or that would. */
  of: Version;
  onGo: (route: Route) => void;
}) {
  return (
    <>
      {OF_WHICH[of] !== null ? <p className="notice">{OF_WHICH[of]}</p> : null}
      <div role="status">
        {run === null ? null : run.body !== null ? (
          <p className="first-answer">
            <CheckCircleIcon aria-hidden="true" size={16} weight="fill" />
            <span>Your run: {answerOf(learning.template, run.body)}</span>
          </p>
        ) : isGoing(run) ? (
          <p>Running…</p>
        ) : (
          <p>This run ended without an answer.</p>
        )}
      </div>
      {run !== null && failed(run) ? (
        <button
          type="button"
          className="link"
          onClick={() => onGo({ screen: "monitor", projectId: learning.projectId, runId: run.id })}
        >
          See what happened
        </button>
      ) : null}
    </>
  );
}

export function StepCard({
  client,
  learning,
  model,
  state,
  session,
  present,
  what,
  target,
  onGo,
}: {
  client: ApiClient;
  learning: Learning;
  model: Model;
  state: SessionState;
  session: CanvasSession;
  /** Whether the model has what the step names. */
  present: boolean;
  /** What the step names, in words: "block" on the Canvas, "part of the plan" for a plan. */
  what: string;
  /** The target chosen beside Run, where it is not the model's own. */
  target: RunTarget | null;
  onGo: (route: Route) => void;
}) {
  const { update, keep, exit } = useLearning();
  const mounted = useMounted();
  const [notice, setNotice] = useState<string | null>(null);
  const name = useId();
  const { lesson, step, template } = learning;
  const count = stepsOf(lesson).length;
  const shown = stepAt(lesson, step);
  const exercise = shown === lesson.exercise;
  const isRunIt = shown === RUN_IT;
  const edits = template.exercise?.edits ?? [];
  const made = exerciseMade(learning, model);
  const first = useLessonRun(client, learning.projectId, learning.firstRun);
  const blocked = runBlocked(state);
  const missing = isRunIt
    ? null
    : !made
      ? MAKE_THE_CHANGE
      : learning.prediction === null
        ? CHOOSE_FIRST
        : null;
  const reason = missing ?? blocked?.reason ?? null;
  const answered = first?.body != null;
  // An answer of the lesson's own model is not run for again, which could only lose it. One of
  // another version is, once the model shown is no longer that version, unless it has the
  // exercise's change: that run would be no "before".
  const isBefore =
    isRunIt &&
    (!answered ||
      (!made && learning.firstModel !== null && isOwnVersion(learning.firstModel, model)));
  const waits = isRunIt && !answered ? RUN_FIRST : null;
  const next = useRef<HTMLButtonElement>(null);
  // The button that ran the model goes when the answer comes; the focus goes on to Next, before
  // the answer is painted, so that no key falls between the two.
  const pressed = useRef(false);
  useLayoutEffect(() => {
    if (!answered || !pressed.current) return;
    pressed.current = false;
    if (document.activeElement === document.body) next.current?.focus();
  }, [answered]);

  // Where the card scrolls with what is below it, a step is read from its start.
  const card = useRef<HTMLElement>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: for each step
  useLayoutEffect(() => {
    const column = card.current?.closest(".side-column");
    if (column) column.scrollTop = 0;
  }, [step]);

  const go = (to: number) => {
    setNotice(null);
    update({ step: Math.max(0, Math.min(count - 1, to)) });
  };

  const makeChange = useCallback(() => {
    if (!session.canWrite()) {
      if (session.getState().busy) setNotice(WAIT);
      return;
    }
    setNotice(null);
    void session.write(editsWrite(`exercise: ${lesson.exercise.heading}`, edits)).then((result) => {
      if (result?.kind === "ok" && mounted.current) update({ sent: true });
    });
  }, [session, edits, lesson.exercise.heading, update, mounted]);

  const run = useCallback(() => {
    const waits = runBlocked(session.getState());
    // It is a try of Run as any other, once the exercise is ready for one.
    if (missing === null) countAsTry(session, waits);
    if (reason !== null || waits !== null) return;
    const experiment =
      notationOf(model.domain).noExperiments === null ? (template.experiment ?? null) : null;
    const ran = session.getState().model ?? model;
    pressed.current = isRunIt;
    void session.startRun(experiment, target).then((result) => {
      if (result?.kind !== "ok") return;
      // The learner may have gone to another screen: the run is the lesson's all the same.
      if (isRunIt) {
        const firstOf = versionOf(learning, ran);
        keep(learning, {
          firstRun: result.data.run_id,
          firstOf,
          firstModel: firstOf === "original" ? null : ran,
        });
        return;
      }
      keep(learning, { runId: result.data.run_id, predicted: learning.prediction });
      if (!mounted.current) return;
      onGo({ screen: "monitor", projectId: learning.projectId, runId: result.data.run_id });
    });
  }, [
    reason,
    missing,
    isRunIt,
    session,
    model,
    template.experiment,
    target,
    keep,
    onGo,
    learning,
    mounted,
  ]);

  return (
    <section
      ref={card}
      className={exercise ? "step-card step-exercise" : "step-card"}
      aria-labelledby="step-heading"
      data-region="lesson"
      tabIndex={-1}
    >
      <div className="step-body">
        <p className="step-label small">
          {template.title} · Step {step + 1} of {count}
          {exercise ? " · Try it" : ""}
        </p>
        <h2 id="step-heading" className="subheading">
          {shown.heading}
        </h2>
        {!present ? (
          <p className="notice" role="status">
            This step's {what}, <code>{shown.component}</code>, is no longer in the model.
          </p>
        ) : null}
        {exercise ? (
          <>
            <h3 className="step-part">Change</h3>
            <Text text={lesson.exercise.change} />
            <ul className="change-list" aria-label="The change">
              {changeRows(model, edits).map((row, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: two edits may name one place
                <li key={`${index}:${row.where}`}>
                  <strong title={row.raw}>{row.where}</strong>: {valueText(row.now)} →{" "}
                  {valueText(row.to)}
                </li>
              ))}
            </ul>
            {made ? (
              <p className="change-made" role="status">
                <CheckCircleIcon aria-hidden="true" size={16} weight="fill" />
                The change is made.
              </p>
            ) : (
              <button
                type="button"
                className="secondary"
                aria-disabled={state.busy || state.failing || undefined}
                onClick={makeChange}
              >
                Make the change
              </button>
            )}
            {notice !== null ? <p className="notice">{notice}</p> : null}
            <fieldset className="choices prediction">
              <legend className="step-part">What do you think will happen?</legend>
              {lesson.exercise.choices.map((choice, index) => (
                <label key={choice.text} className="choice">
                  <input
                    type="radio"
                    name={name}
                    checked={learning.prediction === index}
                    onChange={() => update({ prediction: index })}
                  />
                  <span>{choice.text}</span>
                </label>
              ))}
            </fieldset>
          </>
        ) : (
          <>
            <Text text={shown.text} />
            {isRunIt ? (
              <FirstRun
                learning={learning}
                run={first}
                of={isGoing(first) || first?.body ? learning.firstOf : versionOf(learning, model)}
                onGo={onGo}
              />
            ) : null}
          </>
        )}
      </div>
      <div className="step-actions">
        {isBefore ? (
          <button
            type="button"
            className="primary"
            aria-disabled={reason !== null || isGoing(first) || undefined}
            aria-describedby={reason !== null ? "lesson-run-reason" : undefined}
            onClick={() => {
              if (!isGoing(first)) run();
            }}
          >
            <PlayIcon aria-hidden="true" size={16} weight="fill" />
            {first === null ? "Run the model" : "Run it again"}
          </button>
        ) : null}
        <div className="button-row">
          <button
            type="button"
            className="secondary"
            disabled={step === 0}
            onClick={() => go(step - 1)}
          >
            <ArrowLeftIcon aria-hidden="true" size={16} />
            Back
          </button>
          {exercise ? (
            <button
              type="button"
              className="primary"
              aria-disabled={reason !== null || undefined}
              aria-describedby={reason !== null ? "lesson-run-reason" : undefined}
              onClick={run}
            >
              <PlayIcon aria-hidden="true" size={16} weight="fill" />
              Run the exercise
            </button>
          ) : (
            <button
              type="button"
              ref={next}
              className={waits === null ? "primary" : "secondary"}
              aria-disabled={waits !== null || undefined}
              aria-describedby={waits !== null ? "lesson-next-reason" : undefined}
              onClick={() => {
                if (waits === null) go(step + 1);
              }}
            >
              Next
              <ArrowRightIcon aria-hidden="true" size={16} />
            </button>
          )}
        </div>
        {waits !== null ? (
          <p id="lesson-next-reason" className="small muted">
            {waits}
          </p>
        ) : null}
        {(exercise || isBefore) && reason !== null ? (
          <p id="lesson-run-reason" className="small muted">
            {reason}
          </p>
        ) : null}
        <button type="button" className="link" onClick={exit}>
          Exit lesson
        </button>
      </div>
    </section>
  );
}
