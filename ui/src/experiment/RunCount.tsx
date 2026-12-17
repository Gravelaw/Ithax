/**
 * The run count under an experiment's fields (issue 111; spec 3 "Experiment"): how many
 * runs it asks for, how many at a time, and how long that may take at the pace of the last
 * finished run of the same experiment. It only reads; nothing here changes the model.
 */
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import type { Experiment, Model } from "../api/types";
import { quantity } from "../results/display";
import { useSettings } from "../settings/SettingsContext";
import {
  countText,
  estimateSeconds,
  lastFinished,
  MANY_SCENARIOS,
  runCountOf,
  searchCountOf,
  searchRuns,
  searchText,
  secondsPerRun,
  suggestsSearch,
} from "./runCount";

interface Pace {
  workers: number | null;
  /** Seconds per run here, from the last finished run, or `null` with none to read. */
  perRun: number | null;
}

/** The workers and the pace for `experimentId`, read when the experiment shown changes. */
function usePace(client: ApiClient, projectId: string | null, experimentId: string): Pace {
  const [pace, setPace] = useState<Pace>({ workers: null, perRun: null });
  useEffect(() => {
    let open = true;
    setPace({ workers: null, perRun: null });
    const read = async (): Promise<Pace> => {
      const system = await client.getSystem();
      const workers = system.kind === "ok" ? system.data.workers : null;
      if (projectId === null) return { workers, perRun: null };
      const runs = await client.listRuns(projectId);
      const run = runs.kind === "ok" ? lastFinished(runs.data, experimentId) : null;
      if (run === null) return { workers, perRun: null };
      const summary = await client.getSummary(run.run_id);
      const perRun =
        summary.kind === "ok" ? secondsPerRun(run, summary.data.summary, workers ?? 1) : null;
      return { workers, perRun };
    };
    void read().then((found) => {
      if (open) setPace(found);
    });
    return () => {
      open = false;
    };
  }, [client, projectId, experimentId]);
  return pace;
}

export function RunCount({
  client,
  projectId,
  model,
  experiment,
}: {
  client: ApiClient;
  projectId: string | null;
  model: Model;
  experiment: Experiment;
}) {
  const { settings } = useSettings();
  const { workers, perRun } = usePace(client, projectId, experiment.id);
  const count = runCountOf(experiment);
  const search = searchCountOf(model, experiment);
  const runs = search === null ? count.runs : searchRuns(count, search);
  const estimate = perRun === null ? null : estimateSeconds(perRun, runs, workers ?? 1);
  const limit = settings.run_time_limit_s;
  const hint = suggestsSearch(count, search !== null, estimate, limit);
  return (
    <section className="run-count" aria-labelledby="run-count-heading">
      <h3 className="heading" id="run-count-heading">
        Runs
      </h3>
      <p>{search === null ? countText(count, workers) : searchText(count, search, workers)}</p>
      <p className="muted">
        {estimate === null
          ? "Run once to see how long a run takes here."
          : `${search === null ? "About" : "At most about"} ${quantity(estimate, "s")}, at the pace of the last run.`}
      </p>
      {hint ? (
        <p className="hint">
          {estimate !== null && estimate > limit
            ? `That is more than the run time limit of ${quantity(limit, "s")}: `
            : `That is more than ${MANY_SCENARIOS} scenarios: `}
          a search finds the best setting with fewer runs.
        </p>
      ) : null}
    </section>
  );
}
