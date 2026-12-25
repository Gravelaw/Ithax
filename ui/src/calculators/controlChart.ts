/**
 * A control chart (issue 951) drawn from the table of the answer that holds its points: the
 * value at each, the centre line and the limits, and a mark of another shape on a point that
 * signals. A limit there is not, below 0 defects say, is left out.
 */
import type { CalculatedTable } from "../api/types";
import type { Draw, Item } from "../charts/theme";
import { cellText } from "./draft";

const LINES = [
  ["upper", "Upper limit", "Upper"],
  ["centre", "Centre line", "Centre"],
  ["lower", "Lower limit", "Lower"],
] as const;

/** The most points whose dots stand clear of each other. */
const MOST_DOTS = 150;

/** The figures that tell the ticks between the least and the most of `items` apart. */
function digitsOf(items: readonly Item[]): number {
  const values = items.flatMap(({ value }) => {
    const height = (value as (number | null)[])[1];
    return typeof height === "number" ? [height] : [];
  });
  const [least, most] = values.reduce(
    ([low, high], one) => [Math.min(low, one), Math.max(high, one)],
    [Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY],
  );
  const largest = Math.max(Math.abs(least), Math.abs(most));
  const figures = Math.ceil(Math.log10(largest / (most - least))) + 3;
  return Number.isFinite(figures) ? Math.min(Math.max(figures, 6), 15) : 6;
}

export function controlChart(table: CalculatedTable): Draw {
  const at = (name: string) => table.columns.findIndex((column) => column.name === name);
  const places = { value: at("value"), signal: at("signal") };
  const items = (column: number, kept = (_row: number) => true): Item[] =>
    table.rows.flatMap((cells, row) => {
      const value = cells[column];
      return kept(row) ? [{ value: [row + 1, typeof value === "number" ? value : null], row }] : [];
    });
  const titled = (column: number, fallback: string) => table.columns[column]?.title ?? fallback;
  const signals = (row: number) => table.rows[row]?.[places.signal] != null;
  const flagged = items(places.value, signals);
  const lines = LINES.map(([name, title, words]) => ({ title, words, data: items(at(name)) }));
  const digits = digitsOf([...items(places.value), ...lines.flatMap(({ data }) => data)]);
  return (theme) =>
    theme.chart({
      right: 64,
      tip: (row) => {
        const cells = table.rows[row];
        if (cells === undefined) return null;
        const told = table.columns.flatMap((column, place) => {
          const cell = cells[place];
          return place === 0 || cell == null
            ? []
            : [{ text: `${column.title}: ${cellText(cell)}` }];
        });
        return { title: `${titled(0, "Point")} ${row + 1}`, lines: told };
      },
      xAxis: theme.along({
        name: titled(0, "Point"),
        min: 0,
        max: table.rows.length + 1,
        whole: true,
        ends: false,
      }),
      yAxis: theme.up({ name: titled(places.value, "Value"), scale: true, digits }),
      ...(flagged.length === 0 ? {} : { legend: theme.legend(["Signals"]) }),
      series: [
        // The values come first: the pointer finds the row by them.
        theme.joined(
          0,
          titled(places.value, "Value"),
          items(places.value),
          table.rows.length <= MOST_DOTS,
        ),
        ...lines
          .filter(({ data }) => data.some((item) => (item.value as (number | null)[])[1] !== null))
          .map(({ title, words, data }) => theme.limit(title, data, words)),
        ...(flagged.length === 0 ? [] : [theme.flags(1, "Signals", flagged)]),
      ],
    });
}
