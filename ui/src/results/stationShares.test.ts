/** How stations spend their time, from the run's metrics (issue 820). */
import { describe, expect, it } from "vitest";
import type { Estimate } from "../api/types";
import { stationRows } from "./stationShares";

const share = (mean: number | null): Estimate => ({ mean, half_width: null, unit: "1", n: 1 });
const press: [string, Estimate][] = [
  ["press.utilization", share(1)],
  ["press.state.working", share(2 / 3)],
  ["press.state.blocked", share(1 / 3)],
  ["press.state.waiting", share(0)],
  ["press.state.down", share(1e-17)],
  ["press.state.off_shift", share(0)],
  ["press.state.idle", share(0)],
];
const crew: [string, Estimate][] = [
  ["crew.state.working", share(0.5)],
  ["crew.state.blocked", share(0)],
  ["crew.state.off_shift", share(0.25)],
  ["crew.state.idle", share(0.25)],
];

describe("the shares of a station's time", () => {
  it("have a row for each option, and a column for each state that a station is in", () => {
    const { rows, states } = stationRows([
      { id: "today", metrics: [...press, ...crew] },
      { id: "buffer", metrics: press },
    ]);
    expect(rows.map(({ station, scenario }) => [station, scenario])).toEqual([
      ["press", "today"],
      ["press", "buffer"],
      ["crew", "today"],
    ]);
    expect(states.map(({ key }) => key)).toEqual(["working", "blocked", "off_shift", "idle"]);
    expect(rows[2]?.shares).toEqual({ working: 0.5, blocked: 0, off_shift: 0.25, idle: 0.25 });
  });

  it("have the time of set-ups beside the time at work (issue 1164)", () => {
    const { states } = stationRows([
      { id: "default", metrics: [...press, ["press.state.setup", share(0.1)]] },
    ]);
    expect(states.map(({ key }) => key)).toEqual(["working", "setup", "blocked"]);
  });

  it("are none for a run from before they were kept", () => {
    expect(stationRows([{ id: "default", metrics: press.slice(0, 1) }])).toEqual({
      rows: [],
      states: [],
    });
  });

  it("may be undefined", () => {
    const { rows, states } = stationRows([
      { id: "default", metrics: [["press.state.working", share(null)]] },
    ]);
    expect(rows[0]?.shares).toEqual({ working: null });
    expect(states).toEqual([]);
  });
});
