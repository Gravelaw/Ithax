/** The data and options of the Results charts (AKS-138). */
import { init } from "echarts/core";
import { describe, expect, it } from "vitest";
// The parts of ECharts the interface registers, as the chart chunk does (issue 267).
import "../charts/draw";
import {
  frontSummary,
  optionsSummary,
  paretoSummary,
  planSummary,
  searchSummary,
} from "../test/runs";
import {
  type BarGroup,
  barGroups,
  barsOption,
  convergenceOf,
  convergenceOption,
  decisionsOption,
  displayScale,
  dotStrip,
  dotStripOption,
  frontOption,
  overTime,
  overTimeOption,
  replicationMetrics,
  timeseriesMetrics,
  trialPoints,
  trialsOption,
} from "./charts";
import { scenariosOf, searchOf, solutionOf, tradeOffOf } from "./summary";

const colours = {
  series: ["#111111", "#222222", "#333333", "#444444"],
  text: "#555555",
  grid: "#666666",
};

type Series = {
  type: string;
  name?: string;
  data: unknown[];
  renderItem?: (params: unknown, api: unknown) => unknown;
  itemStyle?: { color: string };
};

describe("the bars of a run", () => {
  it("groups utilization and waits by component, per scenario, in display units", () => {
    const groups = barGroups(scenariosOf(optionsSummary()));
    expect(groups.map((group) => [group.family, group.unit, group.components])).toEqual([
      ["utilization", "Busy share (%)", ["cut", "weld"]],
      ["wait.mean", "Average wait (min)", ["cut", "weld"]],
    ]);
    const waits = groups[1];
    expect(waits?.scenarios).toEqual(["default", "faster"]);
    expect(waits?.values[0]?.[1]?.mean).toBeCloseTo(15.69, 2);
    expect(waits?.values[0]?.[1]?.half).toBeCloseTo(2.09, 2);
    expect(barGroups([{ id: "default", metrics: [] }])).toEqual([]);
    const sparse = barGroups([
      { id: "a", metrics: [["s.wait.mean", { mean: null, half_width: null, unit: "s", n: 0 }]] },
      { id: "b", metrics: [["s.wait.mean", { mean: 30, half_width: null, unit: "s", n: 2 }]] },
      { id: "c", metrics: [] },
    ]);
    expect(sparse[0]?.values).toEqual([[null], [{ mean: 30, half: null }], [null]]);
  });

  it("draws one bar per component and scenario, each range at its own bar", () => {
    const [group] = barGroups(scenariosOf(optionsSummary()));
    if (group === undefined) throw new Error("no group");
    const option = barsOption(group, colours);
    const series = option.series as Series[];
    expect(series.map((item) => item.type)).toEqual(["bar", "custom"]);
    expect(option.legend).toBeUndefined();
    expect((option.xAxis as { data: string[] }).data).toEqual([
      "cut (default)",
      "cut (faster)",
      "weld (default)",
      "weld (faster)",
    ]);
    const [bars, ranges] = series;
    expect(
      bars?.data.map((bar) => (bar as { itemStyle: { color: string } }).itemStyle.color),
    ).toEqual(["#111111", "#222222", "#111111", "#222222"]);
    // Each range names its own bar's category, and both bounds as values of the value axis.
    expect(((ranges?.data ?? []) as number[][]).map((range) => range[0])).toEqual([0, 1, 2, 3]);
    expect((ranges as unknown as { encode: unknown }).encode).toEqual({ x: 0, y: [1, 2] });
    const api = {
      value: (dimension: number) => [1, 80, 100][dimension] ?? 0,
      coord: ([x, y]: number[]) => [(x ?? 0) * 100 + 50, 200 - (y ?? 0)],
      size: () => [100, 0],
    };
    const drawn = ranges?.renderItem?.({}, api) as {
      children: { shape: { x1: number; y1: number; y2: number } }[];
    };
    expect(drawn.children[0]?.shape).toEqual({ x1: 150, y1: 120, x2: 150, y2: 100 });
    const single = barsOption(
      { ...group, scenarios: ["default"], values: [group.values[0] ?? []] },
      colours,
    );
    expect((single.xAxis as { data: string[] }).data).toEqual(["cut", "weld"]);
  });

  it("drawn by ECharts, a range above every bar sets the axis, and each sits over its bar", () => {
    const group: BarGroup = {
      family: "wait.mean",
      title: "Average wait",
      unit: "Average wait (min)",
      components: ["a", "b"],
      scenarios: ["one", "two"],
      values: [
        [
          { mean: 10, half: 30 },
          { mean: 5, half: 1 },
        ],
        [{ mean: 8, half: 2 }, null],
      ],
    };
    const box = document.createElement("div");
    const chart = init(box, null, { renderer: "svg", width: 600, height: 300 });
    chart.setOption(barsOption(group, colours));
    const model = chart as unknown as {
      getModel(): {
        getComponent(type: string): { axis: { scale: { getExtent(): number[] } } };
        getSeriesByIndex(index: number): {
          getData(): {
            count(): number;
            getItemLayout(index: number): { x: number; width: number };
          };
        };
      };
    };
    const [, top] = model.getModel().getComponent("yAxis").axis.scale.getExtent();
    expect(top).toBeGreaterThanOrEqual(40);
    const bars = model.getModel().getSeriesByIndex(0).getData();
    const centres = [0, 1, 2].map((index) => {
      const layout = bars.getItemLayout(index);
      return layout.x + layout.width / 2;
    });
    // The ranges' x: a (one), a (two), b (one); the fourth (b, two) has no bar.
    const ranges = (barsOption(group, colours).series as Series[])[1];
    const at = ((ranges?.data ?? []) as number[][]).map((range) =>
      chart.convertToPixel({ xAxisIndex: 0 }, range[0] ?? 0),
    );
    expect(at).toEqual(centres.map((centre) => expect.closeTo(centre, 6)));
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
    expect(share.valueName).toBe("till: busy share (%)");
    expect(share.lines).toEqual([
      { scenario: "default", values: [60, 100] },
      { scenario: "b", values: [null, 0] },
    ]);
    const queue = overTime(rows, "till.queue_length");
    expect(queue.lines).toEqual([{ scenario: "default", values: [2] }]);
    expect(queue.valueName).toBe("till: queue length");
    expect(overTime([], "x").timeSymbol).toBe("s");
    const option = overTimeOption(share, colours);
    expect((option.series as Series[])[1]?.data).toEqual([
      [0, null],
      [2, 0],
    ]);
    expect(overTimeOption(queue, colours).legend).toEqual({ show: false });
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
    const series = trialsOption(search, points, colours).series as Series[];
    expect(series.map((item) => item.name)).toEqual([
      "Meets every limit",
      "Breaks a limit",
      "Best found",
    ]);
    expect(series[2]?.data).toEqual([
      [0, points.best],
      [2, points.best],
    ]);
    const none = trialsOption(search, { ...points, best: null }, colours).series as Series[];
    expect(none).toHaveLength(2);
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
  it("draws a bar per decision with its value", () => {
    const option = decisionsOption(solutionOf(planSummary()), colours);
    const [series] = option.series as (Series & {
      label: { formatter: (item: { value: number }) => string };
    })[];
    expect(series?.data).toEqual([24, 14]);
    expect(series?.label.formatter({ value: 2200 })).toBe("2,200");
    expect((option.yAxis as { data: string[] }).data).toEqual(["chairs", "tables"]);
    // A decision may be negative (a free or negative bound): the axis is not cut at zero.
    const negative = decisionsOption(
      { ...solutionOf(planSummary()), variables: [["x", -3]] },
      colours,
    );
    expect((negative.xAxis as { min?: number }).min).toBeUndefined();
  });
});

describe("frontOption", () => {
  it("draws a search's front in display units, named as Key numbers name them (issue 419)", () => {
    const tradeOff = searchOf(paretoSummary())?.front;
    if (!tradeOff) throw new Error("the fixture has a front");
    const option = frontOption(tradeOff, colours) as {
      xAxis: { name: string };
      yAxis: { name: string };
      series: { data: number[][] }[];
    };
    expect(option.xAxis.name).toBe("till: average wait (min)");
    expect(option.yAxis.name).toBe("till: busy share (%)");
    expect(option.series[0]?.data[0]?.[0]).toBeCloseTo(4.5);
    expect(option.series[0]?.data[0]?.[1]).toBeCloseTo(75);
  });
  it("draws the first two objectives, one point each, joined in the front's order (issue 351)", () => {
    const tradeOff = tradeOffOf(frontSummary());
    if (tradeOff === null) throw new Error("the fixture has a trade-off");
    const option = frontOption(tradeOff, colours) as {
      xAxis: { name: string };
      yAxis: { name: string };
      series: { type: string; data: number[][] }[];
    };
    expect(option.xAxis.name).toBe("main goal");
    expect(option.yAxis.name).toBe("y_goal");
    expect(option.series[0]?.type).toBe("line");
    expect(option.series[0]?.data).toEqual([
      [3, 0],
      [1.5, 0.5],
      [0, 2],
    ]);
  });
});

describe("the repeat runs' dot strip (issue 269)", () => {
  const rows = [
    { scenario: "base", replication: 0, metric: "till.wait.mean", value: 120, unit: "s" },
    { scenario: "base", replication: 1, metric: "till.wait.mean", value: 240, unit: "s" },
    { scenario: "base", replication: 2, metric: "till.wait.mean", value: null, unit: "s" },
    { scenario: "two", replication: 0, metric: "till.wait.mean", value: 60, unit: "s" },
    { scenario: "base", replication: 0, metric: "till.utilization", value: 0.5, unit: "1" },
    { scenario: "base", replication: 0, metric: "exit.count", value: null, unit: "1" },
  ];
  const estimate = (mean: number, half: number | null) => ({
    mean,
    half_width: half,
    unit: "s",
    n: 2,
  });
  const scenarios = [
    {
      id: "base",
      metrics: [["till.wait.mean", estimate(180, 60)]] as [string, ReturnType<typeof estimate>][],
    },
    {
      id: "two",
      metrics: [["till.wait.mean", estimate(60, null)]] as [string, ReturnType<typeof estimate>][],
    },
    { id: "none", metrics: [] },
  ];

  it("lists the metrics with a number, and draws each run in display units", () => {
    expect(replicationMetrics(rows)).toEqual(["till.wait.mean", "till.utilization"]);
    const data = dotStrip(rows, "till.wait.mean", scenarios);
    expect(data.unit).toBe("min");
    expect(data.rows).toEqual([
      { scenario: "base", values: [2, 4], mean: 3, low: 2, high: 4 },
      { scenario: "two", values: [1], mean: 1, low: null, high: null },
    ]);
    const share = dotStrip(rows, "till.utilization", scenarios);
    expect(share.unit).toBe("%");
    expect(share.rows[0]?.values).toEqual([50]);
  });

  it("draws the dots, the likely range and the average of each option, on its own row", () => {
    const colours = { series: ["a", "b", "c", "d"], text: "t", grid: "g" };
    const option = dotStripOption(dotStrip(rows, "till.wait.mean", scenarios), colours);
    const series = option.series as { name: string; data: number[][] }[];
    expect(series.map((item) => item.name)).toEqual([
      "base: repeat runs",
      "base: likely range of the average",
      "base: average",
      "two: repeat runs",
      "two: likely range of the average",
      "two: average",
    ]);
    // Each run's dot sits near its row, never on another's.
    for (const [value, row] of series[0]?.data ?? []) {
      expect([2, 4]).toContain(value);
      expect(Math.abs((row ?? 0) - 0)).toBeLessThan(0.5);
    }
    expect(series[1]?.data).toEqual([
      [2, 0],
      [4, 0],
    ]);
    expect(series[4]?.data).toEqual([]);
    expect(series[5]?.data).toEqual([[1, 1]]);
    // Drawn by ECharts without a complaint.
    const element = document.createElement("div");
    const chart = init(element, null, { renderer: "svg", width: 400, height: 200 });
    chart.setOption(option);
    chart.dispose();
  });

  it("chooses a display unit as the other charts do", () => {
    expect(displayScale("x.wait.mean", "s", [30, 7200])[0]).toBe("h");
    expect(displayScale("x.throughput", "1/s", [1 / 60])[1](1 / 60)).toBeCloseTo(60);
    expect(displayScale("x.throughput", "1/s", [Number.MAX_VALUE])[0]).toBe("per second");
    expect(displayScale("x.count", "1", [3])[1](3)).toBe(3);
  });
});

describe("how the likely range narrows (issue 269)", () => {
  const row = (
    scenario: string,
    k: number,
    n: number,
    mean: number | null,
    half: number | null,
  ) => ({
    scenario,
    metric: "till.wait.mean",
    replications: k,
    n,
    mean,
    half_width: half,
    unit: "s",
  });
  const rows = [
    row("base", 2, 2, 240, 600),
    row("base", 3, 3, 180, 120),
    row("two", 2, 1, 60, null),
    { ...row("base", 2, 2, 1, 1), metric: "other" },
  ];

  it("draws the service's half-widths in display units, one line per option", () => {
    const data = convergenceOf(rows, "till.wait.mean");
    expect(data.unit).toBe("min");
    expect(data.lines).toEqual([
      {
        scenario: "base",
        points: [
          [2, 10, 4, 2],
          [3, 2, 3, 3],
        ],
      },
      { scenario: "two", points: [[2, null, 1, 1]] },
    ]);
    const option = convergenceOption(data, { series: ["a", "b", "c", "d"], text: "t", grid: "g" });
    const series = option.series as { name: string; data: unknown[] }[];
    expect(series.map((item) => item.name)).toEqual(["base", "two"]);
    expect(series[0]?.data).toEqual([
      [2, 10],
      [3, 2],
    ]);
    expect((option.yAxis as { name: string }).name).toBe("Likely range ± (min)");
  });
});
