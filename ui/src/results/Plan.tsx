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
import { atZero, NO_DUAL, planNumber, roomText, UNDEFINED } from "./display";
import { type PagedColumn, PagedTable } from "./PagedTable";
import { type Solution, solutionOf } from "./summary";

interface Decision {
  name: string;
  value: number;
}
type Limit = Solution["limits"][number];

const DECISION_COLUMNS: readonly PagedColumn<Decision>[] = [
  { heading: "Value", value: ({ value }) => value, text: ({ value }) => planNumber(value) },
];

const LIMIT_COLUMNS: readonly PagedColumn<Limit>[] = [
  {
    heading: "Fully used?",
    value: ({ tight }) => (tight ? 1 : 0),
    text: ({ tight }) => (tight ? "Yes" : "No"),
  },
  { heading: "Room left", value: ({ slack }) => slack, text: roomText },
  {
    heading: "Goal change per unit more",
    value: ({ dual }) => dual,
    text: ({ dual }) => (dual === null ? NO_DUAL : planNumber(dual)),
  },
];

const decisionAtZero = ({ value }: Decision) => atZero(value);

export function Plan({ summary }: { summary: Summary }) {
  const light = useRowLight();
  const solution = useMemo(() => solutionOf(summary), [summary]);
  const decisions = useMemo(
    () => solution.variables.map(([name, value]): Decision => ({ name, value })),
    [solution],
  );
  const drawn = useMemo(() => drawnDecisions(solution), [solution]);
  const draw = useMemo(() => decisionsOption(solution, drawn), [solution, drawn]);
  const leftOut = leftOutText(drawn);
  return (
    <>
      <h2 className="heading">The best plan</h2>
      <p>
        Status: <span className="mono">{solution.status}</span>. Goal:{" "}
        {solution.objective === null ? UNDEFINED : planNumber(solution.objective)}.
      </p>
      {drawn.rows.length > 0 ? (
        <figure className="result-chart">
          <figcaption className="subheading">Decisions</figcaption>
          <Chart
            draw={draw}
            label={`The value of ${leftOut === null ? "each decision" : "the largest decisions"}. The table below gives the numbers.`}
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
          columns={DECISION_COLUMNS}
          atZero={decisionAtZero}
          light={light}
        />
      ) : null}
      {solution.limits.length > 0 ? (
        <PagedTable
          caption="Limits: the fully used ones hold the result back"
          noun="limit"
          rows={solution.limits}
          columns={LIMIT_COLUMNS}
        />
      ) : null}
    </>
  );
}
