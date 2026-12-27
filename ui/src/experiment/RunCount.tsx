/**
 * The run count under an experiment's fields (issue 111; spec 3 "Experiment"): how many
 * runs it asks for, how many at a time, and how long that may take at the pace of the last
 * finished run of the same experiment. It only reads; nothing here changes the model.
 */
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import type { Experiment, Model, RunTarget } from "../api/types";
import { defaultEngine } from "../canvas/notations/registry";
import { quantity } from "../results/display";
import { useSettings } from "../settings/SettingsContext";
import {
  atOnceAt,
  batchesOf,
  caveatsOf,
  caveatText,
  countText,
  estimateSeconds,
  fields,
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

export interface Pace {
  /** How many runs go at a time where the next one goes, or `null` when it is not known. */
  atOnce: number | null;
  /** The pace of the last finished run where the next one goes, or `null` with none to read. */
  last: RunPace | null;
  /** Whether that run was taken at another run length or warm-up than the experiment's. */
  changed: boolean;
}

const NO_PACE: Pace = { atOnce: null, last: null, changed: false };

const NO_TIMING: Timing = { length: null, warmup: null };

/**
 * How many runs go at a time where a run of `experiment` goes, and the pace there: that of its
 * last finished run that was not a search; `null` until it is known. It is read again when the
 * experiment shown, its length or warm-up, the target or the model's domain changes, and for
 * another `last` run, until when what was known stays; `last` is `null` while the caller does
 * not know it yet, and nothing is read before it does.
 */
export function useRunPace(
  client: ApiClient,
  projectId: string | null,
  model: Model,
  experiment: Experiment | undefined,
  last?: string | null,
  chosen: RunTarget | null = null,
): Pace | null {
  const { length, warmup } = experiment === undefined ? NO_TIMING : timingOf(experiment);
  const experimentId = experiment?.id;
  const target = chosen ?? targetOf(model);
  const { domain } = model;
  const engine = fields(model.run)?.engine;
  const asked = JSON.stringify([projectId, experimentId, length, warmup, target, domain, engine]);
  const [known, setKnown] = useState<{ asked: string; pace: Pace } | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: `asked` holds what is read for, and another `last` run asks for it again
  useEffect(() => {
    if (experimentId === undefined || last === null) return;
    let open = true;
    const read = async (): Promise<Pace> => {
      const [system, engines] = await Promise.all([client.getSystem(), client.getEngines()]);
      const workers = system.kind === "ok" ? system.data.workers : null;
      const place = placeOf(target, system.kind === "ok" ? system.data.remote_host : null);
      const runs = projectId === null ? null : await client.listRuns(projectId);
      const finished =
        runs?.kind === "ok" ? finishedNewestFirst(runs.data, experimentId, place) : [];
      const runner = engine ?? defaultEngine(domain);
      const together = engines.kind === "ok" ? runsTogether(engines.data, domain, runner) : null;
      const none = { ...NO_PACE, atOnce: atOnceAt(place, workers, finished, together) };
      for (const run of finished.slice(0, PACE_LOOKBACK)) {
        const summary = await client.getSummary(run.run_id);
        if (!open || summary.kind !== "ok") return none;
        const found = summary.data.summary;
        if (isSearchSummary(found)) continue;
        const pace = paceOf(run, found, workers ?? 1, { length, warmup });
        return { ...none, last: pace, changed: timingChanged(found, { length, warmup }) };
      }
      return none;
    };
    void read().then((found) => {
      if (open) setKnown({ asked, pace: found });
    });
    return () => {
      open = false;
    };
  }, [client, asked, last]);
  return known?.asked === asked ? known.pace : null;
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

/** The section with its own reading of the pace, for a screen that shows it all the time. */
export function RunCount({
  client,
  projectId,
  target,
  ...shown
}: {
  client: ApiClient;
  projectId: string | null;
  /** The target picked beside Run; `null` for the model's own. */
  target: RunTarget | null;
  model: Model;
  experiment: Experiment;
}) {
  const pace = useRunPace(client, projectId, shown.model, shown.experiment, undefined, target);
  return <RunCountText {...shown} pace={pace} />;
}

/** One line on how many runs a plain experiment starts and how long they take. */
export function RunLength({
  client,
  projectId,
  model,
  experiment,
}: {
  client: ApiClient;
  projectId: string;
  model: Model;
  experiment: Experiment;
}) {
  const { settings } = useSettings();
  const limit = settings.run_time_limit_s;
  const pace = useRunPace(client, projectId, model, experiment);
  if (pace === null) return null;
  const count = runCountOf(model, experiment);
  const estimate = pace.last === null ? null : estimateSeconds(pace.last, batchesOf(count, null));
  return (
    <p className="muted">
      {countText(count, pace.atOnce)} {estimateText(estimate, pace.changed, null)}
      {estimate !== null && estimate > limit
        ? ` That is more than the run time limit of ${quantity(limit, "s")}.`
        : ""}
    </p>
  );
}

/** How many runs Run starts, and once the pace is known how long they take. */
export function RunCountText({
  model,
  experiment,
  pace,
}: {
  model: Model;
  experiment: Experiment;
  pace: Pace | null;
}) {
  const { settings } = useSettings();
  const { atOnce, last, changed } = pace ?? NO_PACE;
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
      {pace === null ? null : (
        <p className="muted">
          {estimateText(estimate, changed, plan === null ? null : searchQualifier(plan))}
        </p>
      )}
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
