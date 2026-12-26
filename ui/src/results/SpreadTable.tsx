/**
 * How far waits and times in the system spread (spec 3 "Results"; issue 819): an average hides
 * the long waits, so half, 90% and 95% of the items are given too, and the longest.
 */
import { TableBox } from "../components/TableBox";
import type { Units } from "./measureUnits";
import { spreadOf } from "./spread";
import type { Scenario } from "./summary";

export function SpreadTable({
  scenarios,
  units,
}: {
  scenarios: readonly Scenario[];
  units: Units;
}) {
  const { rows, columns } = spreadOf(scenarios, units);
  if (rows.length === 0) return null;
  const hasOptions = scenarios.length > 1;
  return (
    <>
      <h2 className="heading">Waits and times in the system</h2>
      <TableBox label="Waits and times in the system">
        <table className="data-table">
          <caption className="visually-hidden">
            The average of each wait and time, what half, 90% and 95% of the items are within, the
            longest, and the share within its target
          </caption>
          <thead>
            <tr>
              <th scope="col">Measure</th>
              {hasOptions ? <th scope="col">Option</th> : null}
              {columns.map(({ key, title }) => (
                <th key={key} scope="col">
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ what, scenario, cells }) => (
              <tr key={`${scenario} ${what}`}>
                <th scope="row">{what}</th>
                {hasOptions ? <td className="mono">{scenario}</td> : null}
                {columns.map(({ key }, at) => (
                  <td key={key}>{cells[at]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
      <p className="chart-caption">
        Each is worked out for every repeat run, then averaged. Items still inside at the end are
        not counted.
      </p>
    </>
  );
}
