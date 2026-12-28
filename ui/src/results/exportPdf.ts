/**
 * The results as a PDF (issue 270): a first page with the answer, the options beside each other,
 * what was modelled and one chart; then the other charts, every number, and the inputs. It is
 * loaded when a report is asked for, with the fonts that only it needs.
 */
import type { ApiClient, ApiResult } from "../api/client";
import type { Run, SummaryBody, TableRow } from "../api/types";
import { pictureOf } from "../charts/picture";
import { timeseriesMetrics } from "./charts";
import { metricWords, planNumber, UNDEFINED } from "./display";
import { otherBuildText } from "./madeBy";
import { unitsOf } from "./measureUnits";
import { goalOf } from "./Plan";
import { type Block, makePdf, type Picture, TEXT_WIDTH } from "./pdf";
import { reportBlocks } from "./report";
import {
  mainMeasures,
  type ReportChart,
  reportCharts,
  statesCharts,
  timeChart,
} from "./reportCharts";
import { reportFaces } from "./reportFonts";
import { FIRST_PAGE_OPTIONS, inputBlocks, modelledRows, type Ran } from "./reportInputs";
import { planTotals, routePlanOf } from "./routes";
import { linePoints, MOST_STATES, mayHaveStates, readStates, statesOf } from "./states";
import {
  answerOf,
  dependsOnStep,
  footerOf,
  isPlan,
  isSimulation,
  kindOf,
  noiseOf,
  scenariosOf,
  solutionOf,
} from "./summary";

export interface Report {
  client: ApiClient;
  run: Run;
  /** What the user wrote about the run. */
  note?: string | null | undefined;
  body: SummaryBody;
  /** The reading of the run's `replications`, which the report waits for; `null` for a plan. */
  repeats: Promise<ApiResult<TableRow[]>> | null;
  isColourBlindSafe: boolean;
}

export async function resultsPdf(report: Report): Promise<ApiResult<Uint8Array>> {
  const { client, run, note, body, repeats, isColourBlindSafe } = report;
  const { summary, findings, issues } = body;
  const [faces, answer, read] = await Promise.all([
    reportFaces().catch(() => null),
    client.getRunModel(run.run_id),
    repeats,
  ]);
  // The fonts come from the service, as the page does: without them it is gone.
  if (faces === null) return { kind: "failed", status: 0, reason: "unreachable" };
  const ran: Ran = {
    summary,
    model: answer.kind === "ok" ? answer.data.model : null,
    experiment: run.experiment_id,
  };
  const drawn = async (chart: ReportChart, isFirst = false): Promise<Block[]> =>
    chartBlocks(chart, await pictureOf(chart.draw, chart.rem, isColourBlindSafe), isFirst);
  const charts = reportCharts(summary, read?.kind === "ok" ? read.data : null);
  const states = ran.model === null || dependsOnStep(summary) ? [] : statesOf(ran.model);
  const rest: Block[] = [];
  const missing = (what: string) => rest.push({ text: `${what} here.`, size: 11, before: 4 });
  if (ran.model === null && mayHaveStates(summary)) {
    missing(
      "The model that ran could not be read, so the chart of its stocks or states together is not",
    );
  }
  if (states.length > 0) {
    const rows = read?.kind === "ok" ? read.data : null;
    const points = linePoints(summary, rows, Math.min(states.length, MOST_STATES));
    const told = await readStates(client, run.run_id, states.slice(0, MOST_STATES), points);
    if (told.kind === "ok") {
      charts.unshift(...statesCharts(told.data, states, points, scenariosOf(summary)));
    } else missing("The values over time could not be read, so their chart is not");
  } else if (charts.length === 0 && isSimulation(summary)) {
    charts.push(...(await overTime(client, run.run_id)));
  }
  // Where the numbers hang on the simulation step the first page gives none (W212).
  const [first, ...others] = dependsOnStep(summary) ? [undefined, ...charts] : charts;
  if (read !== null && read.kind !== "ok") {
    missing("The repeat runs could not be read, so their chart is not");
  }
  for (const chart of others) if (chart !== undefined) rest.push(...(await drawn(chart)));
  const otherBuild = otherBuildText(body);
  const blocks = reportBlocks(summary, findings, issues, [
    ...(note ? [{ text: `Note: ${note}`, size: 11, before: 4 }] : []),
    ...(otherBuild === null ? [] : [{ text: otherBuild, size: 11, before: 4 }]),
    ...mainNumbers(body),
    { text: "What was modelled", size: 14, bold: true, before: 12, keep: true },
    { rows: modelledRows(ran), boxed: true, before: 4 },
    ...(first === undefined ? [] : await drawn(first, true)),
    { text: "In full", size: 18, bold: true, page: true, keep: true },
    ...rest,
  ]);
  const title = typeof summary.model === "string" ? summary.model : run.run_id;
  const bytes = await makePdf(
    [...blocks, ...inputBlocks(ran, body.model_changed === true)],
    footerOf(summary, run),
    `Results: ${title}`,
    faces,
  );
  return { kind: "ok", status: 200, data: bytes };
}

/** A chart under its title, with its note, if it has one, on the same page. */
export function chartBlocks(
  { title, note }: ReportChart,
  picture: Pick<Picture, "pixels" | "columns" | "lines">,
  isFirst: boolean,
): Block[] {
  const notes = note === null ? [] : [{ text: note, size: 10, before: 2 }];
  return [
    { text: title, size: 12, bold: true, before: 12, keep: true },
    { ...picture, width: TEXT_WIDTH, before: 4, canShrink: isFirst, keep: note !== null },
    ...notes,
  ];
}

/** The run's first value over time, as Results shows it first; none where it has no such table. */
async function overTime(client: ApiClient, rid: string): Promise<ReportChart[]> {
  const names = await client.getTable(rid, "timeseries", { points: 1 });
  const [metric] = names.kind === "ok" ? timeseriesMetrics(names.data) : [];
  if (metric === undefined) return [];
  const rows = await client.getTable(rid, "timeseries", { metric, points: 400 });
  return rows.kind === "ok" ? [timeChart(rows.data, metric)] : [];
}

/** The first page's table: what the plan reaches, or the measures that say most, by option. */
export function mainNumbers({ summary, findings }: SummaryBody): Block[] {
  const heading = (text: string): Block => ({
    ...{ text, size: 14, bold: true, before: 12, keep: true },
  });
  if (kindOf(summary) === "answer") {
    const plan = routePlanOf(summary);
    const answer = plan === null ? answerOf(summary) : planTotals(plan);
    const rows = [...answer, ["Status", solutionOf(summary).status]];
    return [heading("The answer"), { rows, before: 4 }];
  }
  if (isPlan(summary)) {
    const solution = solutionOf(summary);
    const { objective, status } = solution;
    const reached = objective === null ? UNDEFINED : planNumber(objective, noiseOf(solution).goal);
    const rows = [["Goal", goalOf(findings) ?? "not told by this run"]];
    rows.push(["This plan reaches", reached], ["Status", status]);
    return [heading("The plan"), { rows, before: 4 }];
  }
  if (dependsOnStep(summary)) return [];
  const scenarios = scenariosOf(summary);
  const names = mainMeasures(summary);
  if (names.length === 0) return [];
  const units = unitsOf(summary);
  const rows = scenarios.slice(0, FIRST_PAGE_OPTIONS).map(({ id, metrics }) => {
    const estimates = new Map(metrics);
    const cells = names.map((name) => {
      const estimate = estimates.get(name);
      if (estimate === undefined || estimate.mean === null) return UNDEFINED;
      const range = estimate.half_width === null ? "" : ` ${units.range(name, estimate)}`;
      return `${units.mean(name, estimate)}${range}`;
    });
    return [id, ...cells];
  });
  return [
    heading(scenarios.length > 1 ? "The options beside each other" : "The main numbers"),
    { head: ["Option", ...names.map(metricWords)], rows, before: 4 },
  ];
}
