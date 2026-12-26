/**
 * An optimization's plan on Results (spec 3 "Run monitor, Results and Settings"; issue 693): the
 * goal's value and status, a chart of the largest decisions, and the decisions and the limits
 * each in a table that is read a page at a time.
 */

import { useMemo } from "react";
import type { Summary } from "../api/types";
import { Chart } from "../charts/Chart";
import { rowsHeight } from "../charts/names";
import { useRowLight } from "../charts/RowLight";
import { decisionsOption, drawnDecisions, leftOutText } from "./charts";
import { NO_DUAL, planNumber, roomText, UNDEFINED } from "./display";
import { type PagedColumn, PagedTable } from "./PagedTable";
import { noiseOf, type Solution, solutionOf } from "./summary";

interface Decision {
  name: string;
  value: number;
}
type Limit = Solution["limits"][number];

const decisionColumns = (noise: number): PagedColumn<Decision>[] => [
  { heading: "Value", value: ({ value }) => value, text: ({ value }) => planNumber(value, noise) },
];

const limitColumns = (noise: number): PagedColumn<Limit>[] => [
  {
    heading: "Fully used?",
    value: ({ tight }) => (tight ? 1 : 0),
    text: ({ tight }) => (tight ? "Yes" : "No"),
  },
  { heading: "Room left", value: ({ slack }) => slack, text: roomText },
  {
    heading: "Goal change per unit more, at best",
    value: ({ dual }) => dual,
    text: ({ dual }) => (dual === null ? NO_DUAL : planNumber(dual, noise)),
  },
];

/** What a limit's figure promises: a bound, not a gain (issue 1018). */
export const AT_BEST =
  "At best: when another limit then holds the plan back, a gain can be smaller, or nothing, and a cost can be larger.";

/** The plan's heading, which claims no more than the headline does: a solve that stopped at its
 * limit found a plan, not proven the best, and one without a solution found none (issue 799). */
export function planHeading(status: string): string {
  if (status === "optimal") return "The best plan";
  return status === "feasible" ? "The plan found" : "The plan";
}

export function Plan({ summary }: { summary: Summary }) {
  const light = useRowLight();
  const solution = useMemo(() => solutionOf(summary), [summary]);
  const decisions = useMemo(
    () => solution.variables.map(([name, value]): Decision => ({ name, value })),
    [solution],
  );
  const noise = useMemo(() => noiseOf(solution), [solution]);
  const decisionTable = useMemo(
    () => ({
      columns: decisionColumns(noise.decisions),
      atZero: ({ value }: Decision) => Math.abs(value) <= noise.decisions,
    }),
    [noise],
  );
  const columnsOfLimits = useMemo(() => limitColumns(noise.duals), [noise]);
  const drawn = useMemo(() => drawnDecisions(solution), [solution]);
  const draw = useMemo(() => decisionsOption(solution, drawn), [solution, drawn]);
  const leftOut = leftOutText(drawn);
  return (
    <>
      <h2 className="heading">{planHeading(solution.status)}</h2>
      <p>
        Status: <span className="mono">{solution.status}</span>. Goal:{" "}
        {solution.objective === null ? UNDEFINED : planNumber(solution.objective, noise.goal)}.
      </p>
      {drawn.rows.length > 0 ? (
        <figure className="result-chart">
          <figcaption className="subheading">Decisions</figcaption>
          <Chart
            draw={draw}
            label={`The value of ${leftOut === null ? "each decision" : "the decisions drawn"}. The table below gives the numbers.`}
            light={light}
            height={rowsHeight(drawn.rows.map((row) => decisions[row]?.name ?? ""))}
          />
          {leftOut === null ? null : <p className="chart-caption">{leftOut}</p>}
        </figure>
      ) : null}
      {decisions.length > 0 ? (
        <PagedTable
          caption="The value of each decision"
          noun="decision"
          rows={decisions}
          {...decisionTable}
          light={light}
        />
      ) : null}
      {solution.limits.length > 0 ? (
        <PagedTable
          caption="Limits: the fully used ones hold the result back"
          noun="limit"
          rows={solution.limits}
          columns={columnsOfLimits}
        />
      ) : null}
      {solution.limits.some(({ dual }) => dual !== null && dual !== 0) ? (
        <p className="chart-caption">{AT_BEST}</p>
      ) : null}
    </>
  );
}
