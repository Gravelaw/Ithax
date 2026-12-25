/**
 * A long table of named rows, a page at a time (issue 693): a plan has hundreds of decisions,
 * or a hundred thousand, and only a page's rows are drawn. Rows at 0 are behind "Show all"; a
 * filter keeps the rows whose name holds what is typed; every column sorts, as the trials do.
 */

import { useId, useMemo, useState } from "react";
import type { RowLight } from "../charts/RowLight";
import { counted, plural } from "../components/counts";

/** How many rows a page holds. */
export const PAGE = 25;
/** A table of no more rows than this is read whole: it has no filter. */
const SHORT = 10;

export interface PagedColumn<Row> {
  heading: string;
  /** What it sorts by; `null` sorts last. */
  value: (row: Row) => number | string | null;
  text: (row: Row) => string;
}

interface Order {
  column: number;
  ascending: boolean;
}

/** "w2" before "w10". */
const { compare } = new Intl.Collator("en", { numeric: true });

function sorted<Row>(
  rows: readonly number[],
  all: readonly Row[],
  column: PagedColumn<Row>,
  ascending: boolean,
): number[] {
  const sign = ascending ? 1 : -1;
  const keys = new Map(rows.map((row) => [row, column.value(all[row] as Row)]));
  return [...rows].sort((a, b) => {
    const [left, right] = [keys.get(a) ?? null, keys.get(b) ?? null];
    if (left === null || right === null) {
      return left === right ? a - b : left === null ? 1 : -1;
    }
    const by =
      typeof left === "number" && typeof right === "number"
        ? left - right
        : compare(String(left), String(right));
    return sign * by || a - b;
  });
}

export function PagedTable<Row extends { name: string }>({
  caption,
  noun,
  rows,
  columns,
  atZero,
  light,
}: {
  caption: string;
  /** One row's kind: "decision". */
  noun: string;
  rows: readonly Row[];
  /** The columns after the name's, whose heading is the noun. */
  columns: readonly PagedColumn<Row>[];
  /** Whether a row is at 0, and so behind "Show all"; absent: every row is shown. */
  atZero?: (row: Row) => boolean;
  light?: RowLight;
}) {
  const filterId = useId();
  const [filter, setFilter] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [order, setOrder] = useState<Order | null>(null);
  const [asked, setPage] = useState(0);

  const zeros = useMemo(
    () => new Set(rows.flatMap((r, at) => (atZero?.(r) ? [at] : []))),
    [rows, atZero],
  );
  const every = useMemo<PagedColumn<Row>[]>(
    () => [
      {
        heading: noun.charAt(0).toUpperCase() + noun.slice(1),
        value: (row) => row.name,
        text: (row) => row.name,
      },
      ...columns,
    ],
    [noun, columns],
  );
  const wanted = filter.trim().toLowerCase();
  const matching = useMemo(
    () => rows.flatMap((row, at) => (row.name.toLowerCase().includes(wanted) ? [at] : [])),
    [rows, wanted],
  );
  const shown = useMemo(() => {
    const kept = showAll ? matching : matching.filter((at) => !zeros.has(at));
    const column = order === null ? undefined : every[order.column];
    return order === null || column === undefined
      ? kept
      : sorted(kept, rows, column, order.ascending);
  }, [matching, zeros, showAll, rows, every, order]);

  const pages = Math.max(Math.ceil(shown.length / PAGE), 1);
  const page = Math.min(asked, pages - 1);
  const first = page * PAGE;
  const sortBy = (column: number) => {
    // A name goes from A, a number from the largest.
    const start = column === 0;
    setOrder((now) => ({ column, ascending: now?.column === column ? !now.ascending : start }));
    setPage(0);
  };
  const turn = (to: number) => {
    if (to >= 0 && to < pages) setPage(to);
  };
  const turnButton = (word: string, to: number) => (
    <button
      type="button"
      className="secondary small-button"
      aria-label={`${word} ${noun}s`}
      aria-disabled={to < 0 || to >= pages || undefined}
      onClick={() => turn(to)}
    >
      {word}
    </button>
  );

  return (
    <div className="paged-table">
      {rows.length > SHORT || zeros.size > 0 ? (
        <div className="table-tools">
          {rows.length > SHORT ? (
            <>
              <label htmlFor={filterId}>Filter {noun}s</label>
              <input
                id={filterId}
                type="search"
                value={filter}
                onChange={(event) => {
                  setFilter(event.target.value);
                  setPage(0);
                }}
              />
            </>
          ) : null}
          {zeros.size > 0 ? (
            <button
              type="button"
              className="secondary small-button"
              onClick={() => {
                setShowAll((now) => !now);
                setPage(0);
              }}
            >
              {showAll
                ? `Hide the ${counted(zeros.size)} at 0`
                : `Show all ${counted(rows.length)}`}
            </button>
          ) : null}
          <span role="status">
            {statusText({
              noun,
              from: first + 1,
              to: Math.min(first + PAGE, shown.length),
              shown: shown.length,
              hidden: matching.length - shown.length,
              filtered: wanted !== "",
              zeros: zeros.size > 0 && !showAll,
            })}
          </span>
          {pages > 1 ? (
            <>
              {turnButton("Previous", page - 1)}
              {turnButton("Next", page + 1)}
            </>
          ) : null}
        </div>
      ) : null}
      {shown.length > 0 ? (
        <div className="table-wrap">
          <table className="data-table">
            <caption>{caption}</caption>
            <thead>
              <tr>
                {every.map(({ heading }, column) => {
                  const mine = order?.column === column ? order : null;
                  const way = mine?.ascending ? "ascending" : "descending";
                  return (
                    <th key={heading} scope="col" aria-sort={mine === null ? undefined : way}>
                      <button type="button" className="sort" onClick={() => sortBy(column)}>
                        {heading}
                        {mine === null ? null : (
                          <span aria-hidden="true">{mine.ascending ? " ▲" : " ▼"}</span>
                        )}
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody {...light?.body}>
              {shown.slice(first, first + PAGE).map((at) => {
                const row = rows[at] as Row;
                return (
                  <tr key={at} data-row={at}>
                    <th scope="row" className="mono">
                      {row.name}
                    </th>
                    {columns.map((column) => (
                      <td key={column.heading}>{column.text(row)}</td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

/** "1 to 50 of 67 decisions not at 0"; what a filter finds only at 0 is said, never hidden. */
function statusText(of: {
  noun: string;
  from: number;
  to: number;
  shown: number;
  /** Rows at 0 that the filter keeps and "Show all" would show. */
  hidden: number;
  filtered: boolean;
  zeros: boolean;
}): string {
  const kind = of.zeros ? " not at 0" : "";
  const match = of.filtered ? (of.shown === 1 ? " matches" : " match") : "";
  const more = of.filtered && of.hidden > 0 ? `, and ${counted(of.hidden)} at 0` : "";
  if (of.shown === 0) {
    if (!of.filtered) return `Every ${of.noun} is at 0`;
    return `No ${of.noun}${kind} matches${more === "" ? "" : `; ${counted(of.hidden)} at 0 ${of.hidden === 1 ? "does" : "do"}`}`;
  }
  const part = of.shown > PAGE ? `${counted(of.from)} to ${counted(of.to)} of ` : "";
  return `${part}${plural(of.shown, of.noun)}${kind}${match}${more}`;
}
