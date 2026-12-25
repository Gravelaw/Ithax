/**
 * The run chip of the top bar (issue 845; `docs/design/design-system.md` "Spacing and layout"):
 * a run is a state of the project, not a place, so while one goes on every screen says so, and
 * the chip opens it. A run that ends while it is watched is told until it is opened or another
 * one starts; one that had ended before is not told. The screen of the runs says it all itself,
 * so there is no chip there.
 */
import { CheckCircleIcon, PulseIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import { FINAL_STATES, type Run } from "../api/types";
import { useRunChanges } from "../canvas/useSession";
import { plural } from "../components/counts";
import type { Route } from "./router";

/** What the chip says of the runs, and the run it opens; `watched` are those seen going on. */
export function chipOf(
  runs: readonly Run[],
  watched: ReadonlySet<string>,
): { text: string; run: Run } | null {
  const going = runs.filter((run) => !FINAL_STATES.includes(run.state));
  const newest = going.at(-1);
  if (newest !== undefined) {
    if (going.length > 1) return { text: `${plural(going.length, "run")} going on`, run: newest };
    return { text: newest.state === "queued" ? "Run waiting to start" : "Running", run: newest };
  }
  const ended = runs.at(-1);
  // A cancelled run was ended by hand, so there is nothing to tell.
  if (ended === undefined || !watched.has(ended.run_id) || ended.state === "cancelled") return null;
  return { text: ended.state === "done" ? "Run done" : "Run failed", run: ended };
}

const ICONS = { done: CheckCircleIcon, failed: WarningCircleIcon } as const;

export function RunChip({
  client,
  pid,
  route,
  onGo,
}: {
  client: ApiClient;
  pid: string;
  route: Route;
  onGo: (route: Route) => void;
}) {
  const changes = useRunChanges(client, pid);
  const [runs, setRuns] = useState<readonly Run[]>([]);
  const [watched, setWatched] = useState<ReadonlySet<string>>(new Set());

  // biome-ignore lint/correctness/useExhaustiveDependencies: a run event asks for the runs again, and so does another screen, whose session may have missed one while it opened
  useEffect(() => {
    let latest = true;
    void client.listRuns(pid).then((listed) => {
      // With no answer the chip keeps what it said; the runs' own screen shows the problem.
      if (!latest || listed.kind !== "ok") return;
      setRuns(listed.data);
      const going = listed.data.filter((run) => !FINAL_STATES.includes(run.state));
      if (going.length > 0) {
        setWatched((before) => new Set([...before, ...going.map((run) => run.run_id)]));
      }
    });
    return () => {
      latest = false;
    };
  }, [client, pid, changes, route.screen]);

  const here = route.screen === "monitor";
  const opened = here || route.screen === "results" ? runs.at(-1) : undefined;
  const seen =
    opened !== undefined &&
    FINAL_STATES.includes(opened.state) &&
    watched.has(opened.run_id) &&
    (here || route.runId === undefined || route.runId === opened.run_id);
  useEffect(() => {
    if (seen) setWatched(new Set());
  }, [seen]);

  const chip = here || seen ? null : chipOf(runs, watched);
  const Glyph = chip === null ? PulseIcon : (ICONS[chip.run.state as "done"] ?? PulseIcon);
  return (
    <span role="status">
      {chip === null ? null : (
        <button
          type="button"
          className="secondary run-chip"
          title={chip.run.state === "done" ? "See its results" : "See the run"}
          onClick={() =>
            onGo({
              screen: chip.run.state === "done" ? "results" : "monitor",
              projectId: pid,
              runId: chip.run.run_id,
            })
          }
        >
          <Glyph aria-hidden="true" size={16} weight="bold" />
          {chip.text}
        </button>
      )}
    </span>
  );
}
