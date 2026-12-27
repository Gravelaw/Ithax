/**
 * What the last run answered, over the bottom of the drawing (spec 3 "Canvas behaviour", After a
 * run; `docs/design/design-system.md` "After a run"; issues 269, 1064): Results' headline, the run
 * it is of, its option, the key measure where nothing stands out, a way to hide it with the marks on the blocks, and a way
 * to the whole. It says only what a finding, a warning or the key measure says.
 */
import { WarningIcon } from "@phosphor-icons/react";
import { useId, useState } from "react";
import type { ApiClient } from "../api/client";
import type { SummaryBody } from "../api/types";
import type { Route } from "../app/router";
import { metricWords, whenText } from "../results/display";
import { headline, keyMeasure, NO_FINDING } from "../results/report";
import { scenariosOf, warningsOf } from "../results/summary";
import { type LastAnswer, useLastDone } from "./ModelAbout";

const QUIET = "Nothing stands out.";

/** What a run answered, in a line: Results' headline, or that nothing stands out. */
export function answerText({ findings, summary }: SummaryBody): string {
  const text = headline(findings, summary);
  return text === NO_FINDING ? QUIET : text;
}

/** The warnings of a run, which come before its answer (issue 1017). */
export function RunWarnings({ body }: { body: SummaryBody }) {
  return warningsOf(body.summary).map(({ code, path, message, hint }) => (
    <p key={`${code} ${path} ${message}`} className="model-warning">
      <WarningIcon aria-hidden="true" size={16} weight="fill" />
      <span>
        <span className="mono">{code}</span> {message}
        {hint === null ? null : ` ${hint}`}
      </span>
    </p>
  ));
}

export function AnswerCard({
  answer: { run, body },
  options,
  option,
  hasMarks,
  isShown,
  projectId,
  onOption,
  onShow,
  onGo,
  region,
}: {
  answer: LastAnswer;
  options: readonly string[];
  option: string;
  /** Whether the drawing shows the numbers of an option on its items. */
  hasMarks: boolean;
  isShown: boolean;
  projectId: string;
  onOption: (option: string) => void;
  onShow: (isShown: boolean) => void;
  onGo: (route: Route) => void;
  /** The region it stands in, where nothing round it says so: F6 goes on from there. */
  region?: string;
}) {
  const heading = useId();
  const text = answerText(body);
  const model = run.chain?.members.at(-1)?.id;
  // A finding names its own block's numbers; beside it, another block's would mislead.
  const measure = text === QUIET ? keyMeasure(body.summary, option) : null;
  const when = body.model_changed === true ? "The model has changed since the run of" : "Run of";
  return (
    <section
      className={isShown ? "answer-card" : "answer-card hidden-run"}
      data-region-of={region}
      aria-labelledby={isShown ? heading : undefined}
      aria-label={isShown ? undefined : "The last run"}
    >
      {isShown ? (
        <div className="answer-text">
          <RunWarnings body={body} />
          <h2 className="heading" id={heading}>
            {text}
          </h2>
          <p className="small">
            <span>
              {when} {whenText(run.created)}
            </span>
            {model === undefined ? null : <span>{model}, the last model of the chain</span>}
            {options.length > 1 && (hasMarks || measure !== null) ? (
              <label className="inline-field">
                <span>Option</span>
                <select value={option} onChange={(event) => onOption(event.target.value)}>
                  {options.map((id) => (
                    <option key={id}>{id}</option>
                  ))}
                </select>
              </label>
            ) : null}
            {measure === null ? null : (
              <span>
                {metricWords(measure.name)}, {measure.text}
              </span>
            )}
          </p>
        </div>
      ) : null}
      <div className="answer-buttons">
        {/* One button for both, so that it keeps the focus when it is pressed. */}
        <button type="button" className="secondary" onClick={() => onShow(!isShown)}>
          {isShown ? "Hide the run" : "Show the last run"}
        </button>
        {isShown ? (
          <button
            type="button"
            className="primary"
            onClick={() => onGo({ screen: "results", projectId, runId: run.run_id })}
          >
            See all results
          </button>
        ) : null}
      </div>
    </section>
  );
}

/** The card of a view that shows none of the run's numbers itself: a plan's and the outline's. */
export function LastAnswerCard({
  client,
  projectId,
  revision,
  onGo,
  region,
}: {
  client: ApiClient;
  projectId: string;
  revision: number | undefined;
  onGo: (route: Route) => void;
  region: string;
}) {
  const { answer } = useLastDone(client, projectId, revision);
  const [isShown, setIsShown] = useState(true);
  const [option, setOption] = useState("");
  if (answer === null || answer === "none") return null;
  const options = scenariosOf(answer.body.summary).map(({ id }) => id);
  return (
    <AnswerCard
      {...{ answer, options, isShown, projectId, onGo, region }}
      option={options.includes(option) ? option : (options[0] ?? "")}
      hasMarks={false}
      onOption={setOption}
      onShow={setIsShown}
    />
  );
}
