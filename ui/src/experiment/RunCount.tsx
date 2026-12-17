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
  caveatsOf,
  caveatText,
  countText,
  estimateSeconds,
  finishedNewestFirst,
  isSearchSummary,
  MANY_SCENARIOS,
  PACE_LOOKBACK,
  planText,
  type Qualifier,
  runCountOf,
  searchPlanOf,
  searchQualifier,
  searchRuns,
  searchText,
  secondsPerRun,
  suggestsSearch,
  type Timing,
  timingChanged,
  timingOf,
} from "./runCount";

interface Pace {
  workers: number | null;
  /** Seconds per run here, from the last finished run, or `null` with none to read. */
  perRun: number | null;
  /** Whether that run was taken at another run length or warm-up than the experiment's. */
  changed: boolean;
}

const NO_PACE: Pace = { workers: null, perRun: null, changed: false };

/**
 * The workers and the pace for `experimentId`: the last finished run of it that was not a
 * search, read again when the experiment shown or its length or warm-up changes.
 */
function usePace(
  client: ApiClient,
  projectId: string | null,
  experimentId: string,
  timing: Timing,
): Pace {
  const [pace, setPace] = useState<Pace>(NO_PACE);
  const { length, warmup } = timing;
  useEffect(() => {
    let open = true;
    setPace(NO_PACE);
    const read = async (): Promise<Pace> => {
      const system = await client.getSystem();
      const workers = system.kind === "ok" ? system.data.workers : null;
      if (projectId === null) return { ...NO_PACE, workers };
      const runs = await client.listRuns(projectId);
      const finished = runs.kind === "ok" ? finishedNewestFirst(runs.data, experimentId) : [];
      for (const run of finished.slice(0, PACE_LOOKBACK)) {
        const summary = await client.getSummary(run.run_id);
        if (!open || summary.kind !== "ok") return { ...NO_PACE, workers };
        const found = summary.data.summary;
        if (isSearchSummary(found)) continue;
        const perRun = secondsPerRun(run, found, workers ?? 1, { length, warmup });
        return { workers, perRun, changed: timingChanged(found, { length, warmup }) };
      }
      return { ...NO_PACE, workers };
    };
    void read().then((found) => {
      if (open) setPace(found);
    });
    return () => {
      open = false;
    };
  }, [client, projectId, experimentId, length, warmup]);
  return pace;
}

/** What the estimate says, for a plain experiment, a search's plan or a front's most, or
 * why there is none. */
function estimateText(
  estimate: number | null,
  changed: boolean,
  qualifier: Qualifier | null,
): string {
  if (estimate !== null) {
    const time = quantity(estimate, "s");
    if (qualifier === null) return `About ${time}, at the pace of the last run.`;
    const lead = qualifier === "up to" ? "Up to about" : "About";
    return `${lead} ${time} for the planned runs, at the pace of the last run.`;
  }
  return changed
    ? "The run length or warm-up has changed since the last run: run once to see how long a run takes now."
    : "Run once to see how long a run takes here.";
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
  const { workers, perRun, changed } = usePace(
    client,
    projectId,
    experiment.id,
    timingOf(experiment),
  );
  const count = runCountOf(model, experiment);
  const plan = searchPlanOf(model, experiment);
  const runs = plan === null ? count.runs : searchRuns(count, plan);
  const estimate = perRun === null ? null : estimateSeconds(perRun, runs, workers ?? 1);
  const limit = settings.run_time_limit_s;
  const hint = suggestsSearch(count, plan !== null, estimate, limit);
  return (
    <section className="run-count" aria-labelledby="run-count-heading">
      <h3 className="heading" id="run-count-heading">
        Runs
      </h3>
      {plan === null ? (
        <p>{countText(count, workers)}</p>
      ) : (
        <>
          <p>{searchText(count, plan)}</p>
          <p>{planText(count, plan, workers)}</p>
          {caveatsOf(plan).length > 0 ? (
            <p className="muted">{caveatText(caveatsOf(plan))}</p>
          ) : null}
        </>
      )}
      <p className="muted">
        {estimateText(estimate, changed, plan === null ? null : searchQualifier(plan))}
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
