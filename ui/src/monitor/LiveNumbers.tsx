/**
 * What a run tells of itself while it goes on (spec 3 "Progress events" and "Run monitor"; issue
 * 116): each option's key numbers from its finished repeat runs, and a search's trials as they
 * finish. `useLive` keeps the latest of each; "Pause updates" holds what is shown still (WCAG
 * 2.2.2), while what arrives is kept for when it is pressed again.
 */
import { useState } from "react";
import type { Run, RunEvent } from "../api/types";
import { counted } from "../components/counts";
import { meanText, metricWords, quantity, rangeText, UNDEFINED } from "../results/display";

export type Metrics = Extract<RunEvent, { type: "metrics" }>;
export type Trial = Extract<RunEvent, { type: "candidate" }>;

export interface Live {
  /** Each option's latest numbers, in the order they began. */
  numbers: ReadonlyMap<string, Metrics>;
  /** A search's trials, by option and number, so that one sent again is not listed twice. */
  trials: ReadonlyMap<string, Trial>;
}

export const NOTHING_YET: Live = { numbers: new Map(), trials: new Map() };

/** `live` with what `event` tells. */
export function withEvent(live: Live, event: Metrics | Trial): Live {
  if (event.type === "metrics") {
    return { ...live, numbers: new Map(live.numbers).set(event.scenario, event) };
  }
  const key = `${event.candidate} ${event.scenario ?? ""}`;
  return { ...live, trials: new Map(live.trials).set(key, event) };
}

/** How many measures and trials are listed before "Show all". */
export const MOST_LISTED = 12;

/** Why a run that goes on shows no numbers yet, or that it will not. */
export function noNumbersText(run: Run | null): string {
  if (run === null) return "No numbers yet.";
  if (run.chain) return "Each model of the chain has its own run below, with its own numbers.";
  if (run.experiment_id === null) {
    return "A plan has no repeat runs, so there are no numbers until it is solved.";
  }
  if (run.engine?.name === "simpy") {
    return "The first numbers appear when the first repeat run, or a search's first trial, finishes.";
  }
  return "This kind of model gives its numbers only when the run is done.";
}

export function LiveNumbers({ live, run }: { live: Live; run: Run | null }) {
  const [held, setHeld] = useState<Live | null>(null);
  const [isAll, setIsAll] = useState(false);
  const shown = held ?? live;
  const numbers = [...shown.numbers.values()];
  const trials = [...shown.trials.values()];
  if (numbers.length === 0 && trials.length === 0) {
    return <p className="live-note">{noNumbersText(run)}</p>;
  }
  const longest = Math.max(
    trials.length,
    ...numbers.map(({ values }) => Object.keys(values).length),
  );
  return (
    <>
      {numbers.length > 0 ? (
        <NumbersTable numbers={numbers} most={isAll ? Number.POSITIVE_INFINITY : MOST_LISTED} />
      ) : (
        <TrialsSoFar trials={isAll ? trials : trials.slice(-MOST_LISTED)} all={trials.length} />
      )}
      <div className="button-row">
        <button
          type="button"
          className="secondary"
          aria-pressed={held !== null}
          onClick={() => setHeld(held === null ? live : null)}
        >
          Pause updates
        </button>
        {longest > MOST_LISTED ? (
          <button
            type="button"
            className="link"
            aria-expanded={isAll}
            onClick={() => setIsAll(!isAll)}
          >
            {isAll ? "Show fewer" : `Show all ${counted(longest)}`}
          </button>
        ) : null}
      </div>
    </>
  );
}

/** "from 8 of 30 repeat runs". */
function fromText({ finished, planned }: Metrics): string {
  return `from ${counted(finished)} of ${counted(planned)} repeat runs`;
}

function NumbersTable({ numbers, most }: { numbers: readonly Metrics[]; most: number }) {
  const [first] = numbers;
  if (first === undefined) return null;
  const names = [...new Set(numbers.flatMap(({ values }) => Object.keys(values)))];
  const sent = Object.keys(first.values).length;
  const isOne = numbers.length === 1 && first.scenario === "default";
  return (
    <>
      <div className="table-wrap">
        <table className="data-table">
          <caption>
            So far, {isOne ? fromText(first) : "from the repeat runs that finished"}
          </caption>
          <thead>
            <tr>
              <th scope="col">Measure</th>
              {numbers.map((option) => (
                <th key={option.scenario} scope="col">
                  {isOne ? (
                    "Average and likely range"
                  ) : (
                    <>
                      Option <span className="mono">{option.scenario}</span>, {fromText(option)}
                    </>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {names.slice(0, most).map((name) => (
              <tr key={name}>
                <th scope="row">{metricWords(name)}</th>
                {numbers.map(({ scenario, values }) => (
                  <td key={scenario}>{soFarText(name, values[name])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="chart-caption">
        These change as more repeat runs finish. Quick ones finish first, so early averages can lean
        towards them.
        {first.measures > sent
          ? ` The first ${counted(sent)} of ${counted(first.measures)} measures are shown while the run goes on; Results has all.`
          : ""}
      </p>
    </>
  );
}

/** An average with its likely range, which needs two repeat runs. */
function soFarText(name: string, found: Metrics["values"][string] | undefined): string {
  if (found === undefined) return "";
  const mean = meanText(name, found.mean, found.unit, found.half_width);
  if (found.half_width === null) return mean;
  return `${mean} ${rangeText(name, found.half_width, found.unit, found.mean)}`;
}

function TrialsSoFar({ trials, all }: { trials: readonly Trial[]; all: number }) {
  const [first] = trials;
  if (first === undefined) return null;
  const settings = Object.keys(first.values);
  const goals = [...new Set(trials.flatMap(({ objectives }) => Object.keys(objectives)))];
  const isByOption = trials.some(({ scenario }) => scenario !== null);
  return (
    <div className="table-wrap">
      <table className="data-table">
        <caption>
          Trials so far, in the order tried
          {trials.length < all ? ` (the last ${counted(trials.length)} of ${counted(all)})` : ""}
        </caption>
        <thead>
          <tr>
            <th scope="col">Trial</th>
            {isByOption ? <th scope="col">Option</th> : null}
            {settings.map((name) => (
              <th key={name} scope="col" className="mono">
                {name}
              </th>
            ))}
            {goals.map((name) => (
              <th key={name} scope="col">
                {metricWords(name)}
              </th>
            ))}
            <th scope="col">Meets every limit</th>
          </tr>
        </thead>
        <tbody>
          {trials.map((trial) => (
            <tr key={`${trial.candidate} ${trial.scenario ?? ""}`}>
              <th scope="row">
                {counted(trial.candidate)}
                {trial.candidate === 0 ? " (starting values)" : ""}
              </th>
              {isByOption ? <td className="mono">{trial.scenario}</td> : null}
              {settings.map((name) => (
                <td key={name}>{settingText(trial.values[name])}</td>
              ))}
              {goals.map((name) => {
                const found = trial.objectives[name];
                return (
                  <td key={name}>
                    {found === undefined
                      ? UNDEFINED
                      : meanText(name, found.value, found.unit, null)}
                  </td>
                );
              })}
              <td>{trial.feasible ? "yes" : "no"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function settingText(found: Trial["values"][string] | undefined): string {
  if (found === undefined || found.value === null) return UNDEFINED;
  if (found.unit === "1" && Number.isSafeInteger(found.value)) return counted(found.value);
  return quantity(found.value, found.unit);
}
