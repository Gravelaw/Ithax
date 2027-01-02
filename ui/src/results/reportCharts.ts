/**
 * The charts of the PDF report (issue 270): those of Results that a reader of paper needs, the one
 * that answers most first. Each is drawn as it is on the screen, but no taller than a page.
 */
import type { Summary, TableRow } from "../api/types";
import { rowsHeight, rowsThatFit } from "../charts/names";
import type { Draw } from "../charts/theme";
import { counted, plural } from "../components/counts";
import {
  type BarGroup,
  barGroups,
  barsOption,
  decisionsOption,
  drawnDecisions,
  frontOption,
  leftOutText,
  overTime,
  overTimeOption,
  trialPoints,
  trialsOption,
} from "./charts";
import { isOfItemType, metricWords } from "./display";
import { type Units, unitsOf } from "./measureUnits";
import { KEY_MEASURES } from "./report";
import { FIRST_PAGE_OPTIONS } from "./reportInputs";
import { MAP_NOTE, routePlanOf, routesOption } from "./routes";
import { stripOf, stripOption } from "./runCharts";
import { MOST_STATES, type State, statesCaption, statesOverTime, statesTitle } from "./states";
import {
  isPlan,
  isSimulation,
  rateUnitOf,
  type Scenario,
  scenariosOf,
  searchesOf,
  solutionOf,
  tradeOffOf,
} from "./summary";

export interface ReportChart {
  title: string;
  /** What the marks mean, or what is left out. */
  note: string | null;
  draw: Draw;
  /** Its height, in rem of 16 px. */
  rem: number;
}

/** The height of a chart that is not one of rows, and the tallest one of rows. */
const FLAT = 18;
const TALLEST = 40;

/** The measures that say most of a simulation, three at most: of each kind that a headline names
 * the largest in any option, as the longest wait is the one to look at; else the first. An item
 * type's measure is a part of its block's (issue 1164). */
export function mainMeasures(summary: Summary): string[] {
  const metrics = scenariosOf(summary).flatMap((option) => option.metrics);
  const chosen = KEY_MEASURES.flatMap((end) => {
    const alike = metrics.filter(
      ([name, { mean }]) => name.endsWith(end) && !isOfItemType(name) && mean !== null,
    );
    return alike.sort(([, a], [, b]) => (b.mean ?? 0) - (a.mean ?? 0)).slice(0, 1);
  });
  const names = new Set((chosen.length > 0 ? chosen : metrics).map(([name]) => name));
  return [...names].slice(0, 3);
}

/** The charts of a run, its answer's first; `repeats` are the rows of its `replications`. */
export function reportCharts(summary: Summary, repeats: readonly TableRow[] | null): ReportChart[] {
  if (isPlan(summary)) return planCharts(summary);
  if (!isSimulation(summary)) return routesChart(summary);
  const units = unitsOf(summary);
  const scenarios = scenariosOf(summary);
  const searches = searchesOf(summary).flatMap(({ scenario, search }): ReportChart[] => {
    const where = scenario === null ? "" : ` in option ${scenario}`;
    if (search.trials.length === 0) return [];
    if (search.front !== null) {
      if (search.front.objectives.length < 2 || search.front.points.length === 0) return [];
      const draw = frontOption(search.front);
      return [{ title: `The trade-off front${where}`, note: null, draw, rem: FLAT }];
    }
    const draw = trialsOption(search, trialPoints(search));
    return [{ title: `The trials of the search${where}`, note: null, draw, rem: FLAT }];
  });
  const bars = barGroups(scenarios, units).map((group) => barsChart(group));
  return [...searches, ...bars, ...stripChart(summary, repeats, units)];
}

function routesChart(summary: Summary): ReportChart[] {
  const plan = routePlanOf(summary);
  const draw = plan === null ? null : routesOption(plan);
  return draw === null
    ? []
    : [{ title: "The routes on the ground", note: MAP_NOTE, draw, rem: 28 }];
}

/** `metric` over time, averaged over the repeat runs: the chart of a run with no other. */
export function timeChart(rows: readonly TableRow[], metric: string): ReportChart {
  return {
    title: `Over time: ${metricWords(metric)}`,
    note: null,
    draw: overTimeOption(overTime(rows, metric)),
    rem: FLAT,
  };
}

/** Where a reader of the report finds each value over time: the report has no chart of each. */
const ON_PAGE = '"Over time" on the Results page';

/** The states of a model that runs in steps, a chart for each of the first options. */
export function statesCharts(
  rows: readonly TableRow[],
  states: readonly State[],
  points: number,
  options: readonly Scenario[],
): ReportChart[] {
  const drawn = states.slice(0, MOST_STATES);
  const charts = options.slice(0, FIRST_PAGE_OPTIONS).flatMap(({ id }): ReportChart[] => {
    const data = statesOverTime(rows, drawn, id);
    if (data.lines.length === 0) return [];
    const title = `${statesTitle(drawn)}${options.length > 1 ? `, option ${id}` : ""}`;
    const note = statesCaption(data, points, states, ON_PAGE);
    return [{ title, note, draw: overTimeOption(data), rem: FLAT }];
  });
  const last = charts.at(-1);
  const left = options.length - FIRST_PAGE_OPTIONS;
  if (last !== undefined && left > 0) {
    last.note = `${last.note} ${plural(left, "more option is", "more options are")} not drawn here.`;
  }
  return charts;
}

function planCharts(summary: Summary): ReportChart[] {
  const charts: ReportChart[] = [];
  const tradeOff = tradeOffOf(summary);
  if (tradeOff !== null && tradeOff.objectives.length >= 2 && tradeOff.points.length > 0) {
    charts.push({
      title: "The trade-off front",
      note: null,
      draw: frontOption(tradeOff),
      rem: FLAT,
    });
  }
  const solution = solutionOf(summary);
  const drawn = drawnDecisions(solution);
  if (drawn.rows.length > 1) {
    const names = drawn.rows.map((row) => solution.variables[row]?.[0] ?? "");
    charts.push({
      title: "Decisions",
      note: leftOutText(drawn),
      draw: decisionsOption(solution, drawn),
      rem: Number.parseFloat(rowsHeight(names)),
    });
  }
  return charts;
}

function barsChart(group: BarGroup): ReportChart {
  const shown = largest(group);
  const left = group.components.length - shown.components.length;
  const note = "Dot: the average of the repeat runs. Bar: its likely range.";
  return {
    title: group.title,
    note: left === 0 ? note : `${note} The ${counted(left)} smallest are left out.`,
    draw: barsOption(shown),
    rem: Number.parseFloat(rowsHeight(shown.components, shown.scenarios.length)),
  };
}

/** `group` with as many components as fit on a page: the largest, in their own order. */
function largest(group: BarGroup): BarGroup {
  const { components, scenarios, values } = group;
  const rows = components.flatMap((name) => scenarios.map(() => name));
  const fit = Math.max(1, Math.floor(rowsThatFit(rows, TALLEST) / scenarios.length));
  if (components.length <= fit) return group;
  const size = (at: number) => Math.max(...values.map((row) => Math.abs(row[at]?.mean ?? 0)));
  const kept = components
    .map((_, at) => at)
    .sort((a, b) => size(b) - size(a))
    .slice(0, fit)
    .sort((a, b) => a - b);
  return {
    ...group,
    components: kept.map((at) => components[at] ?? ""),
    values: values.map((row) => kept.map((at) => row[at] ?? null)),
  };
}

function stripChart(
  summary: Summary,
  repeats: readonly TableRow[] | null,
  units: Units,
): ReportChart[] {
  const [metric] = mainMeasures(summary);
  if (metric === undefined || repeats === null) return [];
  const strip = stripOf(repeats, scenariosOf(summary), metric);
  if (strip.rows.every(({ count }) => count < 2)) return [];
  const names = strip.rows.map(({ scenario }) => scenario);
  if (names.length === 0 || rowsThatFit(names, TALLEST) < names.length) return [];
  return [
    {
      title: `Each repeat run: ${metricWords(metric)}`,
      note: "A small dot is one repeat run. The large dot is their average, on its likely range.",
      draw: stripOption(strip, units, rateUnitOf(summary)),
      rem: names.length * 3.5 + 2,
    },
  ];
}
