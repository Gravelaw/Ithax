/**
 * The Results screen's charts (spec 3 "Run monitor, Results and Settings";
 * `docs/design/design-system.md` "Charts"): the data each one draws, worked out from the
 * run's answers, and its ECharts option. Every chart's numbers are also given as a table by
 * the screen ("Show as table"). Nothing here is a solver: averages and unit conversions.
 */

import type { Estimate, TableRow } from "../api/types";
import type { SeriesColours } from "../charts/Chart";
import { figures, inSize, inUnit, isShare, metricWords, timeUnit } from "./display";
import { frontAxis } from "./front";
import type { Scenario, Search, Solution, TradeOff } from "./summary";

/** Marker shapes, one per series, so no series is told apart by colour alone. */
export const SHAPES = ["circle", "rect", "triangle", "diamond"] as const;

function colour(colours: SeriesColours, index: number): string {
  return colours.series[index % colours.series.length] ?? colours.text;
}

function axis(colours: SeriesColours, name: string): Record<string, unknown> {
  return {
    name,
    nameLocation: "middle",
    nameGap: 32,
    nameTextStyle: { color: colours.text },
    axisLabel: { color: colours.text },
    axisLine: { lineStyle: { color: colours.grid } },
    splitLine: { lineStyle: { color: colours.grid, opacity: 0.3 } },
  };
}

// --- bars of a metric family, with their likely ranges ---------------------------------

export interface BarGroup {
  /** `utilization` or `wait.mean`. */
  family: string;
  title: string;
  /** The axis name, with the display unit. */
  unit: string;
  components: string[];
  scenarios: string[];
  /** `values[s][c]`: scenario `s`, component `c`, in display units; `null` when undefined. */
  values: ({ mean: number; half: number | null } | null)[][];
}

const FAMILIES: readonly { family: string; title: string }[] = [
  { family: "utilization", title: "Busy share by component, with the likely range" },
  { family: "wait.mean", title: "Average wait by component, with the likely range" },
];

/** One group of bars per family the run's metrics hold (`model.*` left out). */
export function barGroups(scenarios: readonly Scenario[]): BarGroup[] {
  const groups: BarGroup[] = [];
  for (const { family, title } of FAMILIES) {
    const ending = `.${family}`;
    const components: string[] = [];
    for (const scenario of scenarios) {
      for (const [name] of scenario.metrics) {
        const component = name.slice(0, -ending.length);
        if (name.endsWith(ending) && component !== "model" && !components.includes(component)) {
          components.push(component);
        }
      }
    }
    if (components.length === 0) continue;
    const found = (scenario: Scenario, component: string): Estimate | null =>
      scenario.metrics.find(([name]) => name === `${component}${ending}`)?.[1] ?? null;
    const means = scenarios.flatMap((scenario) =>
      components.map((component) => found(scenario, component)?.mean ?? 0),
    );
    const share = family === "utilization";
    const [symbol, size] = share ? ["%", 0.01] : timeUnit(Math.max(...means.map(Math.abs)));
    groups.push({
      family,
      title,
      unit: share ? "Busy share (%)" : `Average wait (${symbol})`,
      components,
      scenarios: scenarios.map((scenario) => scenario.id),
      values: scenarios.map((scenario) =>
        components.map((component) => {
          const estimate = found(scenario, component);
          const mean =
            estimate?.mean === null || estimate === null ? null : inSize(estimate.mean, size);
          if (estimate === null || mean === null) return null;
          return {
            mean,
            half: estimate.half_width === null ? null : inSize(estimate.half_width, size),
          };
        }),
      ),
    });
  }
  return groups;
}

/** One bar's category: the component, and its scenario when there are several. */
export function barLabel(group: BarGroup, component: string, scenario: string): string {
  return group.scenarios.length > 1 ? `${component} (${scenario})` : component;
}

/**
 * One bar per component and scenario on one category axis, with its likely range drawn
 * at the bar's own category (review of PR #48: no offset is computed, so nothing depends
 * on how ECharts lays out grouped bars, and there is no legend whose hiding could move
 * them). The range series names both bounds as values of the value axis (`encode`), so
 * the axis always reaches the upper end of every range. Bars are coloured by scenario,
 * and the category label names the scenario too, so colour is never the only cue.
 */
export function barsOption(group: BarGroup, colours: SeriesColours): Record<string, unknown> {
  const categories: string[] = [];
  const bars: Record<string, unknown>[] = [];
  const ranges: [number, number, number][] = [];
  group.components.forEach((component, c) => {
    group.scenarios.forEach((scenario, s) => {
      const value = group.values[s]?.[c] ?? null;
      const at = categories.length;
      categories.push(barLabel(group, component, scenario));
      bars.push({ value: value?.mean ?? null, itemStyle: { color: colour(colours, s) } });
      if (value !== null && value.half !== null) {
        ranges.push([at, value.mean - value.half, value.mean + value.half]);
      }
    });
  });
  const style = { stroke: colours.text, lineWidth: 1.5 };
  return {
    animation: false,
    grid: { left: 64, right: 16, top: 16, bottom: 64 },
    xAxis: {
      type: "category",
      data: categories,
      ...axis(colours, "Component"),
      nameGap: 48,
      axisLabel: { color: colours.text, interval: 0, rotate: group.scenarios.length > 1 ? 20 : 0 },
    },
    yAxis: { type: "value", min: 0, ...axis(colours, group.unit), nameGap: 48 },
    series: [
      { name: group.title, type: "bar", barCategoryGap: "40%", data: bars },
      {
        name: "Likely range",
        type: "custom",
        silent: true,
        encode: { x: 0, y: [1, 2] },
        data: ranges,
        // A vertical line with caps at the bar's own category.
        renderItem: (
          _params: unknown,
          api: {
            value(dimension: number): number;
            coord(point: number[]): number[];
            size(span: number[]): number[];
          },
        ) => {
          const category = api.value(0);
          const [x = 0, low = 0] = api.coord([category, api.value(1)]);
          const [, high = 0] = api.coord([category, api.value(2)]);
          const cap = Math.min(6, (api.size([1, 0])[0] ?? 0) / 8);
          return {
            type: "group",
            children: [
              { type: "line", shape: { x1: x, y1: low, x2: x, y2: high }, style },
              { type: "line", shape: { x1: x - cap, y1: low, x2: x + cap, y2: low }, style },
              { type: "line", shape: { x1: x - cap, y1: high, x2: x + cap, y2: high }, style },
            ],
          };
        },
        z: 3,
      },
    ],
  };
}

// --- the average of the repeat runs over time --------------------------------------------

export interface OverTime {
  metric: string;
  /** The axis name, with the display unit. */
  valueName: string;
  timeSymbol: string;
  times: number[];
  /** One line per scenario: the value at each time, in display units. */
  lines: { scenario: string; values: (number | null)[] }[];
}

/** The metrics of a `timeseries` table, in its order. */
export function timeseriesMetrics(rows: readonly TableRow[]): string[] {
  const found: string[] = [];
  for (const row of rows) {
    if (typeof row.metric === "string" && !found.includes(row.metric)) found.push(row.metric);
  }
  return found;
}

/**
 * The average over the repeat runs of `metric` at each sample time, per scenario: the
 * rows of the `timeseries` table (spec 1) are summed and counted, never solved.
 */
export function overTime(rows: readonly TableRow[], metric: string): OverTime {
  const sums = new Map<string, Map<number, { sum: number; count: number }>>();
  const times = new Set<number>();
  for (const row of rows) {
    if (row.metric !== metric || typeof row.scenario !== "string") continue;
    if (typeof row.time_s !== "number" || typeof row.value !== "number") continue;
    const scenario = sums.get(row.scenario) ?? new Map();
    sums.set(row.scenario, scenario);
    const point = scenario.get(row.time_s) ?? { sum: 0, count: 0 };
    point.sum += row.value;
    point.count += 1;
    scenario.set(row.time_s, point);
    times.add(row.time_s);
  }
  const sorted = [...times].sort((a, b) => a - b);
  const [timeSymbol, size] = timeUnit(sorted.at(-1) ?? 0);
  const share = isShare(metric, "1");
  return {
    metric,
    valueName: share ? `${metricWords(metric)} (%)` : metricWords(metric),
    timeSymbol,
    times: sorted.map((time) => inSize(time, size) ?? time),
    lines: [...sums.entries()].map(([scenario, points]) => ({
      scenario,
      values: sorted.map((time) => {
        const point = points.get(time);
        return point === undefined ? null : (point.sum / point.count) * (share ? 100 : 1);
      }),
    })),
  };
}

export function overTimeOption(data: OverTime, colours: SeriesColours): Record<string, unknown> {
  return {
    animation: false,
    grid: { left: 64, right: 16, top: data.lines.length > 1 ? 36 : 16, bottom: 48 },
    legend:
      data.lines.length > 1 ? { top: 0, textStyle: { color: colours.text } } : { show: false },
    xAxis: { type: "value", min: 0, ...axis(colours, `Time (${data.timeSymbol})`) },
    yAxis: { type: "value", ...axis(colours, data.valueName), nameGap: 48 },
    series: data.lines.map((line, index) => ({
      name: line.scenario,
      type: "line",
      showSymbol: false,
      symbol: SHAPES[index % SHAPES.length],
      lineStyle: { color: colour(colours, index), width: 2 },
      itemStyle: { color: colour(colours, index) },
      data: line.values.map((value, at) => [data.times[at], value]),
    })),
  };
}

/**
 * The unit a chart draws `values` of `metric` (SI `unit`) in, and the conversion: a time in
 * the largest unit they reach, a rate per hour unless a value per hour is not a finite
 * number (review of pull request 165), a share as a percentage, else as they are.
 */
export function displayScale(
  metric: string,
  unit: string,
  values: readonly number[],
): readonly [string, (value: number) => number] {
  if (unit === "s") {
    const [symbol] = timeUnit(Math.max(0, ...values.map(Math.abs)));
    return [symbol, (value) => inUnit(value, symbol) ?? value];
  }
  if (unit === "1/s") {
    return values.every((value) => inUnit(value, "1/h") !== null)
      ? ["per hour", (value) => inUnit(value, "1/h") ?? value]
      : ["per second", (value) => value];
  }
  return isShare(metric, unit) ? ["%", (value) => value / 0.01] : ["", (value) => value];
}

// --- the repeat runs: one dot per run, with the average and its likely range -------------

export interface DotStrip {
  metric: string;
  /** The display unit's symbol; empty for a plain number. */
  unit: string;
  rows: {
    scenario: string;
    /** Each repeat run's value, in display units, in the table's order. */
    values: number[];
    mean: number | null;
    low: number | null;
    high: number | null;
  }[];
}

/** The metrics of a `replications` table that have at least one number, in its order. */
export function replicationMetrics(rows: readonly TableRow[]): string[] {
  const found: string[] = [];
  for (const row of rows) {
    if (typeof row.metric !== "string" || typeof row.value !== "number") continue;
    if (!found.includes(row.metric)) found.push(row.metric);
  }
  return found;
}

/**
 * Every repeat run's value of `metric`, per scenario, with the average and its likely range
 * from the summary (issue 269; `docs/research/spec-3-results-visualization.md`, the
 * replication dot strip). A run with no value (`null`) has no dot.
 */
export function dotStrip(
  rows: readonly TableRow[],
  metric: string,
  scenarios: readonly Scenario[],
): DotStrip {
  const values = new Map<string, number[]>();
  let unit = "1";
  for (const row of rows) {
    if (row.metric !== metric || typeof row.scenario !== "string") continue;
    if (typeof row.value !== "number") continue;
    if (typeof row.unit === "string") unit = row.unit;
    values.set(row.scenario, [...(values.get(row.scenario) ?? []), row.value]);
  }
  const estimates = scenarios.map((scenario) => ({
    scenario: scenario.id,
    estimate: scenario.metrics.find(([name]) => name === metric)?.[1] ?? null,
  }));
  const all = [...values.values()].flat();
  const [symbol, shown] = displayScale(metric, unit, all);
  const ids = [...new Set([...estimates.map((item) => item.scenario), ...values.keys()])];
  return {
    metric,
    unit: symbol,
    rows: ids
      .filter((id) => values.has(id))
      .map((id) => {
        const estimate = estimates.find((item) => item.scenario === id)?.estimate ?? null;
        const mean = estimate?.mean ?? null;
        const half = estimate?.half_width ?? null;
        return {
          scenario: id,
          values: (values.get(id) ?? []).map(shown),
          mean: mean === null ? null : shown(mean),
          low: mean === null || half === null ? null : shown(mean - half),
          high: mean === null || half === null ? null : shown(mean + half),
        };
      }),
  };
}

/** A dot's offset from its row's line, the same for the same run, so dots do not hide. */
function jitter(index: number): number {
  return (((index * 0.618034) % 1) - 0.5) * 0.5;
}

export function dotStripOption(data: DotStrip, colours: SeriesColours): Record<string, unknown> {
  const names = data.rows.map((row) => row.scenario);
  const name =
    data.unit === "" ? metricWords(data.metric) : `${metricWords(data.metric)} (${data.unit})`;
  return {
    animation: false,
    grid: { left: 96, right: 16, top: 16, bottom: 48 },
    legend: { show: false },
    xAxis: { type: "value", scale: true, ...axis(colours, name) },
    yAxis: {
      type: "value",
      min: -0.5,
      max: names.length - 0.5,
      interval: 1,
      inverse: true,
      ...axis(colours, ""),
      axisLabel: { color: colours.text, formatter: (value: number) => names[value] ?? "" },
      splitLine: { show: false },
    },
    series: data.rows.flatMap((row, index) => [
      {
        name: `${row.scenario}: repeat runs`,
        type: "scatter",
        symbol: SHAPES[index % SHAPES.length],
        symbolSize: 7,
        itemStyle: { color: colour(colours, index), opacity: 0.6 },
        data: row.values.map((value, at) => [value, index + jitter(at)]),
      },
      {
        name: `${row.scenario}: likely range of the average`,
        type: "line",
        symbol: "none",
        lineStyle: { color: colours.text, width: 3 },
        data:
          row.low === null || row.high === null
            ? []
            : [
                [row.low, index],
                [row.high, index],
              ],
      },
      {
        name: `${row.scenario}: average`,
        type: "scatter",
        symbol: "rect",
        symbolSize: [3, 18],
        itemStyle: { color: colours.text },
        data: row.mean === null ? [] : [[row.mean, index]],
      },
    ]),
  };
}

// --- the likely range against the number of repeat runs (issue 269) --------------------

export interface Convergence {
  metric: string;
  unit: string;
  lines: {
    scenario: string;
    /** [repeat runs, half-width in display units or null, average or null, values kept]. */
    points: [number, number | null, number | null, number][];
  }[];
}

/**
 * The likely range (half-width) of `metric` after each number of repeat runs, per scenario,
 * in display units, from the service's `convergence` table (judge decision on issue 548);
 * nothing is computed here but the unit.
 */
export function convergenceOf(rows: readonly TableRow[], metric: string): Convergence {
  const mine = rows.filter((row) => row.metric === metric && typeof row.scenario === "string");
  const unit = mine.find((row) => typeof row.unit === "string")?.unit;
  const numbers = (key: string) =>
    mine.flatMap((row) => (typeof row[key] === "number" ? [row[key] as number] : []));
  const [symbol, shown] = displayScale(metric, typeof unit === "string" ? unit : "1", [
    ...numbers("mean"),
    ...numbers("half_width"),
  ]);
  const lines = new Map<string, Convergence["lines"][number]>();
  for (const row of mine) {
    const scenario = row.scenario as string;
    const line = lines.get(scenario) ?? { scenario, points: [] };
    lines.set(scenario, line);
    if (typeof row.replications !== "number") continue;
    const half = typeof row.half_width === "number" ? shown(row.half_width) : null;
    const mean = typeof row.mean === "number" ? shown(row.mean) : null;
    line.points.push([row.replications, half, mean, typeof row.n === "number" ? row.n : 0]);
  }
  return { metric, unit: symbol, lines: [...lines.values()] };
}

export function convergenceOption(
  data: Convergence,
  colours: SeriesColours,
): Record<string, unknown> {
  const name = data.unit === "" ? "Likely range ±" : `Likely range ± (${data.unit})`;
  return {
    animation: false,
    grid: { left: 64, right: 16, top: data.lines.length > 1 ? 36 : 16, bottom: 48 },
    legend:
      data.lines.length > 1 ? { top: 0, textStyle: { color: colours.text } } : { show: false },
    xAxis: { type: "value", min: 2, ...axis(colours, "Repeat runs") },
    yAxis: { type: "value", min: 0, ...axis(colours, name), nameGap: 48 },
    series: data.lines.map((line, index) => ({
      name: line.scenario,
      type: "line",
      symbol: SHAPES[index % SHAPES.length],
      showSymbol: line.points.length <= 40,
      lineStyle: { color: colour(colours, index), width: 2 },
      itemStyle: { color: colour(colours, index) },
      data: line.points.map(([k, half]) => [k, half]),
    })),
  };
}

// --- a search: every trial, and the best found -------------------------------------------

export interface TrialPoints {
  unit: string;
  feasible: [number, number][];
  infeasible: [number, number][];
  best: number | null;
  count: number;
}

/** The trials' objective averages in display units, and the best found's. */
export function trialPoints(search: Search): TrialPoints {
  const units = search.trials.flatMap((trial) => (trial.objective ? [trial.objective.unit] : []));
  const unit = units[0] ?? "1";
  const means = search.trials.flatMap((trial) =>
    trial.objective?.mean === null || trial.objective === null ? [] : [trial.objective.mean],
  );
  const [symbol, shown] = displayScale(search.metric, unit, [...means, search.after ?? 0]);
  const point = (index: number, mean: number): [number, number] => [index, shown(mean)];
  return {
    unit: symbol,
    feasible: search.trials.flatMap((trial) =>
      trial.feasible && trial.objective?.mean != null
        ? [point(trial.index, trial.objective.mean)]
        : [],
    ),
    infeasible: search.trials.flatMap((trial) =>
      !trial.feasible && trial.objective?.mean != null
        ? [point(trial.index, trial.objective.mean)]
        : [],
    ),
    best: search.after === null ? null : shown(search.after),
    count: search.trials.length,
  };
}

export function trialsOption(
  search: Search,
  points: TrialPoints,
  colours: SeriesColours,
): Record<string, unknown> {
  const words = metricWords(search.metric);
  const name = points.unit === "" ? words : `${words} (${points.unit})`;
  const series: Record<string, unknown>[] = [
    {
      name: "Meets every limit",
      type: "scatter",
      symbol: "circle",
      symbolSize: 9,
      itemStyle: { color: colour(colours, 0) },
      data: points.feasible,
    },
    {
      name: "Breaks a limit",
      type: "scatter",
      symbol: "emptyCircle",
      symbolSize: 9,
      itemStyle: { color: colour(colours, 0), borderColor: colour(colours, 0) },
      data: points.infeasible,
    },
  ];
  if (points.best !== null) {
    series.push({
      name: "Best found",
      type: "line",
      symbol: "none",
      lineStyle: { color: colour(colours, 1), type: "dashed", width: 2 },
      itemStyle: { color: colour(colours, 1) },
      data: [
        [0, points.best],
        [Math.max(points.count - 1, 1), points.best],
      ],
    });
  }
  return {
    animation: false,
    grid: { left: 64, right: 16, top: 36, bottom: 48 },
    legend: { top: 0, textStyle: { color: colours.text } },
    xAxis: { type: "value", min: 0, minInterval: 1, ...axis(colours, "Trial, in the order tried") },
    yAxis: { type: "value", ...axis(colours, name), nameGap: 48 },
    series,
  };
}

// --- an optimization: the decisions -------------------------------------------------------

export function decisionsOption(
  solution: Solution,
  colours: SeriesColours,
): Record<string, unknown> {
  return {
    animation: false,
    grid: { left: 96, right: 48, top: 16, bottom: 40 },
    // Not cut at zero: a decision may be negative (a free or a negative bound, spec 2).
    xAxis: { type: "value", ...axis(colours, "Value") },
    yAxis: {
      type: "category",
      inverse: true,
      data: solution.variables.map(([name]) => name),
      ...axis(colours, ""),
    },
    series: [
      {
        name: "Decisions",
        type: "bar",
        itemStyle: { color: colour(colours, 0) },
        label: {
          show: true,
          position: "right",
          color: colours.text,
          formatter: (item: { value: number }) => figures(item.value, 4),
        },
        data: solution.variables.map(([, value]) => value),
      },
    ],
  };
}

// --- an optimization with several objectives: the trade-off front (issue 351) -----------------

/** The front over the first two objectives, its points joined in the front's order. */
export function frontOption(tradeOff: TradeOff, colours: SeriesColours): Record<string, unknown> {
  const [first, second] = [frontAxis(tradeOff, 0), frontAxis(tradeOff, 1)];
  return {
    animation: false,
    grid: { left: 64, right: 16, top: 16, bottom: 48 },
    xAxis: { type: "value", scale: true, ...axis(colours, first.name) },
    yAxis: { type: "value", scale: true, ...axis(colours, second.name), nameGap: 48 },
    series: [
      {
        name: "Trade-off front",
        type: "line",
        symbol: SHAPES[0],
        symbolSize: 9,
        lineStyle: { color: colour(colours, 0), width: 2 },
        itemStyle: { color: colour(colours, 0) },
        data: tradeOff.points.map((point) => [
          first.shown(point.values[0] ?? 0),
          second.shown(point.values[1] ?? 0),
        ]),
      },
    ],
  };
}
