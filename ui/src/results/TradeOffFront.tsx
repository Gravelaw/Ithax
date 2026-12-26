/** A trade-off on Results: how it was found, its chart and its table (issues 351, 400, 1026). */

import { useMemo } from "react";
import { Chart } from "../charts/Chart";
import { useRowLight } from "../charts/RowLight";
import { counted } from "../components/counts";
import { TableBox } from "../components/TableBox";
import { frontOption } from "./charts";
import { frontCell, frontName, pointName, unprovenText } from "./front";
import type { TradeOff } from "./summary";

/** How a front was found: an optimization's method (issue 351), or a search's (issue 400). */
const FRONT_METHODS: Record<string, string> = {
  weighted_sum: "weighted sums",
  epsilon_constraint: "the ε-constraint method",
  exhaustive: "trying every setting",
};

/**
 * A trade-off front: an optimization's plans (issue 351), or a search's settings with their
 * confirmed means, half-widths and how the front was decided (issue 400).
 */
export function Front({
  tradeOff,
  scenario = null,
  choice = null,
}: {
  tradeOff: TradeOff;
  scenario?: string | null;
  /** The plan that is shown in full (issue 1026), by its place in the front. */
  choice?: { chosen: number | null; onChoose: (row: number) => void } | null;
}) {
  const light = useRowLight();
  const draw = useMemo(() => frontOption(tradeOff), [tradeOff]);
  const search = tradeOff.basis !== null;
  const method = FRONT_METHODS[tradeOff.method] ?? (search ? "NSGA-II" : "the ε-constraint method");
  const noun = search ? "settings" : "plans";
  const unproven = unprovenText(tradeOff);
  const marked = tradeOff.points.some((point) => !point.proven);
  const count = tradeOff.points.length;
  const sentence = search
    ? `${counted(count)} settings that no other setting tried beats in every goal, found by ${method}.`
    : count === 0
      ? `No plan of the trade-off was found by ${method}.`
      : `${counted(count)} plans that no other plan beats in every goal, found by ${method}.`;
  return (
    <>
      <h2 className="heading">
        {scenario === null ? "The trade-off" : `The trade-off in option ${scenario}`}
      </h2>
      <p>{sentence}</p>
      {unproven !== null ? <p className="chart-caption">{unproven}</p> : null}
      {tradeOff.basis !== null ? <p className="chart-caption">{tradeOff.basis}</p> : null}
      {tradeOff.truncated ? (
        <p className="chart-caption">
          More settings were on the search's front than were confirmed; those most spread out along
          it were kept, and the others were not confirmed.
        </p>
      ) : null}
      {tradeOff.objectives.length >= 2 && count > 0 ? (
        <figure className="result-chart">
          <figcaption className="subheading">The trade-off front</figcaption>
          <Chart
            draw={draw}
            label={`The ${noun} of the front by ${frontName(tradeOff, 0)} and ${frontName(tradeOff, 1)}. The table below gives every goal's value.`}
            light={light}
            onPick={choice?.onChoose}
          />
          {choice === null ? null : (
            <p className="chart-caption">Choose a point, or a plan below, to see its decisions.</p>
          )}
        </figure>
      ) : null}
      {count === 0 ? null : (
        <TableBox className="tall-table" label="The trade-off">
          <table className="data-table">
            <caption>The {noun} of the front, from the worst first goal to the best</caption>
            <thead>
              <tr>
                <th scope="col">{search ? "Setting" : "Plan"}</th>
                {tradeOff.objectives.map((name, column) => (
                  <th scope="col" key={name} title={name}>
                    {frontName(tradeOff, column)}
                  </th>
                ))}
                {marked ? <th scope="col">Proven the best?</th> : null}
              </tr>
            </thead>
            <tbody {...light.body}>
              {tradeOff.points.map((point, index) => (
                <tr
                  key={point.values.join(",")}
                  data-row={index}
                  data-selected={choice?.chosen === index || undefined}
                >
                  <th scope="row">
                    {choice === null ? (
                      pointName(tradeOff, index)
                    ) : (
                      <button
                        type="button"
                        className="link"
                        aria-pressed={choice.chosen === index}
                        onClick={() => choice.onChoose(index)}
                      >
                        {pointName(tradeOff, index)}
                      </button>
                    )}
                  </th>
                  {tradeOff.objectives.map((name, column) => (
                    <td key={name}>{frontCell(tradeOff, point, column)}</td>
                  ))}
                  {marked ? <td>{point.proven ? "Yes" : "No"}</td> : null}
                </tr>
              ))}
            </tbody>
          </table>
        </TableBox>
      )}
    </>
  );
}
