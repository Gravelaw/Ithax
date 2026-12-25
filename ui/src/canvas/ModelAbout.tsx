/**
 * What the side panel says of the model when nothing is selected (issue 845; spec 3 "Canvas
 * behaviour", The side panel): its name, its question, how long the experiment in the top bar
 * runs, the key measure and the answer of the last run that is done.
 *
 * The question is the model's description, of which the first sentence is shown and the rest on
 * asking. The key measure is the one a comparison's headline names first, until a template names
 * its own (`key_measure`, spec 4).
 */
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import type { Experiment, Model, Run, SummaryBody } from "../api/types";
import type { Route } from "../app/router";
import { metricWords, whenText } from "../results/display";
import { headline, keyMeasure, NO_FINDING } from "../results/report";
import { shown } from "./model";
import { own } from "./own";
import { useRunChanges } from "./useSession";

/** The last run that is done, with what it answered. */
export interface LastAnswer {
  run: Run;
  body: SummaryBody;
}

/** The answer of the project's newest `done` run, read again when a run of it changes. */
export function useLastAnswer(client: ApiClient, pid: string): LastAnswer | null {
  const changes = useRunChanges(client, pid);
  const [answer, setAnswer] = useState<LastAnswer | null>(null);
  const held = answer?.run.run_id;
  // biome-ignore lint/correctness/useExhaustiveDependencies: a run event asks for the runs again
  useEffect(() => {
    let open = true;
    void (async () => {
      // No answer to either leaves what is shown; Results tells the problem.
      const listed = await client.listRuns(pid);
      if (!open || listed.kind !== "ok") return;
      const run = listed.data.filter((each) => each.state === "done").at(-1);
      if (run === undefined || run.run_id === held) return;
      const summary = await client.getSummary(run.run_id);
      if (open && summary.kind === "ok") setAnswer({ run, body: summary.data });
    })();
    return () => {
      open = false;
    };
  }, [client, pid, changes, held]);
  return answer;
}

/** Text of the model file, which one edited by hand can hold as anything. */
function textOf(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

/** What a run answered, in a line: Results' headline, or that nothing stands out. */
function answerText({ body: { findings, summary } }: LastAnswer): string {
  const text = headline(findings, summary);
  return text === NO_FINDING ? "Nothing stands out." : text;
}

/** A description as its first sentence and the rest, which is empty where there is one. */
export function firstSentence(text: string): [string, string] {
  const end = /[.?!](?=\s+[\p{Lu}\d])/u.exec(text);
  if (end === null) return [text.trim(), ""];
  return [text.slice(0, end.index + 1).trim(), text.slice(end.index + 1).trim()];
}

export function ModelAbout({
  model,
  fallback,
  experiment,
  answer,
  projectId,
  onGo,
}: {
  model: Model;
  /** The project's name, for a model that has none. */
  fallback: string;
  /** The experiment chosen in the top bar. */
  experiment: Experiment | undefined;
  answer: LastAnswer | null;
  projectId: string;
  onGo: (route: Route) => void;
}) {
  const meta = own(model, "meta");
  const [question, rest] = firstSentence(textOf(own(meta, "description")));
  const length = own(experiment, "length");
  const measure = answer === null ? null : keyMeasure(answer.body.summary);
  return (
    <section className="panel-section model-about" aria-labelledby="model-heading">
      <h2 className="heading" id="model-heading">
        {textOf(own(meta, "name")) || fallback}
      </h2>
      {question === "" ? null : <p>{question}</p>}
      {rest === "" ? null : (
        <details>
          <summary>More about this model</summary>
          <p>{rest}</p>
        </details>
      )}
      <dl>
        {length === undefined ? null : (
          <>
            <dt>Run length</dt>
            <dd>{shown(length)}</dd>
          </>
        )}
        {measure === null ? null : (
          <>
            <dt>Key measure</dt>
            <dd>
              {metricWords(measure.name)}, {measure.text}
            </dd>
          </>
        )}
        <dt>Last answer</dt>
        <dd>
          {answer === null ? (
            "None yet. Press Run to get one."
          ) : (
            <>
              {answerText(answer)}{" "}
              <span className="muted">From the run of {whenText(answer.run.created)}.</span>{" "}
              <button
                type="button"
                className="link"
                onClick={() => onGo({ screen: "results", projectId, runId: answer.run.run_id })}
              >
                See the results
              </button>
            </>
          )}
        </dd>
      </dl>
    </section>
  );
}
