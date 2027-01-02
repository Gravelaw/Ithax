/** What "How stations spend their time" shows (issue 820), from the run's `state.*` metrics. */
import { isShown, STATE } from "./display";
import type { Scenario } from "./summary";

export interface StationState {
  key: string;
  title: string;
  means: string;
}

/** The states in the order of spec 2 "How a station spends its time". */
export const STATES: readonly StationState[] = [
  { key: "working", title: "Working", means: "Its units serve an item" },
  {
    key: "setup",
    title: "Set-up",
    means: "Its units are set up for an item of another type than the one before",
  },
  {
    key: "blocked",
    title: "Blocked",
    means: "Its units hold an item that cannot go on, such as one the next block has no room for",
  },
  {
    key: "waiting",
    title: "Waiting for the pool",
    means: "Its units hold an item that waits for a unit of the pool",
  },
  { key: "down", title: "Down", means: "Its units have failed, or are stopped by a failure" },
  { key: "off_shift", title: "Off shift", means: "Its units are not scheduled, or are absent" },
  { key: "idle", title: "Idle", means: "Its units have no item" },
];

export interface StationRow {
  station: string;
  scenario: string;
  /** Each state's share by its key, in `STATES`' order; `null` when it is not defined. */
  shares: Record<string, number | null>;
}

/** A row for each station of each option, the options of one station together, and the states
 * that any of them is in. */
export function stationRows(scenarios: readonly Scenario[]): {
  rows: StationRow[];
  states: StationState[];
} {
  const found = new Map<string, StationRow[]>();
  for (const scenario of scenarios) {
    const metrics = new Map(scenario.metrics);
    for (const name of metrics.keys()) {
      const [station = "", rest] = name.split(`.${STATE}`);
      if (rest !== STATES[0]?.key) continue;
      const shares: Record<string, number | null> = {};
      for (const { key } of STATES) {
        const estimate = metrics.get(`${station}.${STATE}${key}`);
        if (estimate !== undefined) shares[key] = estimate.mean;
      }
      const rows = found.get(station) ?? [];
      found.set(station, [...rows, { station, scenario: scenario.id, shares }]);
    }
  }
  const rows = [...found.values()].flat();
  const states = STATES.filter(({ key }) => rows.some(({ shares }) => isShown(shares[key] ?? 0)));
  return { rows, states };
}
