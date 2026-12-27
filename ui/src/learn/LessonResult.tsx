/**
 * What Results show above the headline card for the run of a lesson's exercise (spec 4
 * "Learn and Build modes", After the run; `docs/design/flows.md` step L9; AKS-124): the
 * choice picked, whether it is the right one or which one is, the key measure before and after
 * (issue 598), the explanation, and the way
 * on: another lesson (Home, ending this one) or back to the canvas.
 */
import { CheckCircleIcon, InfoIcon } from "@phosphor-icons/react";
import type { ApiClient } from "../api/client";
import type { SummaryBody } from "../api/types";
import type { Route } from "../app/router";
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

export function LessonResult({
  client,
  after,
  learning,
  onGo,
  onExit,
}: {
  client: ApiClient;
  /** What the exercise's run found. */
  after: SummaryBody;
  learning: Learning;
  onGo: (route: Route) => void;
  onExit: () => void;
}) {
  const { exercise } = learning.lesson;
  const picked = learning.predicted === null ? undefined : exercise.choices[learning.predicted];
  const right = exercise.choices.find((choice) => choice.right);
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
        <button
          type="button"
          className="primary"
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
          onClick={() => onGo({ screen: "canvas", projectId: learning.projectId })}
        >
          Back to the model
        </button>
      </div>
    </section>
  );
}
