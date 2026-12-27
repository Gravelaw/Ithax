/**
 * What Results show above the headline card for the run of a lesson's exercise (spec 4
 * "Learn and Build modes", After the run; `docs/design/flows.md` step L9; AKS-124): the
 * choice picked, whether it is the right one or which one is, the key measure before and after,
 * the explanation, and the way on (issue 598): the lesson that follows, the model without the
 * lesson, or another lesson (Home), each of which ends this one.
 */
import { CheckCircleIcon, InfoIcon } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import type { SummaryBody, Template } from "../api/types";
import type { ProjectActions } from "../app/projectActions";
import type { Route } from "../app/router";
import { ServiceProblem } from "../components/ServiceProblem";
import { LESSON_UNREADABLE, useStartLesson } from "../screens/useStartLesson";
import type { Learning, Version } from "./LearnContext";
import { answerOf, changeText } from "./measure";
import { useLessonRun } from "./useLessonRun";

/** Where the two values come from, by the model of the first run. */
const TWO_RUNS: Record<Version, string> = {
  original: "From your two runs.",
  own: "From your two runs, of your own version of the model.",
  exercised: "From your two runs. The first already had the exercise's change.",
};

/** The key measure of the run before the exercise beside that of the exercise's own. */
function BeforeAndAfter({
  client,
  learning,
  after,
}: {
  client: ApiClient;
  learning: Learning;
  after: SummaryBody;
}) {
  const { template, projectId, firstRun } = learning;
  const before = useLessonRun(client, projectId, firstRun)?.body ?? null;
  const change = before === null ? null : changeText(template, before, after);
  return (
    <>
      <dl className="before-after">
        {before === null ? null : (
          <div>
            <dt>Before</dt>
            <dd>{answerOf(template, before)}</dd>
          </div>
        )}
        <div>
          <dt>After</dt>
          <dd>{answerOf(template, after)}</dd>
        </div>
        {change === null ? null : (
          <div>
            <dt>Difference</dt>
            <dd>{change}</dd>
          </div>
        )}
      </dl>
      {before === null ? null : <p className="small muted">{TWO_RUNS[learning.firstOf]}</p>}
    </>
  );
}

/** The lesson that follows this one, while the service has it; `null` where none does. */
function useNext(client: ApiClient, { template }: Learning): Template | null {
  const [found, setFound] = useState<Template | null>(null);
  const id = template.next ?? null;
  useEffect(() => {
    if (id === null) return;
    let open = true;
    void client.getTemplate(id).then((read) => {
      if (open && read.kind === "ok") setFound(read.data.template);
    });
    return () => {
      open = false;
    };
  }, [client, id]);
  return found?.id === id ? found : null;
}

export function LessonResult({
  client,
  after,
  learning,
  projects,
  onGo,
  onExit,
}: {
  client: ApiClient;
  projects: ProjectActions;
  /** What the exercise's run found. */
  after: SummaryBody;
  learning: Learning;
  onGo: (route: Route) => void;
  onExit: () => void;
}) {
  const { exercise } = learning.lesson;
  const picked = learning.predicted === null ? undefined : exercise.choices[learning.predicted];
  const right = exercise.choices.find((choice) => choice.right);
  const next = useNext(client, learning);
  const { starting, problem, unreadable, start } = useStartLesson(projects);
  return (
    <section className="lesson-result" aria-labelledby="lesson-result-heading">
      <p className="step-label small">{learning.template.title} · The exercise's answer</p>
      <h2 id="lesson-result-heading" className="subheading">
        {exercise.heading}
      </h2>
      {picked ? <p>You predicted: {picked.text}</p> : null}
      {picked?.right ? (
        <p className="lesson-verdict">
          <CheckCircleIcon aria-hidden="true" size={16} weight="fill" />
          That is right.
        </p>
      ) : right ? (
        <p className="lesson-verdict">
          <InfoIcon aria-hidden="true" size={16} weight="fill" />
          The right answer: {right.text}
        </p>
      ) : null}
      <BeforeAndAfter client={client} learning={learning} after={after} />
      <p>{exercise.explanation}</p>
      <div className="button-row">
        {next === null ? null : (
          <button
            type="button"
            className="primary"
            aria-disabled={starting !== null || projects.busy || undefined}
            onClick={() => void start(next, { after: learning.projectId })}
          >
            Next lesson: {next.title}
          </button>
        )}
        <button
          type="button"
          className={next === null ? "primary" : "secondary"}
          onClick={() => {
            onExit();
            onGo({ screen: "home", projectId: null });
          }}
        >
          Try another lesson
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => {
            onExit();
            onGo({ screen: "canvas", projectId: learning.projectId });
          }}
        >
          Change it yourself
        </button>
      </div>
      <p className="muted small" role="status">
        {starting === null ? null : "Starting the lesson…"}
      </p>
      {unreadable ? <p role="alert">{LESSON_UNREADABLE}</p> : null}
      <ServiceProblem result={problem} />
    </section>
  );
}
