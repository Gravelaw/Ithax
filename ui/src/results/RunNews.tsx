/**
 * What happened since the run shown (spec 3 "Results", "The run shown"; issue 592): the model
 * changed, or a newer run goes on or is done, each with a way to it.
 */
import { useEffect, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import { FINAL_STATES, type Run } from "../api/types";
import { startedRuns } from "../app/RunChip";
import type { Route } from "../app/router";

/** The newest run started after `rid`, one that goes on before one that is done; `null` when
 * there is none, or when `rid` is not in the list. */
export function newerRun(runs: readonly Run[], rid: string): Run | null {
  const at = runs.findIndex(({ run_id }) => run_id === rid);
  // A chain's member is not a run its user started, but the chain that holds it is.
  const later = at < 0 ? [] : startedRuns(runs.slice(at + 1));
  const going = later.filter(({ state }) => !FINAL_STATES.includes(state)).at(-1);
  return going ?? later.filter(({ state }) => state === "done").at(-1) ?? null;
}

/** How long the model rests before it is asked whether it is still the one that ran. */
export const RESTS_MS = 1000;

/** How long after the service was not reached it is asked for again. */
const ASK_AGAIN_MS = 5000;

/** Whether the model has changed since the run, asked again after each change of it while Results
 * is open: an undo can bring back the model that ran. `read` is the revision the summary was asked
 * for at; where it was not known, the run is asked about again once it is. */
function useModelChanged(
  client: ApiClient,
  rid: string,
  revision: number | null,
  read: number | null,
  isChanged: boolean,
): boolean {
  const [changed, setChanged] = useState(isChanged);
  const told = useRef<number | null>(read);
  useEffect(() => {
    if (revision === null || revision === told.current) return;
    let open = true;
    let timer: number | undefined;
    const ask = async () => {
      const summary = await client.getSummary(rid);
      if (!open) return;
      if (summary.kind === "failed") {
        timer = window.setTimeout(ask, ASK_AGAIN_MS);
        return;
      }
      told.current = revision;
      if (summary.kind === "ok") setChanged(summary.data.model_changed === true);
    };
    timer = window.setTimeout(ask, RESTS_MS);
    return () => {
      open = false;
      window.clearTimeout(timer);
    };
  }, [client, rid, revision]);
  return changed;
}

export function RunNews({
  client,
  pid,
  rid,
  feed,
  readAt,
  isModelChanged,
  onGo,
}: {
  client: ApiClient;
  pid: string;
  rid: string;
  /** The project's events (`useRunFeed`), heard since before the summary was read. */
  feed: { changes: number; revision: number | null };
  /** The model's revision when the summary was asked for, `null` if it was not known. */
  readAt: number | null;
  isModelChanged: boolean;
  onGo: (route: Route) => void;
}) {
  const { changes, revision } = feed;
  const hasChanged = useModelChanged(client, rid, revision, readAt, isModelChanged);
  const [newer, setNewer] = useState<Run | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: a run event asks for the runs again
  useEffect(() => {
    let latest = true;
    void client.listRuns(pid).then((listed) => {
      if (latest && listed.kind === "ok") setNewer(newerRun(listed.data, rid));
    });
    return () => {
      latest = false;
    };
  }, [client, pid, rid, changes]);
  // A finished chain has no results of its own yet, so it is opened where its models are listed.
  const isDone = newer?.state === "done" && !newer.chain;
  return (
    <div role="status">
      {hasChanged ? (
        <p className="notice">
          The model has changed since this run, so these are not its numbers now.{" "}
          <button
            type="button"
            className="link"
            onClick={() => onGo({ screen: "canvas", projectId: pid })}
          >
            See the model
          </button>
        </p>
      ) : null}
      {newer !== null ? (
        <p className="notice">
          {newer.state === "done" ? "A newer run is done." : "A newer run is in progress."}{" "}
          <button
            type="button"
            className="link"
            onClick={() =>
              onGo({
                screen: isDone ? "results" : "monitor",
                projectId: pid,
                runId: newer.run_id,
              })
            }
          >
            {isDone ? "See its results" : "See the run"}
          </button>
        </p>
      ) : null}
    </div>
  );
}
