/** The display rules of spec 4 "Finding rules", as `src/ithax/findings/display.py` has them. */
import { describe, expect, it } from "vitest";
import {
  clockText,
  clockValue,
  confidenceText,
  dateText,
  dayTimeText,
  dayTimeValue,
  figures,
  inUnit,
  isOfItemType,
  isShare,
  meanText,
  metricWords,
  noiseAmong,
  onDay,
  ownerWords,
  percent,
  planNumber,
  quantity,
  rangeText,
  roomText,
  timeUnit,
  UNDEFINED,
  unitWords,
  valueText,
  whenText,
} from "./display";
import { siValue } from "./RunAgain";

describe("display units", () => {
  it.each([
    [15.6914, 3, "15.7"],
    [2200, 3, "2,200"],
    [13.999999999999998, 4, "14"],
    [9.996, 3, "10"],
    [0.000277778, 3, "0.000278"],
    [-3.14158, 3, "-3.14"],
    [1234567, 3, "1,230,000"],
    [0, 3, "0"],
    [1e-7, 3, "0.0000001"],
    [Number.POSITIVE_INFINITY, 3, "Infinity"],
  ])("%s to %s figures is %s", (value, digits, text) => {
    expect(figures(value, digits)).toBe(text);
  });

  it("shows shares, times, rates and plain numbers", () => {
    expect(percent(0.900985)).toBe("90%");
    expect(timeUnit(59)).toEqual(["s", 1]);
    expect(timeUnit(3600)).toEqual(["h", 3600]);
    expect(timeUnit(-200_000)).toEqual(["d", 86400]);
    expect(quantity(941.5, "s")).toBe("15.7 min");
    expect(quantity(125.4, "s", 941.5)).toBe("2.09 min");
    expect(quantity(1 / 3600, "1/s")).toBe("1 per hour");
    expect(quantity(12.4, "1")).toBe("12.4");
    expect(isShare("weld.utilization", "1")).toBe(true);
    expect(isShare("weld.utilization", "s")).toBe(false);
    expect(isShare("model.wip.mean", "1")).toBe(false);
    expect(valueText("weld.utilization", 0.901, "1")).toBe("90.1%");
    expect(valueText("weld.wait.mean", null, "s")).toBe(UNDEFINED);
    expect(rangeText("weld.wait.mean", 125.4, "s", 941.5)).toBe("± 2.09 min");
    expect(rangeText("weld.wait.mean", 30, "s", null)).toBe("± 30 s");
    expect(rangeText("weld.utilization", 0.011, "1", 0.901)).toBe("± 1.1%");
    expect(rangeText("x", null, "1", 1)).toBe(UNDEFINED);
    expect(confidenceText(0.95)).toBe("95%");
    expect(confidenceText(0.975)).toBe("97.5%");
  });
});

describe("values near the float limit (review of pull request 165)", () => {
  it("shows a rate per second when its hourly figure is not a finite number", () => {
    expect(quantity(1e308, "1/s")).toMatch(/ per second$/);
    expect(quantity(1e308, "1/s")).not.toMatch(/Infinity/);
    expect(quantity(30 / 3600, "1/s")).toBe("30 per hour");
  });

  it("converts through inUnit, null where the result is not finite", () => {
    expect(inUnit(90, "min")).toBe(1.5);
    expect(inUnit(1 / 120, "1/h")).toBe(30);
    expect(inUnit(1e308, "1/h")).toBeNull();
    expect(inUnit(1, "furlong")).toBeNull();
  });
});

describe("readable units and times (#96)", () => {
  it.each([
    ["s", "seconds"],
    ["min", "minutes"],
    ["h", "hours"],
    ["d", "days"],
    ["1/s", "per second"],
    ["1/min", "per minute"],
    ["1/h", "per hour"],
    ["1/d", "per day"],
    ["1", "no unit"],
    ["kg", "kg"],
    ["constructor", "constructor"],
    ["1/toString", "1/toString"],
  ])("names the unit %s in words: %s", (symbol, words) => {
    expect(unitWords(symbol)).toBe(words);
  });

  it("gives a moment as a day, a short month, a year and a time, in local time", () => {
    const moment = new Date(2026, 10, 8, 10, 15, 2);
    expect(whenText(moment.toISOString())).toBe("8 Nov 2026, 10:15");
    expect(dateText(moment.toISOString())).toBe("8 Nov 2026");
  });

  it("gives text that is not a moment as it is", () => {
    expect(whenText("soon")).toBe("soon");
    expect(dateText("")).toBe("");
  });
});

describe("an item type's measures (issue 1164)", () => {
  it.each([
    ["exit.bread.throughput", true],
    ["exit.wait.wait.mean", true],
    ["till.wait.mean", false],
    ["till.state.working", false],
    ["till.utilization", false],
    ["people.sick.final", false],
  ])("%s is one: %s", (metric, isOne) => {
    expect(isOfItemType(metric)).toBe(isOne);
  });

  it("name the type after the block", () => {
    expect([ownerWords("till"), ownerWords("till.bread")]).toEqual(["till", "till (bread)"]);
  });
});

describe("metric names in words (#91)", () => {
  it.each([
    ["till.wait.mean", "till: average wait"],
    ["till.utilization", "till: busy share"],
    ["exit.throughput", "exit: throughput"],
    ["exit.cycle_time.mean", "exit: average time in the system"],
    ["till.queue_length.max", "till: longest queue"],
    ["till.queue_length.mean", "till: average queue length"],
    ["shelf.stock.mean", "shelf: average stock"],
    ["arrivals.created", "arrivals: items created"],
    ["exit.count", "exit: items finished"],
    ["model.wip.mean", "whole model: average items in the system"],
    ["till.new_thing.max", "till: new thing max"],
    ["model.wip", "whole model: items in the system"],
    ["till.queue_length", "till: queue length"],
    ["plain", "plain"],
    // An item type's (issue 1164).
    ["till.bread.wait.mean", "till: average wait (bread)"],
    ["exit.wait.count", "exit: items finished (wait)"],
    // A name on Object.prototype is not a statistic (review of PR #46).
    ["till.constructor", "till: constructor"],
  ])("%s reads %s", (metric, words) => {
    expect(metricWords(metric)).toBe(words);
  });
});

describe("a limit's room left (issue 423)", () => {
  it.each([
    // HS71 on SCIP: fully used within the solver's tolerance
    [{ tight: true, slack: -0.000000795 }, "0"],
    [{ tight: true, slack: 5.7e-14 }, "0"],
    [{ tight: false, slack: 30 }, "30"],
    [{ tight: false, slack: 1234.567 }, "1,234.567"],
    [{ tight: true, slack: null }, UNDEFINED],
  ])("%j is %s", (limit, text) => {
    expect(roomText(limit)).toBe(text);
  });
});

/** The same cases are in `tests/findings/test_display.py`, which reads them here. */
const PLAN_NUMBERS: [number, string][] = [
  [1040444.375, "1,040,444.375"],
  [19240822.449, "19,240,822.449"],
  [107842.5925925926, "107,842.593"],
  [2200, "2,200"],
  [13.999999999999998, "14"],
  [16.666666666666668, "16.6667"],
  [0.0123456789, "0.0123457"],
  [999.99996, "1,000"],
  [0.0625, "0.0625"],
  [1000.0625, "1,000.063"],
  [-1000.0625, "-1,000.063"],
  [-0.0, "0"],
  [1e-7, "0.0000001"],
  [-8e-7, "-0.0000008"],
  [4.8e-7, "0.00000048"],
  [123456789012345680, "123,456,789,012,346,000"],
];

describe("a plan's numbers (issue 693)", () => {
  it.each(PLAN_NUMBERS)("%d is %s", (value, shown) => {
    expect(planNumber(value)).toBe(shown);
  });
  it("leaves a number that is not finite as it is", () => {
    expect(planNumber(Number.POSITIVE_INFINITY)).toBe("Infinity");
  });
});

/** A plan's decisions, or its duals, and which read as 0; as in `tests/findings/test_display.py`. */
const NOISE_CASES: [number[], boolean[]][] = [
  [[1e-7], [false]],
  [
    [8e-7, 0],
    [false, true],
  ],
  [
    [6e-8, 1.2e-7],
    [false, false],
  ],
  [
    [4.37e-12, 5000],
    [true, false],
  ],
  [
    [4.37e-12, -2e-12, 9e-13],
    [true, true, true],
  ],
  [
    [1000000000, 0.5, 0.00002, 1e-8],
    [false, false, false, true],
  ],
  [
    [100, -5e-8, 5e-7],
    [false, true, false],
  ],
  [
    [0, 0],
    [true, true],
  ],
  [[], []],
];

describe("a solver's noise is judged beside the plan's own numbers (issue 693)", () => {
  it.each(NOISE_CASES)("%j", (values, zero) => {
    const noise = noiseAmong(values);
    expect(values.map((value) => planNumber(value, noise) === "0")).toEqual(zero);
  });
  it("passes over a dual that is not given, and a number that is not finite", () => {
    expect(noiseAmong([null, Number.POSITIVE_INFINITY, Number.NaN, 1])).toBe(1e-9);
  });
});

describe("a whole count with no range is shown in full (#418)", () => {
  it.each([
    // failure_speed's exit.count, exact: 5,249, not 5,250
    ["exit.count", 5249, "1", 0, "5,249"],
    ["exit.count", 1234567, "1", 0, "1,234,567"],
    // a mean with a range keeps three figures
    ["store.level.mean", 9943.97, "1", 30.2, "9,940"],
    ["exit.count", 5249, "1", 12, "5,250"],
    ["exit.count", 5249, "1", null, "5,250"],
    // not whole, or not a count
    ["exit.count", 5249.5, "1", 0, "5,250"],
    ["till.wait.mean", 5249, "s", 0, "1.46 h"],
    ["till.utilization", 1, "1", 0, "100%"],
  ])("%s %s (%s) ± %s is %s", (metric, mean, unit, halfWidth, text) => {
    expect(meanText(metric, mean, unit, halfWidth)).toBe(text);
  });

  it("says an undefined mean is not defined", () => {
    expect(meanText("exit.count", null, "1", 0)).toBe(UNDEFINED);
  });
});

it("tells a time as a clock does", () => {
  const told = [-3, 0, 59.9, 60, 65, 600, 3599, 3600, 7380].map(clockText);
  expect(told).toEqual([
    "0 s",
    "0 s",
    "59 s",
    "1 min",
    "1 min 5 s",
    "10 min",
    "59 min 59 s",
    "1 h",
    "2 h 3 min",
  ]);
});

it.each([
  // Typed, in the model file, and shown again.
  ["8:30", "510 min", "8:30"],
  ["08:05", "485 min", "8:05"],
  ["8", "8 h", "8:00"],
  ["24:00", "1440 min", "24:00"],
  ["8.5 h", "8.5 h", "8:30"],
  ["472230:45", "28333845 min", "472230:45"],
  ["90 s", "90 s", "90 s"],
  ["10min", "10min", "10min"],
  ["0830", "0830", "0830"],
  ["8:5", "8:5", "8:5"],
  ["-1:00", "-1:00", "-1:00"],
])("a time of day typed as %s is %s in the file, shown as %s", (typed, written, text) => {
  expect(dayTimeValue(typed)).toBe(written);
  expect(dayTimeText(written)).toBe(text);
});

describe("siValue", () => {
  it("reads a bound of a parameter as the model file writes it", () => {
    const cases = [5, "2 h", "30 1/h", "1.5 1/min", "2 kg", undefined];
    expect(cases.map(siValue)).toEqual([5, 7200, 30 / 3600, 1.5 / 60, null, null]);
  });
});

describe("clockValue", () => {
  it.each([
    ["8", "8 h"],
    ["08:00", "8 h"],
    ["8:30", "510 min"],
    ["24:00", "24 h"],
    ["0:00", "0 h"],
    ["day 2, 8:00", "32 h"],
    ["Day 2 8:30", "1950 min"],
    // The service says what is wrong with anything else.
    ["8 h", "8 h"],
    ["0830", "0830"],
    ["8:60", "8:60"],
    ["day 0, 8:00", "day 0, 8:00"],
    ["", ""],
  ])("reads %j as %j", (typed, written) => {
    expect(clockValue(typed)).toBe(written);
  });
});

describe("onDay", () => {
  it("rounds to a whole minute", () => {
    expect(onDay(86_400 + 90)).toBe("day 2, 0:02");
  });
});
