/**
 * The Run monitor (spec 3 "Screens" 5 and "Run monitor, Results and Settings";
 * `docs/design/wireframes/05-run-monitor.svg`; flows L8 and B11).
 *
 * The run shown is the one the address names, or else the project's most recently
 * accepted run that is `queued` or `running`, or else its most recent run, so a page
 * opened or reloaded while a run goes on finds it. Its state, progress and the service's
 * message come from `GET /v1/runs/{rid}/events`, which starts with the state and the
 * latest progress; the view of one run is keyed by its id, so nothing of one run is shown
 * for another. The project's runs are read when the screen opens and again at each `run`
 * event of the project, and listed newest first (issue 592). A running run says how long it has
 * run, about how long it takes yet and the limit that stops it (issues 799 and 592). One cancel at a time, its controls inert meanwhile; a refusal is
 * the service's issue. The key numbers so far and a search's trials are `LiveNumbers`.
 */
import { useCallback, useEffect, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import { FINAL_STATES, type Project, type Run, type RunState } from "../api/types";
import type { Route } from "../app/router";
import { counted } from "../components/counts";
import { IssueList, LOST_CONTACT, ServiceProblem } from "../components/ServiceProblem";
import { useRequestOrder } from "../components/useRequestOrder";
import { TOLD_MS } from "../components/Waiting";
import { clockText, quantity, whenText } from "../results/display";
import "../results/results.css";
import { type Live, LiveNumbers, NOTHING_YET, withEvent } from "./LiveNumbers";
import { runNames, sizeText } from "./runNames";
import {
  isEven,
  LEAST_SHARE,
  leftText,
  type Pace,
  paceOf,
  secondsLeft,
  tookSeconds,
} from "./timeLeft";

/** What is said of a run's key numbers, which only a run that is done has: averages with their
 * likely ranges, or a plan's or a deterministic run's own, so it names neither (issue 754). */
function keyNumbersText(state: RunState | null, partial: Run["partial"]): string {
  if (partial && (state === "cancelled" || state === "failed")) {
    return `The run was stopped before its end. The key numbers of the ${counted(partial.finished)} of ${counted(partial.planned)} repeat runs that had finished are on Results.`;
  }
  if (state === "done") return "The key numbers are on Results.";
  if (state === "cancelled") {
    return "The run was cancelled before its end, so it has no key numbers.";
  }
  if (state === "failed") return "The run failed before its end, so it has no key numbers.";
  return "The key numbers are on Results once the run is done.";
}

/** Said when a cancel is pressed while another awaits its answer: it is not sent. */
export const CANCEL_WAIT = "Not sent: a cancel was waiting for its answer. Press it again.";

/** The state words, in plain language. */
export const STATE_WORDS: Readonly<Record<RunState, string>> = {
  queued: "Waiting to start",
  running: "Running",
  done: "Done",
  failed: "Failed",
  cancelled: "Cancelled",
};

/** Whether Results shows the run: it is done, or was stopped and kept its finished repeat runs. */
export function hasResults(run: Run): boolean {
  return run.state === "done" || Boolean(run.partial);
}

/** How long after a run could not be read it is asked for again. */
const ASK_AGAIN_MS = 5000;

const UNFINISHED: readonly RunState[] = ["queued", "running"];

/** The run a page without a run in its address shows. */
export function chooseRun(runs: readonly Run[]): string | null {
  const unfinished = runs.filter((run) => UNFINISHED.includes(run.state));
  return (unfinished.at(-1) ?? runs.at(-1))?.run_id ?? null;
}

interface Props {
  client: ApiClient;
  project: Project | null;
  runId: string | undefined;
  onGo: (route: Route) => void;
}

export function RunMonitor({ client, project, runId, onGo }: Props) {
  if (project === null) {
    return (
      <p className="screen-message" role="status">
        Opening the project…
      </p>
    );
  }
  return <Monitor key={project.id} client={client} project={project} runId={runId} onGo={onGo} />;
}

function Monitor({
  client,
  project,
  runId,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  runId: string | undefined;
  onGo: (route: Route) => void;
}) {
  const [listed, setListed] = useState<ApiResult<Run[]> | null>(null);
  const cancel = useRequestOrder();
  const { read } = cancel;
  const [refused, setRefused] = useState<ApiResult<Run> | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const reload = useCallback(
    () => read(() => client.listRuns(project.id), setListed),
    [read, client, project.id],
  );

  useEffect(() => {
    reload();
    const socket = client.projectEvents(project.id, {
      onEvent: (event) => {
        if (event.type === "run") reload();
      },
    });
    return () => socket.close();
  }, [client, project.id, reload]);

  const runs = listed?.kind === "ok" ? listed.data : [];
  const names = runNames(runs);
  const nameOf = ({ run_id }: Run) => names.get(run_id) ?? run_id;
  const shown = runId ?? (listed?.kind === "ok" ? chooseRun(runs) : null);

  const cancelRun = (rid: string) => {
    if (cancel.busy) {
      setNotice(CANCEL_WAIT);
      return;
    }
    setNotice(null);
    void cancel.act(
      () => client.cancelRun(rid),
      (result) => setRefused(result.kind === "ok" ? null : result),
    );
  };

  return (
    <section className="results-screen" aria-labelledby="monitor-heading">
      <h1 id="monitor-heading" className="title">
        Runs
      </h1>
      <div className="screen-notices" aria-live="polite">
        {notice !== null ? <p className="notice">{notice}</p> : null}
      </div>
      <ServiceProblem result={refused} />
      {listed === null ? (
        <p className="screen-message" role="status">
          Reading the runs…
        </p>
      ) : null}
      <ServiceProblem result={listed} />
      {shown !== null ? (
        <RunView
          key={shown}
          client={client}
          rid={shown}
          run={runs.find((run) => run.run_id === shown) ?? null}
          busy={cancel.busy}
          onCancel={() => cancelRun(shown)}
          onResults={() => onGo({ screen: "results", projectId: project.id, runId: shown })}
        />
      ) : listed?.kind === "ok" ? (
        <p>
          No run of this project yet. Start one with Run on{" "}
          <button
            type="button"
            className="link"
            onClick={() => onGo({ screen: "canvas", projectId: project.id })}
          >
            Model
          </button>
          .
        </p>
      ) : null}
      {runs.length > 0 ? (
        <>
          <h2 className="heading">Runs of this project</h2>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Runs of this project, newest first</caption>
              <thead>
                <tr>
                  <th scope="col">Accepted</th>
                  <th scope="col">State</th>
                  <th scope="col">Experiment</th>
                  <th scope="col">Size</th>
                  <th scope="col">Took</th>
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {[...runs].reverse().map((run) => (
                  <tr key={run.run_id} data-selected={run.run_id === shown || undefined}>
                    <th scope="row" title={`Run ${run.run_id}`}>
                      {nameOf(run)}
                    </th>
                    <td>{STATE_WORDS[run.state] ?? run.state}</td>
                    <td className="mono">{run.experiment_id ?? "none"}</td>
                    <td>
                      {sizeText(run)}
                      {run.note ? <p className="muted run-note-text">{run.note}</p> : null}
                    </td>
                    <td>{tookText(run)}</td>
                    <td className="row-actions">
                      {run.run_id !== shown ? (
                        <button
                          type="button"
                          className="link"
                          aria-label={`Watch the run of ${nameOf(run)}`}
                          onClick={() =>
                            onGo({ screen: "monitor", projectId: project.id, runId: run.run_id })
                          }
                        >
                          Watch
                        </button>
                      ) : null}
                      {UNFINISHED.includes(run.state) ? (
                        <button
                          type="button"
                          className="link"
                          aria-label={`Cancel the run of ${nameOf(run)}`}
                          aria-disabled={cancel.busy || undefined}
                          onClick={() => cancelRun(run.run_id)}
                        >
                          Cancel
                        </button>
                      ) : null}
                      {hasResults(run) ? (
                        <button
                          type="button"
                          className="link"
                          aria-label={`Results of the run of ${nameOf(run)}`}
                          onClick={() =>
                            onGo({ screen: "results", projectId: project.id, runId: run.run_id })
                          }
                        >
                          Results
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="chart-caption">
            Runs keep going if this window closes; opening it again finds the run that is going. At
            most the number of runs Settings allows run at once; the others wait their turn.
          </p>
        </>
      ) : null}
    </section>
  );
}

interface Progress {
  state: RunState | null;
  fraction: number;
  message: string;
  /** When the fraction came. */
  at: number;
}

/** How long a run that ended took, "" for one that has not or never started. */
function tookText(run: Run): string {
  const took = tookSeconds(run);
  if (took === null) return "";
  return took < 1 ? "under 1 s" : clockText(took);
}

/** The time since `since`, a time the service gave, told second by second, and the time left by
 * its `progress` where its `pace` is known. A screen reader reads
 * them when it comes to them, and is not told each second. */
function Elapsed({
  since,
  progress,
  pace,
}: {
  since: string;
  progress: Progress;
  pace: Pace | null;
}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), TOLD_MS);
    return () => clearInterval(timer);
  }, []);
  const seconds = (now - Date.parse(since)) / 1000;
  const left =
    pace === null
      ? null
      : secondsLeft(seconds, progress.fraction, Math.max(0, now - progress.at) / 1000, pace);
  return (
    <>
      <span role="timer" className="elapsed">
        {clockText(seconds)}
      </span>
      .{left === null ? "" : ` ${leftText(left)}.`}
    </>
  );
}

/** One run's progress, from its events; `key` it by the run id. */
function RunView({
  client,
  rid,
  run,
  busy,
  onCancel,
  onResults,
}: {
  client: ApiClient;
  rid: string;
  /** The run as the project's list shows it, for its experiment and error. */
  run: Run | null;
  busy: boolean;
  onCancel: () => void;
  onResults: () => void;
}) {
  const [progress, setProgress] = useState<Progress>({
    state: null,
    fraction: 0,
    message: "",
    at: 0,
  });
  const [live, setLive] = useState<Live>(NOTHING_YET);
  const [lost, setLost] = useState(false);
  const [missing, setMissing] = useState<ApiResult<Run> | null>(null);
  const [attempt, setAttempt] = useState(0);

  // biome-ignore lint/correctness/useExhaustiveDependencies: "Connect again" counts an attempt, which opens the stream again
  useEffect(() => {
    let open = true;
    let final = false;
    const socket = client.runEvents(rid, {
      onEvent: (event) => {
        if (!open) return;
        if (event.type === "state") {
          final = FINAL_STATES.includes(event.state);
          setProgress((before) => ({ ...before, state: event.state }));
        } else if (event.type === "progress") {
          setProgress((before) => ({
            ...before,
            fraction: event.fraction,
            message: event.message,
            at:
              event.fraction === before.fraction && event.age_s === undefined
                ? before.at
                : Date.now() - (event.age_s ?? 0) * 1000,
          }));
        } else {
          setLive((before) => withEvent(before, event));
        }
      },
      onClose: (code) => {
        if (!open) return;
        if (code === 1008) {
          // The service does not know the run (E185): show its own words for it.
          void client.getRun(rid).then((result) => {
            if (open) setMissing(result);
          });
        } else if (!final) {
          setLost(true);
        }
      },
    });
    return () => {
      open = false;
      socket.close();
    };
  }, [client, rid, attempt]);

  // The list was read when the run started, before its first repeat run did, so how many go on at
  // once is read once there is a share done to tell the time left from.
  const [read, setRead] = useState<Run | null>(null);
  const isAsking =
    progress.state === "running" &&
    progress.fraction >= LEAST_SHARE &&
    run !== null &&
    isEven(run) &&
    !run.replicating;
  useEffect(() => {
    if (!isAsking) return;
    let open = true;
    let again: number | undefined;
    const ask = async () => {
      const result = await client.getRun(rid);
      if (!open) return;
      if (result.kind === "ok") setRead(result.data);
      else again = window.setTimeout(ask, ASK_AGAIN_MS);
    };
    void ask();
    return () => {
      open = false;
      window.clearTimeout(again);
    };
  }, [client, rid, isAsking]);
  const pace = run !== null && isEven(run) ? (paceOf(run) ?? (read && paceOf(read))) : null;

  const limit = run?.time_limit_s ?? null;
  const percent = Math.round(progress.fraction * 100);
  const going = progress.state === "queued" || progress.state === "running";
  return (
    <section className="run-view" aria-labelledby="run-heading">
      <h2 id="run-heading" className="title mono">
        Run {rid}
      </h2>
      <p className="run-facts">
        <span className="state-badge" role="status">
          {progress.state === null ? "Connecting…" : STATE_WORDS[progress.state]}
        </span>
        {run !== null ? (
          <span className="muted">
            Experiment {run.experiment_id ?? "none"} · accepted {whenText(run.created)}
          </span>
        ) : null}
      </p>
      {missing !== null ? <ServiceProblem result={missing} /> : null}
      {lost ? (
        <div className="notice notice-error" role="alert">
          <span>{LOST_CONTACT}</span>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              setLost(false);
              setAttempt((count) => count + 1);
            }}
          >
            Connect again
          </button>
        </div>
      ) : null}
      <div
        className="progress"
        role="progressbar"
        aria-label={`Progress of run ${rid}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-valuetext={`${percent}%${progress.message === "" ? "" : `, ${progress.message}`}`}
      >
        <div className="progress-done" style={{ scale: `${percent / 100} 1` }} />
      </div>
      <p className="progress-text">
        <span className="progress-percent">{percent}%</span> {progress.message}
      </p>
      {progress.state === "running" && run?.started ? (
        <p className="muted">
          Running for <Elapsed since={run.started} progress={progress} pace={pace} />
          {limit === null ? "" : ` It is stopped after ${quantity(limit, "s")}.`}
        </p>
      ) : null}
      {run !== null && !going && tookText(run) !== "" ? (
        <p className="muted">Took {tookText(run)}.</p>
      ) : null}
      <div className="button-row">
        {going ? (
          <button
            type="button"
            className="secondary"
            aria-disabled={busy || undefined}
            onClick={onCancel}
          >
            Cancel run
          </button>
        ) : null}
        {progress.state === "done" || (run?.partial && !going) ? (
          <button type="button" className="primary" onClick={onResults}>
            See the results
          </button>
        ) : null}
      </div>
      {progress.state === "failed" && run?.error ? <IssueList issues={[run.error]} /> : null}
      {missing === null ? (
        <>
          <h3 className="subheading">Key numbers</h3>
          {progress.state === null || going ? <LiveNumbers live={live} run={run} /> : null}
          <p className="chart-caption">{keyNumbersText(progress.state, run?.partial)}</p>
        </>
      ) : null}
    </section>
  );
}
