/**
 * A search's table of trials (issue 268; M9-81): every column sorts (its heading is a
 * button, `aria-sort` says which and how), a filter box keeps the rows whose shown text holds
 * what is typed, and "Use trial N" puts that trial's settings into the model: one batch of
 * `set_parameter` edits, one undo step, which the notice it leaves can undo.
 */

import { useId, useMemo, useState } from "react";
import type { Edit, Model } from "../api/types";
import { own } from "../canvas/own";
import type { RowLight } from "../charts/RowLight";
import { counted } from "../components/counts";
import { TableBox } from "../components/TableBox";
import { figures, meanText, metricWords, quantity, rangeText, UNDEFINED } from "./display";
import type { Search, Trial } from "./summary";

/**
 * A search value in its parameter's own form (review of pull request 523): the summary gives
 * SI plain numbers (seconds, items per second), but a `quantity` parameter is written with
 * a unit, in its SI unit: seconds, or `1/s` for one whose `unit` is a rate. A plain or whole
 * number parameter takes the number.
 */
export function parameterValue(parameter: unknown, si: number): number | string {
  const unit = siUnitOf(parameter);
  return unit === null ? si : `${si} ${unit}`;
}

/** The SI unit of a `quantity` parameter: `s`, or `1/s` for a rate; `null` for a number. */
function siUnitOf(parameter: unknown): "s" | "1/s" | null {
  if (own<string>(parameter, "type") !== "quantity") return null;
  const unit = own<string>(parameter, "unit");
  return typeof unit === "string" && unit.startsWith("1/") ? "1/s" : "s";
}

/**
 * A search value for people, in its dimension (the Numbers class of issue 461): a time in the
 * largest unit it reaches, a rate per hour, as Key numbers show them (`quantity`); a whole
 * number in full, as the edit writes it (12345 is "12,345", as issue 418 keeps exact counts);
 * any other number to four figures. `parameter` is the model's, when it is known.
 */
export function trialValueText(parameter: unknown, si: number): string {
  const unit = siUnitOf(parameter);
  if (unit !== null) return quantity(si, unit);
  if (Number.isSafeInteger(si)) return si.toLocaleString("en-US", { useGrouping: true });
  return figures(si, 4);
}

/** A trial's settings for people: "tills 2, service 1.5 min". */
export function trialSettingsText(parameters: unknown, trial: Trial): string {
  return Object.entries(trial.set)
    .map(([name, si]) => `${name} ${trialValueText(own(parameters, name), si)}`)
    .join(", ");
}

/** The edits that put `trial`'s settings into `model`: one `set_parameter` per variable. */
export function trialEdits(model: Model, trial: Trial): Edit[] {
  return Object.entries(trial.set).map(([id, si]) => ({
    edit: "set_parameter",
    id,
    value: parameterValue(own(model.parameters, id), si),
  }));
}

/** A column of the table: what it sorts by and what a cell shows. */
interface Column {
  key: string;
  heading: string;
  title?: string;
  mono?: boolean;
  /** The value it sorts by; `null` sorts last. */
  value: (trial: Trial) => number | string | null;
  text: (trial: Trial) => string;
}

export function columnsOf(search: Search, parameters?: unknown): Column[] {
  const objective = (trial: Trial) => trial.objective;
  return [
    {
      key: "trial",
      heading: "Trial",
      value: (trial) => trial.index,
      text: (trial) =>
        `${trial.index}${trial.index === 0 ? " (starting values)" : ""}${trial.best ? " (best)" : ""}`,
    },
    ...search.variables.map(
      (name): Column => ({
        key: `set:${name}`,
        heading: name,
        mono: true,
        value: (trial) => own<number>(trial.set, name) ?? null,
        text: (trial) => {
          const value = own<number>(trial.set, name);
          return value === undefined ? "—" : trialValueText(own(parameters, name), value);
        },
      }),
    ),
    {
      key: "objective",
      heading: metricWords(search.metric),
      title: search.metric,
      value: (trial) => objective(trial)?.mean ?? null,
      text: (trial) => {
        const found = objective(trial);
        // Exact whole counts stay whole (issue 418).
        return found === null
          ? UNDEFINED
          : meanText(
              search.metric,
              found.mean,
              found.unit,
              found.half_width,
              search.like,
              search.rate,
            );
      },
    },
    {
      key: "range",
      heading: "Likely range",
      value: (trial) => objective(trial)?.half_width ?? null,
      text: (trial) => {
        const found = objective(trial);
        return found === null
          ? UNDEFINED
          : rangeText(
              search.metric,
              found.half_width,
              found.unit,
              search.like ?? found.mean,
              search.rate,
            );
      },
    },
    {
      key: "feasible",
      heading: "Meets every limit?",
      value: (trial) => (trial.feasible ? "Yes" : "No"),
      text: (trial) => (trial.feasible ? "Yes" : "No"),
    },
    {
      key: "confirmed",
      heading: "Checked with all repeat runs?",
      value: (trial) => (trial.confirmed ? "Yes" : "No"),
      text: (trial) => (trial.confirmed ? "Yes" : "No"),
    },
  ];
}

export interface Order {
  key: string;
  ascending: boolean;
}

/** The trials whose shown text holds `filter`, in `order`; ties keep the order tried. */
export function shownTrials(
  search: Search,
  columns: readonly Column[],
  filter: string,
  order: Order,
): Trial[] {
  const wanted = filter.trim().toLowerCase();
  const column = columns.find((item) => item.key === order.key) ?? columns[0];
  const kept = search.trials.filter(
    (trial) =>
      wanted === "" || columns.some((item) => item.text(trial).toLowerCase().includes(wanted)),
  );
  if (column === undefined) return kept;
  const sign = order.ascending ? 1 : -1;
  return [...kept].sort((a, b) => {
    const left = column.value(a);
    const right = column.value(b);
    if (left === right) return a.index - b.index;
    if (left === null) return 1;
    if (right === null) return -1;
    const by =
      typeof left === "number" && typeof right === "number"
        ? left - right
        : String(left).localeCompare(String(right));
    return sign * by || a.index - b.index;
  });
}

export function TrialsTable({
  search,
  parameters,
  onUse,
  using,
  light,
}: {
  search: Search;
  /** The model's parameters, so a quantity variable shows in its unit; absent: as numbers. */
  parameters?: unknown;
  /** Puts a trial's settings into the model; absent where the model cannot be changed. */
  onUse?: (trial: Trial) => void;
  /** While a write awaits its answer: "Use" is unavailable. */
  using?: boolean;
  /** The link to the trials' chart: a trial pointed at in either lights up in both. */
  light?: RowLight;
}) {
  const columns = useMemo(() => columnsOf(search, parameters), [search, parameters]);
  // One table per option a run lists, so each box needs its own id (review of PR 523).
  const filterId = useId();
  const [filter, setFilter] = useState("");
  const [order, setOrder] = useState<Order>({ key: "trial", ascending: true });
  const rows = shownTrials(search, columns, filter, order);
  const sorted = columns.find((column) => column.key === order.key);
  const sortBy = (key: string) =>
    setOrder((now) => ({ key, ascending: now.key === key ? !now.ascending : true }));
  return (
    <>
      <div className="table-tools">
        <label htmlFor={filterId}>Filter trials</label>
        <input
          id={filterId}
          type="search"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
        <span role="status">
          {rows.length === search.trials.length
            ? `${counted(rows.length)} trials`
            : `${counted(rows.length)} of ${counted(search.trials.length)} trials`}
          {order.key === "trial" && order.ascending
            ? ""
            : `, sorted by ${sorted?.heading ?? ""}, ${order.ascending ? "least" : "most"} first`}
        </span>
      </div>
      <TableBox label="All trials">
        <table className="data-table trials">
          <caption>All trials, in the order tried</caption>
          <thead>
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  title={column.title}
                  className={column.mono ? "mono" : undefined}
                  aria-sort={
                    order.key === column.key
                      ? order.ascending
                        ? "ascending"
                        : "descending"
                      : undefined
                  }
                >
                  <button type="button" className="sort" onClick={() => sortBy(column.key)}>
                    {column.heading}
                    {order.key === column.key ? (
                      <span aria-hidden="true">{order.ascending ? " ▲" : " ▼"}</span>
                    ) : null}
                  </button>
                </th>
              ))}
              {onUse ? <th scope="col">Use</th> : null}
            </tr>
          </thead>
          <tbody {...light?.body}>
            {rows.map((trial) => (
              <tr key={trial.index} data-row={trial.index} data-selected={trial.best || undefined}>
                {columns.map((column, at) =>
                  at === 0 ? (
                    <th key={column.key} scope="row">
                      {column.text(trial)}
                    </th>
                  ) : (
                    <td key={column.key}>{column.text(trial)}</td>
                  ),
                )}
                {onUse ? (
                  <td>
                    <button
                      type="button"
                      className="secondary small-button"
                      aria-disabled={using || undefined}
                      onClick={() => {
                        if (!using) onUse(trial);
                      }}
                    >
                      Use trial {trial.index}
                    </button>
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
    </>
  );
}
