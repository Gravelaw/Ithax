/** How long a run takes yet, and what a run is called (spec 3 "Run monitor"; issue 592). */
import { describe, expect, it } from "vitest";
import { whenText } from "../results/display";
import { aRun, RID } from "../test/runs";
import { runNames, sizeText } from "./runNames";
import { isEven, leftText, paceOf, secondsLeft, tookSeconds } from "./timeLeft";

const ONE = { kind: "steady" } as const;
const rounds = (count: number, atOnce: number, hasOptions = false) =>
  ({ kind: "rounds", count, atOnce, hasOptions }) as const;

/** When each of `durations` ends, `atOnce` going on together. */
function ends(durations: readonly number[], atOnce: number): number[] {
  const free = Array.from({ length: atOnce }, () => 0);
  const ended = durations.map((duration) => {
    const first = free.indexOf(Math.min(...free));
    const end = (free[first] ?? 0) + duration;
    free[first] = end;
    return end;
  });
  return ended.sort((a, b) => a - b);
}

const size = { scenarios: 1, replications: 30, search: false };

describe("the time left", () => {
  it("is what the rest takes at the pace so far, once there is a pace", () => {
    expect(secondsLeft(30, 0.5, 0, ONE)).toBe(30);
    expect(secondsLeft(100, 0.05, 0, ONE)).toBeCloseTo(1900);
    expect(secondsLeft(100, 0.04, 0, ONE)).toBeNull();
    expect(secondsLeft(4.9, 0.5, 0, ONE)).toBeNull();
    expect(secondsLeft(30, 1, 0, ONE)).toBeNull();
    expect(secondsLeft(30, Number.NaN, 0, ONE)).toBeNull();
  });

  it("counts down between two reports, and never says less than nothing", () => {
    expect(secondsLeft(40, 0.5, 10, ONE)).toBe(20);
    expect(secondsLeft(70, 0.5, 40, ONE)).toBe(70);
  });

  it("counts the rounds of repeat runs that go on at once", () => {
    const ten = rounds(10, 8);
    // The first of a round of eight says that all are nearly done, and that one more round comes.
    expect(secondsLeft(100, 0.1, 0, ten)).toBe(100);
    expect(secondsLeft(110, 0.8, 0, ten)).toBe(110);
    expect(secondsLeft(200, 0.9, 0, ten)).toBeCloseTo(6.25);
    // All go on at once: the first to end says only that the end is near.
    expect(secondsLeft(100, 0.25, 0, rounds(4, 8))).toBeNull();
  });

  it.each([
    [10, 8],
    [16, 8],
    [30, 8],
    [60, 4],
    [7, 1],
  ])("is near the truth when half of %i repeat runs are done, %i at once", (count, atOnce) => {
    const durations = Array.from({ length: count }, (_, at) => 90 + ((at * 7) % 21));
    const times = ends(durations, atOnce);
    const half = Math.ceil(count / 2);
    const now = times[half - 1] ?? 0;
    const truth = (times.at(-1) ?? 0) - now;
    const left = secondsLeft(now, half / count, 0, atOnce === 1 ? ONE : rounds(count, atOnce)) ?? 0;
    expect(left / truth).toBeGreaterThan(0.5);
    expect(left / truth).toBeLessThan(2);
  });

  it("says no less than the share does where another option may take longer", () => {
    // Ten repeat runs of 100 s are done, then ten of 300 s, eight at once.
    expect(secondsLeft(280, 0.5, 80, rounds(20, 8))).toBe(20);
    expect(secondsLeft(280, 0.5, 80, rounds(20, 8, true))).toBe(120);
  });

  it("needs to know how many repeat runs go on at once", () => {
    const replicating = { started: "", ended: null, at_once: 4 };
    expect(paceOf(aRun({ size, replicating }))).toEqual(rounds(30, 4));
    expect(paceOf(aRun({ size: { ...size, scenarios: 2 }, replicating }))).toEqual(
      rounds(60, 4, true),
    );
    expect(paceOf(aRun({ size, replicating: { ...replicating, at_once: null } }))).toEqual(ONE);
    expect(paceOf(aRun({ size: { ...size, replications: null }, replicating }))).toEqual(ONE);
    expect(paceOf(aRun({ size, replicating: null }))).toBeNull();
    expect(paceOf(aRun({ size: null, replicating }))).toBeNull();
  });

  it("is within a factor of two half way through a minute whose pace is uneven", () => {
    // Half of the repeat runs in 22 s to 38 s of a run of 60 s.
    for (const seconds of [22, 30, 38]) {
      const left = secondsLeft(seconds, 0.5, 0, ONE) ?? 0;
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

  it("is numbered where two were accepted in the same second, as a chain and its model", () => {
    const member = aRun({ run_id: "member", created: "2026-11-08T10:15:31.046Z" });
    const names = runNames([
      aRun({ run_id: "chain", created: "2026-11-08T10:15:31.000Z" }),
      member,
    ]);
    expect(names.get("member")).toBe(`${names.get("chain")} (2)`);
  });

  it("says how much it is", () => {
    const search = { ...size, search: true };
    const member = { id: "a", experiment_id: "base", run_id: null, reused: false };
    expect(sizeText(aRun({ size }))).toBe("30 repeat runs");
    expect(sizeText(aRun({ size: { ...size, scenarios: 2, replications: 1 } }))).toBe(
      "2 options, 1 repeat run each",
    );
    const fixed = { ...size, replications: null };
    expect(sizeText(aRun({ size: fixed }))).toBe("one run");
    expect(sizeText(aRun({ size: { ...fixed, scenarios: 3 } }))).toBe("3 options");
    expect(sizeText(aRun({ size: search }))).toBe("a search");
    expect(sizeText(aRun({ size: { ...search, scenarios: 3 } }))).toBe(
      "a search for each of 3 options",
    );
    expect(sizeText(aRun({ experiment_id: null }))).toBe("one plan");
    expect(sizeText(aRun({ chain: { members: [member, member] } }))).toBe("2 models");
    expect(sizeText(aRun())).toBe("");
  });
});
