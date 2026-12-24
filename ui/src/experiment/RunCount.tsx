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
  atOnceAt,
  batchesOf,
  caveatsOf,
  caveatText,
  countText,
  estimateSeconds,
  finishedNewestFirst,
  isSearchSummary,
  MANY_SCENARIOS,
  PACE_LOOKBACK,
  paceOf,
  placeOf,
  planText,
  type Qualifier,
  type RunPace,
  runCountOf,
  runsTogether,
  searchPlanOf,
  searchQualifier,
  searchText,
  suggestsSearch,
  type Timing,
  targetOf,
  timingChanged,
  timingOf,
} from "./runCount";

interface Pace {
  /** How many runs go at a time where the next one goes, or `null` when it is not known. */
  atOnce: number | null;
  /** The pace of the last finished run where the next one goes, or `null` with none to read. */
  last: RunPace | null;
  /** Whether that run was taken at another run length or warm-up than the experiment's. */
  changed: boolean;
}

const NO_PACE: Pace = { atOnce: null, last: null, changed: false };

/**
 * How many runs go at a time where a run with `target` goes, and the pace there: that of the
 * last finished run of `experimentId` that was not a search, read again when the experiment
 * shown, its length or warm-up, the target or the model's domain changes.
 */
function usePace(
  client: ApiClient,
  projectId: string | null,
  experimentId: string,
  timing: Timing,
  target: unknown,
  domain: unknown,
): Pace {
  const [pace, setPace] = useState<Pace>(NO_PACE);
  const { length, warmup } = timing;
  useEffect(() => {
    let open = true;
    setPace(NO_PACE);
    const read = async (): Promise<Pace> => {
      const [system, engines] = await Promise.all([client.getSystem(), client.getEngines()]);
      const workers = system.kind === "ok" ? system.data.workers : null;
      const place = placeOf(target, system.kind === "ok" ? system.data.remote_host : null);
      const runs = projectId === null ? null : await client.listRuns(projectId);
      const finished =
        runs?.kind === "ok" ? finishedNewestFirst(runs.data, experimentId, place) : [];
      const together = engines.kind === "ok" ? runsTogether(engines.data, domain) : null;
      const none = { ...NO_PACE, atOnce: atOnceAt(place, workers, finished, together) };
      for (const run of finished.slice(0, PACE_LOOKBACK)) {
        const summary = await client.getSummary(run.run_id);
        if (!open || summary.kind !== "ok") return none;
        const found = summary.data.summary;
        if (isSearchSummary(found)) continue;
        const last = paceOf(run, found, workers ?? 1, { length, warmup });
        return { ...none, last, changed: timingChanged(found, { length, warmup }) };
      }
      return none;
    };
    void read().then((found) => {
      if (open) setPace(found);
    });
    return () => {
      open = false;
    };
  }, [client, projectId, experimentId, length, warmup, target, domain]);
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
  const { atOnce, last, changed } = usePace(
    client,
    projectId,
    experiment.id,
    timingOf(experiment),
    targetOf(model),
    model.domain,
  );
  const count = runCountOf(model, experiment);
  const plan = searchPlanOf(model, experiment);
  const estimate = last === null ? null : estimateSeconds(last, batchesOf(count, plan));
  const limit = settings.run_time_limit_s;
  const hint = suggestsSearch(count, plan !== null, estimate, limit);
  return (
    <section className="run-count" aria-labelledby="run-count-heading">
      <h3 className="heading" id="run-count-heading">
        Runs
      </h3>
      {plan === null ? (
        <p>{countText(count, atOnce)}</p>
      ) : (
        <>
          <p>{searchText(count, plan)}</p>
          <p>{planText(count, plan, atOnce)}</p>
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
