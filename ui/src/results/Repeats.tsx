/** The repeat runs' values on Results (spec 3 "Results"), folded away until they are asked for. */
import { useState } from "react";
import type { TableRow } from "../api/types";
import { counted } from "../components/counts";
import { figures, metricWords } from "./display";
import type { Units } from "./measureUnits";

/**
 * A repeat run's cell. `value` is in display units, by its row's metric and SI unit, as the
 * key numbers show it, so the `unit` column is not shown; the CSV keeps SI units (#96).
 */
function cellText(row: TableRow, column: string, units: Units): string {
  const value = row[column];
  if (value === null || value === undefined) return "";
  if (column === "value" && typeof value === "number" && typeof row.unit === "string") {
    // One repeat run's value is exact: a whole count in full (issue 418).
    return units.mean(String(row.metric), { mean: value, half_width: 0, unit: row.unit });
  }
  if (column === "metric" && typeof value === "string") return metricWords(value);
  if (typeof value === "number" && !Number.isInteger(value)) return figures(value);
  return String(value);
}

/** Every repeat run's values, read only when asked for: they are many (issue 593). */
export function Repeats({ rows, units }: { rows: readonly TableRow[]; units: Units }) {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="link"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((before) => !before)}
      >
        {isOpen ? "Hide the values" : `Show all ${counted(rows.length)} values`}
      </button>
      {isOpen ? <Replications rows={rows} units={units} /> : null}
    </>
  );
}

function Replications({ rows, units }: { rows: readonly TableRow[]; units: Units }) {
  const columns = rows[0] === undefined ? [] : Object.keys(rows[0]).filter((key) => key !== "unit");
  return (
    <section
      className="table-wrap replications"
      // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling region takes the focus, so the keyboard can scroll it (WCAG 2.1.1)
      tabIndex={0}
      aria-label="Every repeat run's values"
    >
      <table className="data-table">
        <caption className="visually-hidden">
          Every repeat run's value of every metric, in the units the key numbers use
        </caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: rows are in the table's order
            <tr key={index}>
              {columns.map((column) => (
                <td key={column} className={column === "scenario" ? "mono" : undefined}>
                  {cellText(row, column, units)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
