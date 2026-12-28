/**
 * Starting a template's lesson (spec 4 "Learn and Build modes"; AKS-124), from Home's gallery and
 * from the end of another lesson (issue 598): the template first, then the project it is played
 * in, one lesson at a time.
 */
import { useState } from "react";
import type { ApiResult } from "../api/client";
import type { Project, Template } from "../api/types";
import type { ProjectActions } from "../app/projectActions";
import { useMounted } from "../components/useMounted";
import { parseLesson, stepsOf } from "../learn/lesson";
import { recentOrder } from "./RecentProjects";

/** Said when a served template's lesson does not read (the service serves only those that do). */
export const LESSON_UNREADABLE = "This template's lesson cannot be read.";

/** The newest available project in which the lesson of `template` is under way (#97). One made
 * from the template through Build, or whose lesson was left, is the user's own work (issue 1140). */
export function lessonProjectIn(projects: readonly Project[], tid: string): Project | undefined {
  return recentOrder(projects).find(
    ({ available, template, lesson_step }) =>
      available && template === tid && typeof lesson_step === "number",
  );
}

interface How {
  /** Whether the lesson starts over in a new project, though one was made for it before. */
  isNew?: boolean;
  /** The project of a lesson that this one follows: its place is let go of. */
  after?: string;
}

export function useStartLesson(
  actions: ProjectActions,
  onListed: (listed: ApiResult<Project[]>) => void = () => undefined,
) {
  const [starting, setStarting] = useState<string | null>(null);
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const [unreadable, setUnreadable] = useState(false);
  // An answer that arrives after the screen was left neither navigates nor sets state.
  const mounted = useMounted();

  /**
   * Reads the template and its lesson, then resumes it in the project already made from
   * the template, at its step, or makes the project (#97: one project per lesson, not a new
   * one at each start, unless a new one is asked for); one at a time.
   */
  const start = async (template: Pick<Template, "id">, { isNew = false, after }: How = {}) => {
    // Not while another project action is pending, which it would conflict with.
    if (starting !== null || actions.busy) return;
    setStarting(template.id);
    setProblem(null);
    setUnreadable(false);
    // One action of App's queue, from the template's read to the project opened: no removal,
    // rename or step's write runs in between, and the project and its step are read as they
    // are when it starts (reviews of pull request 201).
    await actions.run(async (api) => {
      const read = await api.template(template.id);
      if (!mounted.current) return;
      if (read.kind !== "ok") {
        setProblem(read);
        return;
      }
      const lesson = parseLesson(read.data.lesson);
      if (lesson === null) {
        setUnreadable(true);
        return;
      }
      const listed = await api.list();
      if (!mounted.current) return;
      // A project is made only once the list shows none for this lesson: a list that cannot
      // be read is shown, never taken as empty (review of pull request 201).
      if (listed.kind !== "ok") {
        setProblem(listed);
        return;
      }
      onListed(listed);
      let project = isNew ? undefined : lessonProjectIn(listed.data, template.id);
      const step = Math.min(project?.lesson_step ?? 0, stepsOf(lesson).length - 1);
      if (project === undefined) {
        const made = await api.create({ name: read.data.template.title, template: template.id });
        if (!mounted.current) return;
        if (made.kind !== "ok") {
          setProblem(made);
          return;
        }
        project = made.data;
      }
      await actions.lesson(api, project, read.data, lesson, step, after);
    });
    if (mounted.current) setStarting(null);
  };

  return { starting, problem, unreadable, start };
}
