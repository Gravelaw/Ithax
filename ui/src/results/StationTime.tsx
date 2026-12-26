/**
 * How each station and pool spends its time (spec 3 "Results"; spec 2 "How a station spends its
 * time"; issue 820): a bar that its states share, and each share in figures, so that the table
 * reads without the bar. A state that no station is ever in has no column.
 */
import { TableBox } from "../components/TableBox";
import { isShown, UNDEFINED, valueText } from "./display";
import { type StationRow, stationRows } from "./stationShares";
import type { Scenario } from "./summary";

export function StationTime({ scenarios }: { scenarios: readonly Scenario[] }) {
  const { rows, states } = stationRows(scenarios);
  if (rows.length === 0) return null;
  const hasOptions = scenarios.length > 1;
  return (
    <>
      <h2 className="heading">How stations spend their time</h2>
      <TableBox label="How stations spend their time">
        <table className="data-table station-time">
          <caption className="visually-hidden">
            The share of its time that each station and pool is in each state
          </caption>
          <thead>
            <tr>
              <th scope="col">Station</th>
              {hasOptions ? <th scope="col">Option</th> : null}
              <td />
              {states.map(({ key, title, means }) => (
                <th key={key} scope="col" title={means}>
                  <span className={`state-key state-${key}`} aria-hidden="true" />
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.scenario} ${row.station}`}>
                <th scope="row" className="mono">
                  {row.station}
                </th>
                {hasOptions ? <td className="mono">{row.scenario}</td> : null}
                <td>
                  <Bar row={row} />
                </td>
                {states.map(({ key }) => (
                  <td key={key}>{shareText(row.shares[key])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
      <p className="chart-caption">
        Shares of all the time of all its units, the average of the repeat runs. Blocked: it holds a
        finished item that the next block has no room for.
      </p>
    </>
  );
}

/** A share, or a dash for a state that this kind of station has not. */
function shareText(share: number | null | undefined): string {
  if (share === undefined) return "–";
  return share === null ? UNDEFINED : valueText("x.state.working", share, "1");
}

function Bar({ row }: { row: StationRow }) {
  return (
    <span className="station-bar" aria-hidden="true">
      {Object.entries(row.shares).map(([key, share]) =>
        share !== null && isShown(share) ? (
          <span key={key} className={`state-${key}`} style={{ flexGrow: share }} />
        ) : null,
      )}
    </span>
  );
}
