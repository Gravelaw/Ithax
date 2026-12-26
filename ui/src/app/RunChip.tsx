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
import { useRunFeed } from "../canvas/useSession";
import { plural } from "../components/counts";
import type { Route } from "./router";

const isOver = (run: Run) => FINAL_STATES.includes(run.state);

/** The runs a user started: a chain is one, whatever runs its members are. */
export function startedRuns(runs: readonly Run[]): Run[] {
  const members = new Set(
    runs.flatMap(({ chain }) => chain?.members.map(({ run_id }) => run_id) ?? []),
  );
  return runs.filter(({ run_id }) => !members.has(run_id));
}

/** What the chip says of the runs, and the run it opens; `watched` are those seen going on whose
 * end was not looked at yet. */
export function chipOf(
  runs: readonly Run[],
  watched: ReadonlySet<string>,
): { text: string; run: Run } | null {
  const going = runs.filter((run) => !isOver(run));
  const newest = going.at(-1);
  if (newest !== undefined) {
    if (going.length > 1) return { text: `${plural(going.length, "run")} going on`, run: newest };
    return { text: newest.state === "queued" ? "Run waiting to start" : "Running", run: newest };
  }
  // A cancelled run was ended by hand, so there is nothing to tell.
  const ended = runs.filter((run) => watched.has(run.run_id) && run.state !== "cancelled").at(-1);
  if (ended === undefined) return null;
  return { text: ended.state === "done" ? "Run done" : "Run failed", run: ended };
}

/** The runs whose end the screen at `route` shows: all where the runs are listed, on Results the
 * one its address names, or else the newest that is done. */
function shownAt(route: Route, runs: readonly Run[]): string[] {
  const over = runs.filter(isOver);
  if (route.screen === "monitor") return over.map(({ run_id }) => run_id);
  if (route.screen !== "results") return [];
  const { runId } = route;
  const shown =
    runId === undefined
      ? over.filter(({ state }) => state === "done").at(-1)
      : over.find(({ run_id }) => run_id === runId);
  return shown === undefined ? [] : [shown.run_id];
}

/** The runs to tell the end of, once `going` go on: a new one ends the telling of those before. */
function watchedNow(before: ReadonlySet<string>, going: readonly string[]): ReadonlySet<string> {
  if (going.every((id) => before.has(id))) return before;
  return new Set(going);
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
  const { changes, isLost } = useRunFeed(client, pid);
  const [runs, setRuns] = useState<readonly Run[]>([]);
  const [watched, setWatched] = useState<ReadonlySet<string>>(new Set());

  // biome-ignore lint/correctness/useExhaustiveDependencies: a run event asks for the runs again, and so does another screen, whose session may have missed one while it opened
  useEffect(() => {
    let latest = true;
    void client.listRuns(pid).then((listed) => {
      // With no answer the chip keeps what it said; the runs' own screen shows the problem.
      if (!latest || listed.kind !== "ok") return;
      const started = startedRuns(listed.data);
      setRuns(started);
      const going = started.filter((run) => !isOver(run)).map(({ run_id }) => run_id);
      setWatched((before) => watchedNow(before, going));
    });
    return () => {
      latest = false;
    };
  }, [client, pid, changes, route.screen]);

  const looked = shownAt(route, runs).filter((id) => watched.has(id));
  const untold = new Set([...watched].filter((id) => !looked.includes(id)));
  // biome-ignore lint/correctness/useExhaustiveDependencies: a set is a new one at each drawing; its size says when it changed
  useEffect(() => {
    if (looked.length > 0) setWatched(untold);
  }, [looked.length]);

  // Once the events are lost, nothing says how a run went on.
  const chip = route.screen === "monitor" || isLost ? null : chipOf(runs, untold);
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
