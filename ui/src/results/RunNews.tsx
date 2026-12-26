/**
 * What happened since the run shown (spec 3 "Results", "The run shown"; issue 592): the model
 * changed, or a newer run goes on or is done, each with a way to it.
 */
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import { FINAL_STATES, type Run } from "../api/types";
import { startedRuns } from "../app/RunChip";
import type { Route } from "../app/router";
import { useRunFeed } from "../canvas/useSession";

/** The newest run started after `rid`, one that goes on before one that is done; `null` when
 * there is none, or when `rid` is not in the list. */
export function newerRun(runs: readonly Run[], rid: string): Run | null {
  const at = runs.findIndex(({ run_id }) => run_id === rid);
  // A chain's member is not a run its user started, but the chain that holds it is.
  const later = at < 0 ? [] : startedRuns(runs.slice(at + 1));
  const going = later.filter(({ state }) => !FINAL_STATES.includes(state)).at(-1);
  return going ?? later.filter(({ state }) => state === "done").at(-1) ?? null;
}

export function RunNews({
  client,
  pid,
  rid,
  isModelChanged,
  onGo,
}: {
  client: ApiClient;
  pid: string;
  rid: string;
  isModelChanged: boolean;
  onGo: (route: Route) => void;
}) {
  const { changes } = useRunFeed(client, pid);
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
      {isModelChanged ? (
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
