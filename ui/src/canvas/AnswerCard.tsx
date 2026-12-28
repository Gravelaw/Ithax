/**
 * What the last run answered, over the bottom of the drawing (spec 3 "Canvas behaviour", After a
 * run; `docs/design/design-system.md` "After a run"; issues 269, 1064): Results' headline, the run
 * it is of, its option, a way to hide it with the marks on the blocks, and a way to the whole. It
 * says only what a finding or a warning says.
 */
import { WarningIcon } from "@phosphor-icons/react";
import { useEffect, useId, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import type { SummaryBody } from "../api/types";
import type { Route } from "../app/router";
import { whenText } from "../results/display";
import { headline } from "../results/report";
import { warningsOf } from "../results/summary";
import { type LastAnswer as Answered, useLastDone } from "./ModelAbout";

/** What comes before a run's answer: its warnings (issue 1017), and that it is a preview. */
export function RunWarnings({ body }: { body: SummaryBody }) {
  const preview = body.findings.find(({ rule }) => rule === "sketch_preview");
  return (
    <>
      <Warnings body={body} />
      {preview === undefined ? null : <p className="small">{preview.text}</p>}
    </>
  );
}

function Warnings({ body }: { body: SummaryBody }) {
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
  answer: Answered;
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
  const model = run.chain?.members.at(-1)?.id;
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
            {headline(body.findings, body.summary)}
          </h2>
          <p className="small">
            <span>
              {when} {whenText(run.created)}
            </span>
            {model === undefined ? null : <span>{model}, the last model of the chain</span>}
            {options.length > 1 && hasMarks ? (
              <label className="inline-field">
                <span>Option</span>
                <select value={option} onChange={(event) => onOption(event.target.value)}>
                  {options.map((id) => (
                    <option key={id}>{id}</option>
                  ))}
                </select>
              </label>
            ) : null}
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

interface LastAnswerProps {
  client: ApiClient;
  projectId: string;
  revision: number | undefined;
  onGo: (route: Route) => void;
  region: string;
}

/** The card of a view that shows none of the run's numbers itself: a plan's and the outline's.
 * It asks for the run once the model is first checked, as the service does one thing at a time
 * and a large plan's answer takes it as long as the check does (issue 1107). Where the check took
 * long, it asks once the model has then been left alone for a while: the first edit would wait
 * for it (issue 1120). */
export function LastAnswerCard({ checking, ...props }: LastAnswerProps & { checking: boolean }) {
  const [isRested, setIsRested] = useState(!checking);
  const [opened] = useState(() => performance.now());
  const rests = useRef<number | null>(null);
  const { revision } = props;
  // biome-ignore lint/correctness/useExhaustiveDependencies: each saved change begins the rest again
  useEffect(() => {
    if (isRested || checking) return;
    rests.current ??= restAfter(performance.now() - opened);
    const timer = window.setTimeout(() => setIsRested(true), rests.current);
    return () => window.clearTimeout(timer);
  }, [isRested, checking, opened, revision]);
  return isRested ? <LastAnswer {...props} /> : null;
}

/** How long a model rests before its last run is asked for, by how long its check took: not at
 * all where nobody would notice the wait for it. */
export function restAfter(checkMs: number): number {
  return checkMs < 200 ? 0 : Math.min(4 * checkMs, 3000);
}

function LastAnswer({ client, projectId, revision, onGo, region }: LastAnswerProps) {
  const { answer } = useLastDone(client, projectId, revision);
  const [isShown, setIsShown] = useState(true);
  if (answer === null || answer === "none") return null;
  return (
    <AnswerCard
      {...{ answer, isShown, projectId, onGo, region }}
      options={[]}
      option=""
      hasMarks={false}
      onOption={() => {}}
      onShow={setIsShown}
    />
  );
}
