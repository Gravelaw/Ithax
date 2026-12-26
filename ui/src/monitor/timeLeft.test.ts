/** How long a run takes yet, and what a run is called (spec 3 "Run monitor"; issue 592). */
import { describe, expect, it } from "vitest";
import { whenText } from "../results/display";
import { aRun, RID } from "../test/runs";
import { runNames, sizeText } from "./runNames";
import { isEven, leftText, secondsLeft, tookSeconds } from "./timeLeft";

const size = { scenarios: 1, replications: 30, search: false };

describe("the time left", () => {
  it("is what the rest takes at the pace so far, once there is a pace", () => {
    expect(secondsLeft(30, 0.5)).toBe(30);
    expect(secondsLeft(100, 0.05)).toBeCloseTo(1900);
    expect(secondsLeft(100, 0.04)).toBeNull();
    expect(secondsLeft(4.9, 0.5)).toBeNull();
    expect(secondsLeft(30, 1)).toBeNull();
    expect(secondsLeft(30, Number.NaN)).toBeNull();
  });

  it("counts down between two reports, and never says less than nothing", () => {
    expect(secondsLeft(40, 0.5, 10)).toBe(20);
    expect(secondsLeft(70, 0.5, 40)).toBe(70);
  });

  it("is within a factor of two half way through a minute whose pace is uneven", () => {
    // Half of the repeat runs in 22 s to 38 s of a run of 60 s.
    for (const seconds of [22, 30, 38]) {
      const left = secondsLeft(seconds, 0.5) ?? 0;
      expect(left / (60 - seconds)).toBeGreaterThan(0.5);
      expect(left / (60 - seconds)).toBeLessThan(2);
    }
  });

  it("is told to 5 s below a minute and to the minute above", () => {
    expect(leftText(0.2)).toBe("About 5 s left");
    expect(leftText(33)).toBe("About 35 s left");
    expect(leftText(57.4)).toBe("About 55 s left");
    expect(leftText(58)).toBe("About 1 min left");
    expect(leftText(200)).toBe("About 3 min left");
    expect(leftText(3 * 3600 + 130)).toBe("About 3 h 2 min left");
  });

  it("is of a run whose repeat runs are alike", () => {
    expect(isEven(aRun({ size }))).toBe(true);
    expect(isEven(aRun({ size: { ...size, search: true } }))).toBe(false);
    expect(isEven(aRun())).toBe(false);
    expect(isEven(aRun({ size, chain: { members: [] } }))).toBe(false);
    expect(isEven(aRun({ size, experiment_id: null }))).toBe(false);
  });

  it("gives way to the time taken, which a run that never started has not", () => {
    expect(tookSeconds(aRun())).toBeCloseTo(2.9);
    expect(tookSeconds(aRun({ started: null }))).toBeNull();
    expect(tookSeconds(aRun({ ended: null }))).toBeNull();
    expect(tookSeconds(aRun({ ended: "no time" }))).toBeNull();
  });
});

describe("what a run is called", () => {
  it("is when it started, with the seconds where two share a minute", () => {
    const [early, late] = ["2026-11-08T10:15:31.000Z", "2026-11-08T10:16:00.000Z"];
    const names = runNames([
      aRun(),
      aRun({ run_id: "early", created: early }),
      aRun({ run_id: "late", created: late }),
    ]);
    const minute = whenText(early);
    expect(names.get(RID)).toBe(`${minute}:02`);
    expect(names.get("early")).toBe(`${minute}:31`);
    expect(names.get("late")).toBe(whenText(late));
  });

  it("says how much it is", () => {
    const search = { ...size, search: true };
    const member = { id: "a", experiment_id: "base", run_id: null, reused: false };
    expect(sizeText(aRun({ size }))).toBe("30 repeat runs");
    expect(sizeText(aRun({ size: { ...size, scenarios: 2, replications: 1 } }))).toBe(
      "2 options, 1 repeat run each",
    );
    expect(sizeText(aRun({ size: search }))).toBe("a search");
    expect(sizeText(aRun({ size: { ...search, scenarios: 3 } }))).toBe(
      "a search for each of 3 options",
    );
    expect(sizeText(aRun({ experiment_id: null }))).toBe("one plan");
    expect(sizeText(aRun({ chain: { members: [member, member] } }))).toBe("2 models");
    expect(sizeText(aRun())).toBe("");
  });
});
