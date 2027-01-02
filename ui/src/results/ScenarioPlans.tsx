/** A plan's scenarios side by side on Results (issue 835): the goal each reaches, and the
 * decisions that are not the same in all of them. */

import { useMemo } from "react";
import { counted } from "../components/counts";
import { TableBox } from "../components/TableBox";
import { planNumber, UNDEFINED } from "./display";
import { type PagedColumn, PagedTable } from "./PagedTable";
import {
  type ChangedDecision,
  changedDecisions,
  noiseOf,
  type PlanScenario,
  type Solution,
} from "./summary";

const STATUS: Readonly<Record<string, string>> = {
  optimal: "The best plan",
  feasible: "A plan, not proven the best",
  infeasible: "No plan keeps every limit",
  unbounded: "The goal improves without end",
};

const WRITTEN = "As written";

export function ScenarioPlans({
  written,
  scenarios,
  choice: { shown, onShow },
}: {
  /** The plan of the model as written. */
  written: Solution;
  scenarios: readonly PlanScenario[];
  /** The scenario whose plan is shown in full below, `null` for the model as written. */
  choice: { shown: number | null; onShow: (scenario: number | null) => void };
}) {
  const plans = useMemo(
    () => [
      { name: WRITTEN, place: null, sets: "", solution: written },
      ...scenarios.map(({ id, set, solution }, place) => ({
        name: id,
        place,
        sets: set.map(([name, value]) => `${name} ${planNumber(value)}`).join(", "),
        solution,
      })),
    ],
    [written, scenarios],
  );
  const solved = useMemo(
    () => plans.filter(({ solution }) => solution.objective !== null),
    [plans],
  );
  const changed = useMemo(() => changedDecisions(solved.map(({ solution }) => solution)), [solved]);
  const columns = solved.map(
    ({ name, solution }, at): PagedColumn<ChangedDecision> => ({
      heading: name,
      value: ({ values }) => values[at] ?? null,
      text: ({ values }) => {
        const value = values[at] ?? null;
        return value === null ? UNDEFINED : planNumber(value, noiseOf(solution).decisions);
      },
    }),
  );
  return (
    <>
      <h2 className="heading">Scenarios</h2>
      <TableBox label="The scenarios">
        <table className="data-table">
          <caption>What each scenario reaches</caption>
          <thead>
            <tr>
              <th scope="col">Scenario</th>
              <th scope="col">Sets</th>
              <th scope="col">Goal</th>
              <th scope="col">Against as written</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {plans.map(({ name, place, sets, solution }) => (
              <tr key={name} data-selected={shown === place || undefined}>
                <th scope="row">
                  <button
                    type="button"
                    className="link"
                    aria-pressed={shown === place}
                    onClick={() => onShow(place)}
                  >
                    {name}
                  </button>
                </th>
                <td>{sets}</td>
                <td>{goalText(solution)}</td>
                <td>{place === null ? "" : againstText(written, solution)}</td>
                <td>{STATUS[solution.status] ?? "No plan was found"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
      <p className="chart-caption">Choose a scenario to see its plan below.</p>
      {solved.length < 2 ? null : changed.length === 0 ? (
        <p>Every decision is the same in each of these plans.</p>
      ) : (
        <PagedTable
          caption={`${counted(changed.length)} of ${counted(written.variables.length || (solved[0]?.solution.variables.length ?? 0))} decisions differ`}
          noun="decision"
          rows={changed}
          columns={columns}
        />
      )}
    </>
  );
}

function goalText(solution: Solution): string {
  return solution.objective === null
    ? UNDEFINED
    : planNumber(solution.objective, noiseOf(solution).goal);
}

/** "+200": what the goal is more than that of the model as written. */
function againstText(written: Solution, { objective }: Solution): string {
  if (objective === null || written.objective === null) return UNDEFINED;
  const more = objective - written.objective;
  return `${more > 0 ? "+" : ""}${planNumber(more, 1e-9 * Math.abs(objective))}`;
}
