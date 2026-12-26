/** The data and options of the Results charts (AKS-138). */
import { init } from "echarts/core";
import { describe, expect, it } from "vitest";
// The parts of ECharts the interface registers, as the chart chunk does (issue 267).
import { chartTheme } from "../charts/draw";
import type { Draw } from "../charts/theme";
import { LOOK } from "../test/look";
import {
  frontSummary,
  networkSummary,
  optionsSummary,
  paretoSummary,
  planSummary,
  searchSummary,
} from "../test/runs";
import {
  type BarGroup,
  type BarValue,
  barGroups,
  barRows,
  barsOption,
  decisionsOption,
  drawnDecisions,
  frontOption,
  leftOutText,
  overTime,
  overTimeOption,
  timeseriesMetrics,
  trialPoints,
  trialsOption,
} from "./charts";
import { UNDEFINED } from "./display";
import { unitsIn, unitsOf } from "./measureUnits";
import {
  type Scenario,
  type Solution,
  scenariosOf,
  searchOf,
  solutionOf,
  tradeOffOf,
} from "./summary";

type Axis = {
  name?: string;
  data?: string[];
  min?: number;
  max?: number;
  axisLabel: { formatter: (tick: number) => string };
};
type Option = {
  xAxis: Axis;
  yAxis: Axis & Axis[];
  series: Series[];
  legend?: { data: string[] };
  tooltip: { formatter: (params: unknown) => HTMLElement | "" };
};
/** An option as the theme makes it. */
const drawn = (draw: Draw) => draw(chartTheme(LOOK)) as unknown as Option;
/** The tooltip of a row, a line of text each. */
function tip(draw: Draw, row: number): (string | null)[] {
  const box = drawn(draw).tooltip.formatter([{ data: { row } }]);
  return box === "" ? [] : [...box.children].map((line) => line.textContent);
}

type Series = { id: string; type: string; name?: string; data: unknown[] };

/** A bar of `mean` in the unit that its group's axis has too. */
function bar(mean: number, half: number | null, unit = " min"): BarValue {
  const said = (value: number) => `${value}${unit}`;
  return {
    mean,
    half,
    text: said(mean),
    range: half === null ? UNDEFINED : `± ${said(half)}`,
    ends: half === null ? null : `${said(mean - half)} to ${said(mean + half)}`,
  };
}

const groupsOf = (scenarios: Scenario[]) => barGroups(scenarios, unitsIn(scenarios));

describe("the bars of a run", () => {
  it("groups utilization and waits by component, per scenario, in display units", () => {
    const groups = barGroups(scenariosOf(optionsSummary()), unitsOf(optionsSummary()));
    expect(groups.map(({ symbol, verb }) => [symbol, verb])).toEqual([
      ["%", "busy"],
      ["min", "average wait"],
    ]);
    expect(groups.map((group) => [group.family, group.heading, group.components])).toEqual([
      ["utilization", "Busy share", ["cut", "weld"]],
      ["wait.mean", "Average wait", ["cut", "weld"]],
    ]);
    const waits = groups[1];
    expect(waits?.scenarios).toEqual(["default", "faster"]);
    expect(waits?.values[0]?.[1]?.mean).toBeCloseTo(15.69, 2);
    expect(waits?.values[0]?.[1]?.half).toBeCloseTo(2.09, 2);
    expect(waits?.values[0]?.[1]).toMatchObject({
      text: "15.7 min",
      range: "± 2.09 min",
      ends: "13.6 min to 17.8 min",
    });
    const sparse = groupsOf([
      { id: "a", metrics: [["s.wait.mean", { mean: null, half_width: null, unit: "s", n: 0 }]] },
      { id: "b", metrics: [["s.wait.mean", { mean: 30, half_width: null, unit: "s", n: 2 }]] },
      { id: "c", metrics: [] },
    ]);
    expect(sparse[0]?.values).toEqual([
      [null],
      [{ mean: 30, half: null, text: "30 s", range: UNDEFINED, ends: null }],
      [null],
    ]);
  });

  const GROUP: BarGroup = {
    family: "wait.mean",
    title: "Average wait",
    heading: "Average wait",
    symbol: "min",
    verb: "average wait",
    components: ["a", "b"],
    scenarios: ["one", "two"],
    values: [
      [bar(10, 30), bar(5, 1)],
      [bar(8, null), null],
    ],
  };

  it("draws no chart of one bar, nor of none (issue 593)", () => {
    const wait = { mean: 30, half_width: 1, unit: "s", n: 30 };
    expect(groupsOf([{ id: "a", metrics: [] }])).toEqual([]);
    expect(groupsOf([{ id: "a", metrics: [["s.wait.mean", wait]] }])).toEqual([]);
  });

  it("says a short wait in its own unit beside a long one's (issue 593)", () => {
    const wait = (mean: number) => ({ mean, half_width: 0.6, unit: "s", n: 30 });
    const [group] = groupsOf([
      {
        id: "a",
        metrics: [
          ["till.wait.mean", wait(14.6)],
          ["oven.wait.mean", wait(7200)],
        ],
      },
    ]);
    if (group === undefined) throw new Error("No group.");
    expect(group.symbol).toBe("h");
    expect(tip(barsOption(group), 0)).toEqual(["till: average wait 14.6 s, likely 14 s to 15.2 s"]);
  });

  it("draws a row per component and scenario, in the table's order", () => {
    expect(barRows(GROUP).map(({ component, scenario }) => `${component} ${scenario}`)).toEqual([
      "a one",
      "a two",
      "b one",
      "b two",
    ]);
    const option = drawn(barsOption(GROUP));
    // The options, each component on its first row, and the values.
    expect(option.yAxis.map((axis) => axis.data)).toEqual([
      ["one", "two", "one", "two"],
      ["a", "", "b", ""],
      ["10 min", "8 min", "5 min", "not defined"],
    ]);
    // [row, low, average, high, scenario]; none for what is not defined.
    expect(option.series[0]?.data).toEqual([
      { value: [0, -20, 10, 40, 0], row: 0 },
      { value: [1, null, 8, null, 1], row: 1 },
      { value: [2, 4, 5, 6, 0], row: 2 },
    ]);
    const alone = drawn(
      barsOption({ ...GROUP, scenarios: ["one"], values: [GROUP.values[0] ?? []] }),
    );
    expect(alone.yAxis.map((axis) => axis.data)).toEqual([
      ["a", "b"],
      ["10 min", "5 min"],
    ]);
  });

  it("says a row in plain words", () => {
    const share: BarGroup = {
      ...GROUP,
      symbol: "%",
      verb: "busy",
      components: ["till"],
      scenarios: ["base"],
      values: [[bar(90, 4, "%")]],
    };
    expect(tip(barsOption(share), 0)).toEqual(["till: busy 90%, likely 86% to 94%"]);
    expect(tip(barsOption(GROUP), 1)).toEqual(["a (two): average wait 8 min"]);
    expect(tip(barsOption(GROUP), 3)).toEqual(["b (two): not defined"]);
    expect(tip(barsOption(GROUP), 9)).toEqual([]);
    // A share's axis is the whole 0 to 100%, unless a range leaves it.
    expect(drawn(barsOption(share)).xAxis).toMatchObject({ min: 0, max: 100 });
    const over = { ...share, values: [[bar(98, 4, "%")]] };
    expect(drawn(barsOption(over)).xAxis).toMatchObject({ min: 0, max: 125 });
  });

  it.each([
    ["inside", 90, 4, ["0%", "25%", "50%", "75%", "100%"]],
    ["below 0", 5, 30, ["-25%", "0%", "25%", "50%", "75%", "100%"]],
    ["above 100", 98, 6, ["0%", "25%", "50%", "75%", "100%", "125%"]],
    ["both", 50, 90, ["-50%", "0%", "50%", "100%", "150%"]],
    ["far out", 50, 340, ["-300%", "-200%", "-100%", "0%", "100%", "200%", "300%", "400%"]],
    ["very wide", 50, 900, ["-1,000%", "-500%", "0%", "500%", "1,000%"]],
    [
      "wider still",
      50,
      45_000,
      ["-60,000%", "-40,000%", "-20,000%", "0%", "20,000%", "40,000%", "60,000%"],
    ],
  ])(
    "a busy share's axis has a few even ticks, one at 0, its range %s",
    (_where, mean, half, ticks) => {
      const share = { ...GROUP, symbol: "%", components: ["till"], scenarios: ["base"] };
      const box = document.createElement("div");
      const chart = init(box, null, { renderer: "svg", width: 600, height: 80 });
      chart.setOption(drawn(barsOption({ ...share, values: [[bar(mean, half, "%")]] })));
      // The first is the row's value; the ticks follow.
      const written = [...box.querySelectorAll("text")].map((text) => text.textContent);
      expect(written.filter((text) => /%$/.test(text ?? "")).slice(1)).toEqual(ticks);
      chart.dispose();
    },
  );

  it("drawn by ECharts, the axis holds both ends of every range", () => {
    const box = document.createElement("div");
    const chart = init(box, null, { renderer: "svg", width: 600, height: 300 });
    chart.setOption(drawn(barsOption(GROUP)));
    const model = chart as unknown as {
      getModel(): {
        getComponent(type: string): { axis: { scale: { getExtent(): number[] } } };
      };
    };
    const [low, high] = model.getModel().getComponent("xAxis").axis.scale.getExtent();
    expect(low).toBeLessThanOrEqual(-20);
    expect(high).toBeGreaterThanOrEqual(40);
    chart.dispose();
  });
});

describe("over time", () => {
  const rows = [
    { scenario: "default", replication: 0, metric: "till.utilization", time_s: 0, value: 0.5 },
    { scenario: "default", replication: 1, metric: "till.utilization", time_s: 0, value: 0.7 },
    { scenario: "default", replication: 0, metric: "till.utilization", time_s: 7200, value: 1 },
    { scenario: "default", replication: 0, metric: "till.queue_length", time_s: 0, value: 2 },
    { scenario: "b", replication: 0, metric: "till.utilization", time_s: 7200, value: 0 },
    { scenario: "default", metric: "till.utilization", time_s: "x", value: 1 },
    { scenario: 3, metric: "till.utilization", time_s: 0, value: 1 },
  ];

  it("averages the repeat runs at each time, per scenario, in display units", () => {
    expect(timeseriesMetrics(rows)).toEqual(["till.utilization", "till.queue_length"]);
    const share = overTime(rows, "till.utilization");
    expect(share.timeSymbol).toBe("h");
    expect(share.times).toEqual([0, 2]);
    expect(share.unit).toBe("%");
    expect(share.lines).toEqual([
      { scenario: "default", values: [60, 100] },
      { scenario: "b", values: [null, 0] },
    ]);
    const queue = overTime(rows, "till.queue_length");
    expect(queue.lines).toEqual([{ scenario: "default", values: [2] }]);
    expect(queue.unit).toBe("");
    expect(overTime([], "x").timeSymbol).toBe("s");
    const option = drawn(overTimeOption(share));
    expect(option.series[1]?.data).toEqual([
      { value: [0, null], row: 0 },
      { value: [2, 0], row: 1 },
    ]);
    expect(option.xAxis.axisLabel.formatter(2)).toBe("2 h");
    expect(option.yAxis.axisLabel.formatter(60)).toBe("60%");
    expect(tip(overTimeOption(share), 0)).toEqual(["0 h", "● default: 60%", "■ b: not defined"]);
    // Two lines are named at their ends; one needs no name.
    const named = (draw: Draw) =>
      drawn(draw).series.map(
        (item) => (item as unknown as { endLabel: { show: boolean } }).endLabel.show,
      );
    expect(named(overTimeOption(share))).toEqual([true, true]);
    expect(named(overTimeOption(queue))).toEqual([false]);
    // The last time's label ends with the axis where names stand beside it (issue 799).
    const last = (draw: Draw) =>
      (drawn(draw).xAxis.axisLabel as { alignMaxLabel?: string }).alignMaxLabel;
    expect([last(overTimeOption(share)), last(overTimeOption(queue))]).toEqual([
      "right",
      undefined,
    ]);
  });
});

describe("a search's trials", () => {
  it("draws each trial, filled when it meets every limit, and the best found", () => {
    const search = searchOf(searchSummary());
    if (search === null) throw new Error("no search");
    const points = trialPoints(search);
    expect(points.unit).toBe("min");
    expect(points.feasible).toEqual([
      [0, 4.5],
      [1, 0.245],
    ]);
    expect(points.infeasible).toEqual([[2, 0.025]]);
    expect(points.best).toBeCloseTo(0.245);
    const option = drawn(trialsOption(search, points));
    const { series } = option;
    expect(series.map((item) => item.name)).toEqual([
      "Meets every limit",
      "Breaks a limit",
      "Best found",
    ]);
    expect(series[2]?.data).toEqual([
      [0, points.best],
      [2, points.best],
    ]);
    // A mark's row is its trial's number, so the table lights the same one in any order.
    expect(series[1]?.data).toEqual([{ value: [2, points.infeasible[0]?.[1]], row: 2 }]);
    expect(option.legend?.data).toEqual(["Meets every limit", "Breaks a limit"]);
    expect(option.yAxis.name).toBe("till: average wait");
    expect(tip(trialsOption(search, points), 1)).toEqual([
      "Trial 1 (best)",
      "till: average wait 0.245 min",
      "meets every limit",
    ]);
    const none = drawn(trialsOption(search, { ...points, best: null, infeasible: [] }));
    expect(none.series).toHaveLength(2);
    expect(none.legend?.data).toEqual(["Meets every limit"]);
    const hourly = drawn(trialsOption(search, { ...points, unit: "per hour" }));
    expect(hourly.yAxis.name).toBe("till: average wait (per hour)");
  });

  it("chooses the unit of the objective metric", () => {
    const base = searchOf(searchSummary());
    if (base === null) throw new Error("no search");
    const of = (unit: string, metric = base.metric) =>
      trialPoints({
        ...base,
        metric,
        trials: base.trials.map((trial) => ({
          ...trial,
          objective: trial.objective && { ...trial.objective, unit },
        })),
      }).unit;
    expect(of("1/s")).toBe("per hour");
    expect(of("1", "till.utilization")).toBe("%");
    expect(of("1")).toBe("");
    expect(trialPoints({ ...base, trials: [] }).unit).toBe("");
  });
});

describe("an optimization's decisions", () => {
  const decisions = (solution: Solution) => decisionsOption(solution, drawnDecisions(solution));

  it("draws a bar per decision with its value", () => {
    const option = drawn(decisions(solutionOf(planSummary())));
    expect(option.series[0]?.data).toMatchObject([
      { value: 24, row: 0 },
      { value: 14, row: 1 },
    ]);
    expect(option.yAxis.map((axis) => axis.data)).toEqual([
      ["chairs", "tables"],
      ["24", "14"],
    ]);
    expect(tip(decisions(solutionOf(planSummary())), 1)).toEqual(["tables: 14"]);
    // A decision may be negative (a free or negative bound): the axis is not cut at zero.
    const negative = drawn(decisions({ ...solutionOf(planSummary()), variables: [["x", -3]] }));
    expect(negative.xAxis.min).toBeUndefined();
    expect(leftOutText(drawnDecisions(solutionOf(planSummary())))).toBeNull();
  });

  it("draws only the largest that fit, in the model's order, and says what it left out (issue 693)", () => {
    const solution = solutionOf(networkSummary());
    const found = drawnDecisions(solution);
    expect(found).toMatchObject({ left: 51, tied: false, zero: 749 });
    expect(found.rows).toHaveLength(16);
    expect(found.rows).toEqual([...found.rows].sort((a, b) => a - b));
    const sizes = solution.variables.map(([, value]) => Math.abs(value));
    const least = Math.min(...found.rows.map((row) => sizes[row] ?? 0));
    const left = sizes.filter((_, row) => !found.rows.includes(row));
    expect(Math.max(...left)).toBeLessThanOrEqual(least);
    expect(leftOutText(found)).toBe(
      "Drawn: the 16 largest decisions. Left out: 51 smaller and 749 at 0.",
    );
    const option = drawn(decisionsOption(solution, found));
    expect(option.series[0]?.data).toHaveLength(16);
    // A mark's row is its place in the plan, as the table's row is.
    const row = found.rows[15] ?? 0;
    expect(tip(decisionsOption(solution, found), row)[0]).toContain(solution.variables[row]?.[0]);
  });

  it("draws no bar for a decision at 0, noise of the solver included, and keeps a negative one", () => {
    const variables: [string, number][] = [
      ["a", 4.37e-12],
      ["b", -3],
      ["c", 0],
      ["d", 2],
    ];
    const found = drawnDecisions({ ...solutionOf(planSummary()), variables });
    expect(found).toEqual({ rows: [1, 3], left: 0, tied: false, zero: 2 });
    expect(leftOutText(found)).toBe("Drawn: every decision not at 0. Left out: 2 at 0.");
    const all: [string, number][] = Array.from({ length: 20 }, (_, at) => [`d${at}`, at + 1]);
    expect(leftOutText(drawnDecisions({ ...solutionOf(planSummary()), variables: all }))).toBe(
      "Drawn: the 16 largest decisions. Left out: 4 smaller.",
    );
  });

  it.each([
    // 21 yes-or-no decisions, all yes (review of issue 693).
    [Array(21).fill(1), "Drawn: 16 of the largest decisions. Left out: 5 no larger."],
    [
      [...Array(15).fill(9), 2, -2, 1, 0],
      "Drawn: 16 of the largest decisions. Left out: 2 no larger and 1 at 0.",
    ],
    // Equal as the table shows them.
    [
      [...Array(16).fill(2), 1.9999999999],
      "Drawn: 16 of the largest decisions. Left out: 1 no larger.",
    ],
    [[...Array(16).fill(2), 1], "Drawn: the 16 largest decisions. Left out: 1 smaller."],
  ])("never calls an equal decision smaller: %j", (values: number[], words) => {
    const variables = values.map((value, at): [string, number] => [`d${at}`, value]);
    const found = drawnDecisions({ ...solutionOf(planSummary()), variables });
    expect(leftOutText(found)).toBe(words);
  });
});

describe("frontOption", () => {
  it("draws a search's front in display units, named as Key numbers name them (issue 419)", () => {
    const tradeOff = searchOf(paretoSummary())?.front;
    if (!tradeOff) throw new Error("the fixture has a front");
    const option = drawn(frontOption(tradeOff));
    expect(option.xAxis.name).toBe("till: average wait");
    expect(option.xAxis.axisLabel.formatter(4)).toBe("4 min");
    expect(option.yAxis.name).toBe("till: busy share");
    expect(option.yAxis.axisLabel.formatter(75)).toBe("75%");
    const [first] = (option.series[0]?.data ?? []) as { value: number[] }[];
    expect(first?.value[0]).toBeCloseTo(4.5);
    expect(first?.value[1]).toBeCloseTo(75);
    expect(tip(frontOption(tradeOff), 0)).toEqual([
      "tills 1",
      "till: average wait 4.5 min ± 0.45 min",
      "till: busy share 75% ± 1%",
    ]);
  });
  it("draws the first two objectives, one point each, joined in the front's order (issue 351)", () => {
    const tradeOff = tradeOffOf(frontSummary());
    if (tradeOff === null) throw new Error("the fixture has a trade-off");
    const option = drawn(frontOption(tradeOff));
    expect(option.xAxis.name).toBe("main goal");
    expect(option.yAxis.name).toBe("y_goal");
    expect(option.series[0]?.type).toBe("line");
    expect(option.series[0]?.data).toEqual([
      { value: [3, 0], row: 0 },
      { value: [1.5, 0.5], row: 1 },
      { value: [0, 2], row: 2 },
    ]);
    expect(tip(frontOption(tradeOff), 2)[0]).toBe("Plan 3");
  });
});
