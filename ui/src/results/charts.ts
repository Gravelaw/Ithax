/**
 * The Results screen's charts (spec 3 "Run monitor, Results and Settings";
 * `docs/design/design-system.md` "Charts"): the data each one draws, worked out from the
 * run's answers, and its ECharts option. Every chart's numbers are also given as a table by
 * the screen ("Show as table"). Nothing here is a solver: averages and unit conversions.
 */

import type { Estimate, TableRow } from "../api/types";
import { nameLines, rowsThatFit } from "../charts/names";
import { type Draw, withUnit } from "../charts/theme";
import { counted } from "../components/counts";
import {
  figures,
  inSize,
  inUnit,
  isShare,
  meanText,
  metricWords,
  ownerWords,
  planNumber,
  type RateUnit,
  timeUnit,
  UNDEFINED,
  unitWords,
  valueText,
} from "./display";
import { frontAxis, frontCell, frontName, pointName } from "./front";
import type { Units } from "./measureUnits";
import { noiseOf, type Scenario, type Search, type Solution, type TradeOff } from "./summary";

// --- bars of a metric family, with their likely ranges ---------------------------------

/** An average and its half-width in the axis' unit, and in words, in the measure's own. */
export interface BarValue {
  mean: number;
  half: number | null;
  text: string;
  range: string;
  /** "14 min to 16 min", or `null` without a range. */
  ends: string | null;
}

export interface BarGroup {
  /** `utilization` or `wait.mean`. */
  family: string;
  title: string;
  /** The table's heading. */
  heading: string;
  /** The axis' unit: `%` or a time unit. */
  symbol: string;
  /** What a value says of its component: "busy", "wait". */
  verb: string;
  components: string[];
  scenarios: string[];
  /** `values[s][c]`: scenario `s`, component `c`; `null` when undefined. */
  values: (BarValue | null)[][];
}

const FAMILIES: readonly { family: string; title: string; verb: string }[] = [
  {
    family: "utilization",
    title: "Busy share by component, with the likely range",
    verb: "busy",
  },
  {
    family: "wait.mean",
    title: "Average wait by component, with the likely range",
    verb: "average wait",
  },
];

/** One group of bars per family the run's metrics hold (`model.*` left out); one bar compares
 * nothing, so it is not drawn (issue 593). */
export function barGroups(scenarios: readonly Scenario[], units: Units): BarGroup[] {
  const groups: BarGroup[] = [];
  for (const { family, title, verb } of FAMILIES) {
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
    if (components.length * scenarios.length < 2) continue;
    const found = (scenario: Scenario, component: string): Estimate | null =>
      scenario.metrics.find(([name]) => name === `${component}${ending}`)?.[1] ?? null;
    const means = scenarios.flatMap((scenario) =>
      components.map((component) => found(scenario, component)?.mean ?? 0),
    );
    const share = family === "utilization";
    // One axis for all the stations; that of one alone is in its measure's own unit.
    const most = Math.max(...means.map(Math.abs));
    const [only] = components;
    const like = components.length === 1 ? units.like(`${only}${ending}`, most) : most;
    const [symbol, size] = share ? ["%", 0.01] : timeUnit(like ?? most);
    groups.push({
      family,
      title,
      heading: share ? "Busy share" : "Average wait",
      symbol,
      verb,
      components: components.map(ownerWords),
      scenarios: scenarios.map((scenario) => scenario.id),
      values: scenarios.map((scenario) =>
        components.map((component) => {
          const estimate = found(scenario, component);
          if (estimate === null || estimate.mean === null) return null;
          const { mean: average, half_width: half, unit } = estimate;
          const mean = inSize(average, size);
          if (mean === null) return null;
          const metric = `${component}${ending}`;
          const end = (value: number) => units.value(metric, value, unit);
          return {
            mean,
            half: half === null ? null : inSize(half, size),
            text: units.mean(metric, estimate),
            range: half === null ? "" : units.range(metric, estimate),
            ends: half === null ? null : `${end(average - half)} to ${end(average + half)}`,
          };
        }),
      ),
    });
  }
  return groups;
}

/** A row of the chart and of its table: a component in a scenario, the scenarios together. */
export interface BarRow {
  component: string;
  scenario: string;
  /** The scenario's place, which is its colour. */
  series: number;
  value: BarValue | null;
}

export function barRows(group: BarGroup): BarRow[] {
  return group.components.flatMap((component, c) =>
    group.scenarios.map((scenario, series) => ({
      component,
      scenario,
      series,
      value: group.values[series]?.[c] ?? null,
    })),
  );
}

/** A row in words: "till: busy 90%, likely 86% to 94%". */
export function barText(group: BarGroup, row: BarRow): string {
  const { component, scenario, value } = row;
  const name = group.scenarios.length > 1 ? `${component} (${scenario})` : component;
  if (value === null) return `${name}: ${UNDEFINED}`;
  const average = `${name}: ${group.verb} ${value.text}`;
  return value.ends === null ? average : `${average}, likely ${value.ends}`;
}

/**
 * A busy share's axis from `low` to `high`: 0 to 100%, and further in the same steps where a
 * range leaves it. 0 always has a tick, and 100 has one unless a range is so wide (few
 * repeat runs) that steps of 100 would crowd the axis: then the steps grow, 200, 500, 1,000.
 */
function shareAxis(low: number, high: number): { min: number; max: number; interval: number } {
  const ends = (step: number) => ({
    min: Math.floor(Math.min(0, low) / step) * step,
    max: Math.ceil(Math.max(100, high) / step) * step,
    interval: step,
  });
  const count = ({ min, max, interval }: ReturnType<typeof ends>) => (max - min) / interval;
  const few = [25, 50].map(ends).find((axis) => count(axis) <= 6);
  if (few !== undefined) return few;
  const hundreds = ends(100);
  if (count(hundreds) <= 8) return hundreds;
  // A sixth of the range, rounded up to 1, 2 or 5 of a power of ten.
  const least = (Math.max(100, high) - Math.min(0, low)) / 6;
  const ten = 10 ** Math.floor(Math.log10(least));
  return ends(ten * ([1, 2, 5].find((times) => times * ten >= least) ?? 10));
}

/**
 * One row per component and scenario: a dot at the average on a bar of its likely range
 * (`docs/design/design-system.md` "Chart theme"), its value at the right. A row is coloured
 * by its scenario and names it too, so colour is never the only cue. The axis holds both
 * ends of every range; a busy share's is the whole 0 to 100% unless a range leaves it.
 */
export function barsOption(group: BarGroup): Draw {
  const rows = barRows(group);
  const several = group.scenarios.length > 1;
  const data = rows.flatMap(({ value, series }, row) => {
    if (value === null) return [];
    const { mean, half } = value;
    return [
      {
        value: [
          row,
          half === null ? null : mean - half,
          mean,
          half === null ? null : mean + half,
          series,
        ],
        row,
      },
    ];
  });
  const ends = data.flatMap((item) => item.value.slice(1, 4).filter((end) => end !== null));
  const range =
    group.symbol === "%"
      ? shareAxis(Math.min(...ends), Math.max(...ends))
      : ends.every((end) => end >= 0)
        ? { min: 0 }
        : {};
  return (theme) =>
    theme.chart({
      tip: (row) => {
        const found = rows[row];
        return found === undefined ? null : { lines: [{ text: barText(group, found) }] };
      },
      xAxis: theme.values({ unit: group.symbol, ...range }),
      yAxis: theme.rows(
        rows.map(({ component, scenario, value }) => ({
          name: component,
          ...(several ? { option: scenario } : {}),
          value: value === null ? UNDEFINED : value.text,
        })),
      ),
      series: [theme.ranges(group.title, data)],
    });
}

// --- the average of the repeat runs over time --------------------------------------------

export interface OverTime {
  metric: string;
  /** The values' unit: `%`, or none. */
  unit: string;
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
    unit: share ? "%" : "",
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

/** A line per scenario, named at its end when there are several. */
export function overTimeOption(data: OverTime): Draw {
  const several = data.lines.length > 1;
  return (theme) =>
    theme.chart({
      tip: (row) => ({
        title: withUnit(figures(data.times[row] ?? 0, 4), data.timeSymbol),
        lines: data.lines.map((line, series) => {
          const value = line.values[row] ?? null;
          const text = value === null ? UNDEFINED : withUnit(figures(value), data.unit);
          return { text: `${line.scenario}: ${text}`, series };
        }),
      }),
      xAxis: theme.along({
        unit: data.timeSymbol,
        min: 0,
        max: data.times.at(-1) ?? 1,
        endInside: several,
      }),
      yAxis: theme.up({ unit: data.unit }),
      // Room for the names, and for the last tick's label.
      right: several ? nameRoom(data.lines.map((line) => line.scenario)) : 24,
      series: data.lines.map((line, index) =>
        theme.line(
          index,
          line.scenario,
          line.values.map((value, row) => ({ value: [data.times[row] ?? 0, value], row })),
          several,
        ),
      ),
    });
}

/** The space right of the lines for their names, in pixels at 100% text. */
export function nameRoom(names: readonly string[]): number {
  const longest = Math.max(
    ...names.flatMap((name) =>
      nameLines(name, 20)
        .split("\n")
        .map((line) => line.length),
    ),
  );
  return longest * 7 + 32;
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
  const { symbol, shown } = scaleOf(
    search.metric,
    unit,
    search.after === null ? means : [...means, search.after],
    search.rate,
    search.like,
  );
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

/** An axis' unit, and a value in SI units on it. */
export interface Scale {
  symbol: string;
  shown: (value: number) => number;
}

/** The scale that a measure's `values` are drawn on: a time in the unit that `like` picks, or the
 * largest they reach, a rate per hour or per day, unless a value then is not a finite number (review of pull request 165). */
export function scaleOf(
  metric: string,
  unit: string,
  values: readonly number[],
  rate: RateUnit,
  like?: number,
): Scale {
  if (unit === "s") {
    const largest = values.reduce((most, value) => Math.max(most, Math.abs(value)), 0);
    const [symbol] = timeUnit(like ?? largest);
    return { symbol, shown: (value) => inUnit(value, symbol) ?? value };
  }
  if (unit === "1/s") {
    return values.every((value) => inUnit(value, rate) !== null)
      ? { symbol: unitWords(rate), shown: (value) => inUnit(value, rate) ?? value }
      : { symbol: "per second", shown: (value) => value };
  }
  if (isShare(metric, unit)) return { symbol: "%", shown: (value) => value / 0.01 };
  return { symbol: "", shown: (value) => value };
}

/** The units short enough for every tick; another is said once, in the axis's name. */
const TICK_UNITS = ["%", "s", "min", "h", "d", ""];

/** An axis' name and the unit of its ticks. */
export function axisWords(words: string, symbol: string): { name?: string; unit: string } {
  if (!TICK_UNITS.includes(symbol))
    return { name: words === "" ? symbol : `${words} (${symbol})`, unit: "" };
  return { ...(words === "" ? {} : { name: words }), unit: symbol };
}

export function trialsOption(search: Search, points: TrialPoints): Draw {
  const words = metricWords(search.metric);
  const item = (point: [number, number]) => ({ value: point, row: point[0] });
  const [meets, breaks] = ["Meets every limit", "Breaks a limit"];
  const { best } = points;
  const unit = search.trials.find((trial) => trial.objective)?.objective?.unit ?? "1";
  return (theme) =>
    theme.chart({
      // A row of the trials table is its trial's number, whatever the table's order.
      tip: (row) => {
        const trial = search.trials.find(({ index }) => index === row);
        if (!trial?.objective) return null;
        const { mean, unit, half_width } = trial.objective;
        const shown = meanText(search.metric, mean, unit, half_width, search.like, search.rate);
        const limits = trial.feasible ? "meets every limit" : "breaks a limit";
        return {
          title: `Trial ${row}${trial.best ? " (best)" : ""}`,
          lines: [{ text: `${words} ${shown}` }, { text: limits }],
        };
      },
      legend: theme.legend([
        ...(points.feasible.length > 0 ? [meets] : []),
        ...(points.infeasible.length > 0 ? [breaks] : []),
      ]),
      xAxis: theme.along({ name: "Trial, in the order tried", whole: true, min: 0 }),
      yAxis: theme.up(axisWords(words, points.unit)),
      series: [
        theme.dots(0, meets, points.feasible.map(item)),
        theme.dots(0, breaks, points.infeasible.map(item), true),
        ...(best === null
          ? []
          : [
              theme.reference(
                "Best found",
                [
                  [0, best],
                  [Math.max(points.count - 1, 1), best],
                ],
                `Best found: ${valueText(search.metric, search.after, unit, search.like, search.rate)}`,
              ),
            ]),
      ],
    });
}

// --- an optimization: the decisions -------------------------------------------------------

/** The tallest the decisions' chart gets, in rem: it is seen whole at 800 px high. */
const DECISIONS_REM = 32;

export interface DrawnDecisions {
  /** The decisions drawn, by their place in `Solution.variables`, in the model's order. */
  rows: number[];
  /** How many not at 0 are left out: none is larger than any drawn. */
  left: number;
  /** Whether one of them reads the same size as the smallest drawn. */
  tied: boolean;
  /** How many are at 0, which have no bar to draw. */
  zero: number;
}

/** The decisions with a bar: of those not at 0, the largest by size, as many as fit (issue 693). */
export function drawnDecisions(solution: Solution): DrawnDecisions {
  const { variables } = solution;
  const noise = noiseOf(solution).decisions;
  const size = (row: number) => Math.abs(variables[row]?.[1] ?? 0);
  const used = variables.flatMap(([, value], row) => (Math.abs(value) > noise ? [row] : []));
  const largest = [...used].sort((a, b) => size(b) - size(a) || a - b);
  const names = largest.map((row) => variables[row]?.[0] ?? "");
  const fit = rowsThatFit(names, DECISIONS_REM);
  const rows = largest.slice(0, fit).sort((a, b) => a - b);
  const [last, next] = [largest[fit - 1], largest[fit]];
  const tied =
    last !== undefined && next !== undefined && planNumber(size(last)) === planNumber(size(next));
  return {
    rows,
    left: used.length - rows.length,
    tied,
    zero: variables.length - used.length,
  };
}

/** What the chart leaves out, in words; `null` when it draws every decision. */
export function leftOutText({ rows, left, tied, zero }: DrawnDecisions): string | null {
  const zeros = zero > 0 ? [`${counted(zero)} at 0`] : [];
  if (left > 0) {
    // Of equal ones only some are drawn, so those left out are not all smaller.
    const [drawn, rest] = tied
      ? [`${counted(rows.length)} of the`, "no larger"]
      : [`the ${counted(rows.length)}`, "smaller"];
    const out = [`${counted(left)} ${rest}`, ...zeros].join(" and ");
    return `Drawn: ${drawn} largest decisions. Left out: ${out}.`;
  }
  return zero === 0 ? null : `Drawn: every decision not at 0. Left out: ${zeros.join("")}.`;
}

/** A bar for each decision of `rows`; a mark's row is its decision's place in the plan. */
export function decisionsOption(solution: Solution, { rows }: DrawnDecisions): Draw {
  const shown = rows.flatMap((row) => {
    const found = solution.variables[row];
    return found === undefined ? [] : [{ row, name: found[0], value: found[1] }];
  });
  const said = shown.map(({ name, value }) => ({ name, value: planNumber(value) }));
  return (theme) =>
    theme.chart({
      tip: (row) => {
        const found = said[rows.indexOf(row)];
        return found === undefined ? null : { lines: [{ text: `${found.name}: ${found.value}` }] };
      },
      // Not cut at zero: a decision may be negative (a free or a negative bound, spec 2).
      xAxis: theme.values(),
      yAxis: theme.rows(said),
      series: [
        theme.bars(
          0,
          "Decisions",
          shown.map(({ value, row }) => ({ value, row })),
        ),
      ],
    });
}

// --- an optimization with several objectives: the trade-off front (issue 351) -----------------

/** The front over the first two objectives, its points joined in the front's order. */
export function frontOption(tradeOff: TradeOff): Draw {
  const [first, second] = [frontAxis(tradeOff, 0), frontAxis(tradeOff, 1)];
  const points = tradeOff.points.map((point, row) => ({
    value: [first.shown(point.values[0] ?? 0), second.shown(point.values[1] ?? 0)],
    row,
  }));
  return (theme) =>
    theme.chart({
      tip: (row) => {
        const point = tradeOff.points[row];
        if (point === undefined) return null;
        const lines = tradeOff.objectives.map((_, column) => ({
          text: `${frontName(tradeOff, column)} ${frontCell(tradeOff, point, column)}`,
        }));
        return { title: pointName(tradeOff, row), lines };
      },
      xAxis: theme.along({ name: first.name, unit: first.unit, scale: true }),
      yAxis: theme.up({ name: second.name, unit: second.unit, scale: true }),
      right: 24,
      series: [theme.joined(0, "Trade-off front", points)],
    });
}
