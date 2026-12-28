/**
 * What the side panel says of the model when nothing is selected (issue 845; spec 3 "Canvas
 * behaviour", The side panel): its name, its question, how long the experiment chosen for Run
 * runs, the key measure and the answer of the last run that is done.
 *
 * The question is the model's description, of which the first sentence is shown and the rest on
 * asking. The key measure is the one the run's `answer` states (spec 4), a template's own first.
 */
import { useEffect, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import type { Experiment, Model, Run, SummaryBody } from "../api/types";
import { startedRuns } from "../app/RunChip";
import type { Route } from "../app/router";
import { metricWords, whenText } from "../results/display";
import { headline, keyMeasure } from "../results/report";
import { RunWarnings } from "./AnswerCard";
import { shown } from "./model";
import { own } from "./own";
import { useRunFeed } from "./useSession";

/** The last run that is done, with what it answered. */
export interface LastAnswer {
  /** The run the user started: a chain, whose answer is its last model's (issue 1027). */
  run: Run;
  body: SummaryBody;
}

/** The run that ended last, which with several runs at once need not be the newest one. */
function endedLast(done: readonly Run[]): Run | undefined {
  return done.reduce<Run | undefined>(
    (last, run) => ((run.ended ?? "") >= (last?.ended ?? "") ? run : last),
    undefined,
  );
}

/** The run whose summary is the answer of `run`: itself, or the run of a chain's last model. */
const answersOf = (run: Run): string => run.chain?.members.at(-1)?.run_id ?? run.run_id;

/** What is known of the project's `done` runs: "none" where no run is done, and `null` while it
 * is not known or could not be read. */
export interface LastDone {
  /** The answer of the newest of them. */
  answer: LastAnswer | "none" | null;
  /** The id of the one that ended last. */
  ended: string | null;
}

/** How long the model rests before it is asked whether it is still the one that ran. */
const RESTS_MS = 1000;
/** How long after an answer that failed it is asked again, twice at most. */
const ASK_AGAIN_MS = 5000;

/** The project's `done` runs in short, read again when a run of it changes; and whether the
 * model is still the one that ran, after each change of its `revision` (issue 269). */
export function useLastDone(client: ApiClient, pid: string, revision = 0): LastDone {
  const { changes } = useRunFeed(client, pid);
  const [answer, setAnswer] = useState<LastAnswer | "none" | null>(null);
  const [ended, setEnded] = useState<string | null>(null);
  const held = answer === null || answer === "none" ? undefined : answersOf(answer.run);
  // The run and the revision that the answer shown was asked at.
  const asked = useRef({ run: "", revision });
  const latest = useRef(revision);
  useEffect(() => {
    latest.current = revision;
  }, [revision]);
  // biome-ignore lint/correctness/useExhaustiveDependencies: a run event asks for the runs again
  useEffect(() => {
    let open = true;
    void (async () => {
      // No answer to either leaves what is shown; Results tells the problem.
      const listed = await client.listRuns(pid);
      if (!open || listed.kind !== "ok") return;
      const done = listed.data.filter((each) => each.state === "done");
      setEnded(endedLast(done)?.run_id ?? "none");
      // A chain's models are runs too, and one of them is not the answer to what was asked.
      const run = startedRuns(listed.data)
        .filter(({ state }) => state === "done")
        .at(-1);
      if (run === undefined) setAnswer("none");
      if (run === undefined) return;
      if (answersOf(run) === held) {
        // A chain that took its last model's run again is newer, with the same answer.
        setAnswer((before) =>
          before === null || before === "none" || before.run.run_id === run.run_id
            ? before
            : { ...before, run },
        );
        return;
      }
      const before = latest.current;
      const summary = await client.getSummary(answersOf(run), { values: false });
      if (!open) return;
      // An edit saved meanwhile is asked about below.
      if (summary.kind === "ok") {
        asked.current = { run: answersOf(run), revision: before };
        setAnswer({ run, body: summary.data });
      } else setAnswer((before) => (before === "none" ? null : before));
    })();
    return () => {
      open = false;
    };
  }, [client, pid, changes, held]);
  // An undo can bring back the model that ran, so every change asks again.
  useEffect(() => {
    const run = held ?? "";
    const isKnown = asked.current.run !== run || asked.current.revision === revision;
    asked.current = { run, revision };
    if (isKnown || run === "") return;
    let open = true;
    let timer = 0;
    const ask = async (triesLeft: number) => {
      const summary = await client.getSummary(run, { values: false });
      if (!open) return;
      if (summary.kind !== "ok") {
        if (triesLeft > 0) timer = window.setTimeout(ask, ASK_AGAIN_MS, triesLeft - 1);
        return;
      }
      setAnswer((before) =>
        before === null || before === "none" || answersOf(before.run) !== run
          ? before
          : { ...before, body: { ...before.body, model_changed: summary.data.model_changed } },
      );
    };
    timer = window.setTimeout(ask, RESTS_MS, 2);
    return () => {
      open = false;
      window.clearTimeout(timer);
    };
  }, [client, held, revision]);
  return { answer, ended };
}

/** Text of the model file, which one edited by hand can hold as anything. */
function textOf(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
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
  /** The experiment chosen for Run. */
  experiment: Experiment | undefined;
  answer: LastAnswer | "none" | null;
  projectId: string;
  onGo: (route: Route) => void;
}) {
  const meta = own(model, "meta");
  const [question, rest] = firstSentence(textOf(own(meta, "description")));
  const length = own(experiment, "length");
  const last = answer === "none" ? null : answer;
  const measure = last === null ? null : keyMeasure(last.body.summary, last.body.findings);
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
        {answer === null ? null : <dt>Last answer</dt>}
        {answer === "none" ? <dd>None yet. Press Run to get one.</dd> : null}
        {last === null ? null : (
          <dd>
            <RunWarnings body={last.body} />
            {headline(last.body.findings, last.body.summary)}{" "}
            <span className="muted">From the run of {whenText(last.run.created)}.</span>{" "}
            <button
              type="button"
              className="link"
              onClick={() => onGo({ screen: "results", projectId, runId: last.run.run_id })}
            >
              See the results
            </button>
          </dd>
        )}
      </dl>
    </section>
  );
}
