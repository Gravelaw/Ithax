/** The key numbers of a run (spec 3 "Results"; issue 593): one table, the options side by side. */
import { useMemo, useState } from "react";
import { counted, plural } from "../components/counts";
import type { Units } from "./measureUnits";
import { type Cell, comparisonOf, differencesFrom, repeatsOf } from "./sideBySide";
import type { Difference, Scenario } from "./summary";

export function KeyNumbers({
  scenarios,
  differences,
  units,
}: {
  scenarios: readonly Scenario[];
  differences: readonly Difference[];
  units: Units;
}) {
  const [against, setAgainst] = useState(scenarios[0]?.id ?? "");
  const [isAll, setIsAll] = useState(false);
  const compared = useMemo(() => differencesFrom(differences, against), [differences, against]);
  const rows = useMemo(
    () => comparisonOf(scenarios, compared, units),
    [scenarios, compared, units],
  );
  const telling = rows.filter((row) => !row.isTrivial);
  const hidden = telling.length === 0 ? 0 : rows.length - telling.length;
  const hasOptions = scenarios.length > 1;
  return (
    <>
      <h2 className="heading">Key numbers</h2>
      {scenarios.length > 2 ? (
        <label className="inline-field">
          <span>Compare with</span>
          <select value={against} onChange={(event) => setAgainst(event.target.value)}>
            {scenarios.map(({ id }) => (
              <option key={id}>{id}</option>
            ))}
          </select>
        </label>
      ) : null}
      <section
        className="table-wrap"
        // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling region takes the focus, so the keyboard can scroll it (WCAG 2.1.1)
        tabIndex={0}
        aria-label="Key numbers of each option"
      >
        <table className="data-table key-numbers">
          <caption className="visually-hidden">
            The average of each measure, with its likely range
          </caption>
          <thead>
            <tr>
              <th scope="col">Measure</th>
              {scenarios.map((scenario) => (
                <th scope="col" key={scenario.id}>
                  {hasOptions ? <span className="mono">{scenario.id}</span> : "Average"}
                  <span className="cell-note">{plural(repeatsOf(scenario), "repeat run")}</span>
                </th>
              ))}
              {compared.map(({ scenario }) => (
                <th scope="col" key={scenario}>
                  Difference: <span className="mono">{scenario}</span> from{" "}
                  <span className="mono">{against}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(isAll || hidden === 0 ? rows : telling).map((row) => (
              <tr key={row.metric}>
                <th scope="row" title={row.metric}>
                  {row.words}
                </th>
                {scenarios.map(({ id }, at) => (
                  <Value key={id} cell={row.cells[at]} />
                ))}
                {compared.map(({ scenario }, at) => (
                  <Value key={scenario} cell={row.differences[at]} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {hidden > 0 ? (
        <button
          type="button"
          className="link"
          aria-expanded={isAll}
          onClick={() => setIsAll((before) => !before)}
        >
          {isAll
            ? "Hide the measures where nothing happened"
            : `Show all ${counted(rows.length)} measures`}
        </button>
      ) : null}
      <p className="chart-caption">
        {scenarios.every((scenario) => repeatsOf(scenario) <= 1)
          ? "One repeat run gives no likely range."
          : "±: the likely range, where the true average probably lies (the confidence interval, as a half-width)."}
        {compared.length > 0
          ? " A difference is told apart when chance alone would hardly give it."
          : ""}{" "}
        The run's files and tables stay in SI units.
      </p>
    </>
  );
}

function Value({ cell }: { cell: Cell | undefined }) {
  if (cell === undefined) return <td />;
  return (
    <td>
      {cell.mean} {cell.range === "" ? null : <span className="cell-range">{cell.range}</span>}
      {cell.note === null ? null : <span className="cell-note">{cell.note}</span>}
    </td>
  );
}
