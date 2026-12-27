/**
 * The lesson being played (spec 4 "Learn and Build modes"; AKS-124): which project it is
 * for, the template and its lesson, the step reached, the prediction chosen, whether
 * "Make the change" was accepted, and the exercise's run. It is held by the interface only
 * while it is open: the project folder holds only what spec 3 lists, so a reload ends it.
 */
import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import type { Model, Template } from "../api/types";
import type { Lesson } from "./lesson";

/** The model as the lesson has it, the learner's own version, or one that already holds the
 * exercise's change. */
export type Version = "original" | "own" | "exercised";

export interface Learning {
  projectId: string;
  template: Template;
  lesson: Lesson;
  /** The model the lesson is written for, as the template has it. */
  original: Model;
  /** The step shown, a place in `stepsOf(lesson)`, whose last is the exercise. */
  step: number;
  /** The index of the choice picked, or `null`. */
  prediction: number | null;
  /** Whether "Make the change" was accepted (counts for edits `changeMade` cannot read). */
  sent: boolean;
  /** The run of "Run it", of the model before the exercise. */
  firstRun: string | null;
  /** What the model was when that run was started. */
  firstOf: Version;
  /** That model itself, where it was not the lesson's own. */
  firstModel: Model | null;
  /** The exercise's run, once started, and the choice picked when it was started. */
  runId: string | null;
  predicted: number | null;
}

type LearningChange = Partial<Omit<Learning, "projectId" | "template" | "lesson" | "original">>;

export interface LearnControls {
  learning: Learning | null;
  start(learning: Learning): void;
  update(change: LearningChange): void;
  /** Keeps what a run started for a lesson answered, whether or not its card is still shown,
   * unless another lesson was opened meanwhile. */
  keep(of: Learning, change: LearningChange): void;
  exit(): void;
}

const NONE: LearnControls = {
  learning: null,
  start: () => undefined,
  update: () => undefined,
  keep: () => undefined,
  exit: () => undefined,
};

export const LearnContext = createContext<LearnControls>(NONE);

export function useLearning(): LearnControls {
  return useContext(LearnContext);
}

/** The lesson for one project, or `null` when none is played on it. */
export function useLessonFor(projectId: string): LearnControls & { learning: Learning | null } {
  const controls = useLearning();
  return controls.learning?.projectId === projectId ? controls : { ...controls, learning: null };
}

export function LearnProvider({
  children,
  initial = null,
}: {
  children: ReactNode;
  initial?: Learning | null;
}) {
  const [learning, setLearning] = useState<Learning | null>(initial);
  const start = useCallback((next: Learning) => setLearning(next), []);
  const update = useCallback<LearnControls["update"]>(
    (change) => setLearning((current) => (current === null ? null : { ...current, ...change })),
    [],
  );
  const keep = useCallback<LearnControls["keep"]>(
    ({ lesson }, change) =>
      setLearning((current) => (current?.lesson === lesson ? { ...current, ...change } : current)),
    [],
  );
  const exit = useCallback(() => setLearning(null), []);
  const value = useMemo(
    () => ({ learning, start, update, keep, exit }),
    [learning, start, update, keep, exit],
  );
  return <LearnContext.Provider value={value}>{children}</LearnContext.Provider>;
}

/** A new lesson on `projectId`, at its first step. */
export function newLearning(
  projectId: string,
  template: Template,
  lesson: Lesson,
  original: Model,
): Learning {
  return {
    projectId,
    template,
    lesson,
    original,
    step: 0,
    prediction: null,
    sent: false,
    firstRun: null,
    firstOf: "original",
    firstModel: null,
    runId: null,
    predicted: null,
  };
}
