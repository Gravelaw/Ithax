/**
 * What an option is called where a run's results are shown (issue 824). A search inside an option
 * replaces the values it searched, so its numbers are those of the best setting found, not of the
 * option as it was written: such an option is named "two (best found)" everywhere, in a summary,
 * its findings and its tables alike. A scenario's id holds no space or bracket (spec 1), so a name
 * made here is never another option's id.
 */

import { own, record, setOwn } from "../canvas/own";
import type { ApiClient } from "./client";
import type { Finding, Summary, SummaryBody, TableRow } from "./types";

const FOUND = " (best found)";

/** The option as it was written: the name without what a search adds to it. */
export const asWritten = (name: string): string =>
  name.endsWith(FOUND) ? name.slice(0, -FOUND.length) : name;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** An option that ran with other values than it started from, and what became of each. */
export interface Replaced {
  option: string;
  values: { name: string; from: unknown; to: unknown }[];
}

/** The options whose values their search replaced, by `searches` (spec 2 "Scenarios"). */
export function replacedIn(summary: Summary): Replaced[] {
  if (!isRecord(summary.searches)) return [];
  return Object.entries(summary.searches).flatMap(([option, search]): Replaced[] => {
    if (!isRecord(search) || !isRecord(search.best) || !Array.isArray(search.candidates)) return [];
    const start: unknown = search.candidates[0]?.set;
    const values = Object.entries(isRecord(search.best.set) ? search.best.set : {}).flatMap(
      ([name, to]) => {
        const from = own(start, name);
        return from === undefined || from === to ? [] : [{ name, from, to }];
      },
    );
    return values.length === 0 ? [] : [{ option: asWritten(option), values }];
  });
}

/** The results with every such option under the name that says so. */
export function withOptionNames(body: SummaryBody): SummaryBody {
  const { summary } = body;
  const replaced = new Set(replacedIn(summary).map(({ option }) => option));
  if (replaced.size === 0) return body;
  const nameOf = (id: string) => (replaced.has(id) ? `${id}${FOUND}` : id);
  const keyed = (value: unknown) => {
    if (!isRecord(value)) return value;
    const named = record<unknown>();
    for (const [id, item] of Object.entries(value)) setOwn(named, nameOf(id), item);
    return named;
  };
  const named = <T>(value: T): T =>
    typeof value === "string" ? (nameOf(value) as T & string) : value;
  const differences = Array.isArray(summary.differences)
    ? summary.differences.map((pair) =>
        isRecord(pair)
          ? { ...pair, scenario: named(pair.scenario), against: named(pair.against) }
          : pair,
      )
    : summary.differences;
  const findings = body.findings.map(
    (finding): Finding => ({ ...finding, scenario: named(finding.scenario) }),
  );
  return {
    ...body,
    findings,
    summary: {
      ...summary,
      scenarios: keyed(summary.scenarios),
      searches: keyed(summary.searches),
      ...(differences === undefined ? {} : { differences }),
    },
  };
}

/** `client`, with the rows of a run's tables named as its `summary` is. The files that it saves
 * keep the options' ids. */
export function withNamedRows(client: ApiClient, summary: Summary): ApiClient {
  if (replacedIn(summary).length === 0) return client;
  const getTable: ApiClient["getTable"] = async (...asked) => {
    const result = await client.getTable(...asked);
    return result.kind === "ok"
      ? { ...result, data: rowsWithOptionNames(result.data, summary) }
      : result;
  };
  return Object.create(client, { getTable: { value: getTable } });
}

/** The rows of a run's table, with the names that its summary has after `withOptionNames`. */
export function rowsWithOptionNames(rows: TableRow[], summary: Summary): TableRow[] {
  const names = new Map(
    Object.keys(isRecord(summary.scenarios) ? summary.scenarios : {})
      .filter((name) => asWritten(name) !== name)
      .map((name) => [asWritten(name), name]),
  );
  if (names.size === 0) return rows;
  return rows.map((row) => {
    const name = typeof row.scenario === "string" ? names.get(row.scenario) : undefined;
    return name === undefined ? row : { ...row, scenario: name };
  });
}
