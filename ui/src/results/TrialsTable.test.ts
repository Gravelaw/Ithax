/** The trials table's order and filter (issue 268). */
import { describe, expect, it } from "vitest";
import { searchSummary } from "../test/runs";
import { searchesOf } from "./summary";
import { columnsOf, shownTrials } from "./TrialsTable";

const [found] = searchesOf(searchSummary());
if (found === undefined) throw new Error("no search");
const { search } = found;
const columns = columnsOf(search);
const indices = (filter: string, key: string, ascending: boolean) =>
  shownTrials(search, columns, filter, { key, ascending }).map((trial) => trial.index);

describe("the trials table", () => {
  it("sorts by any column, either way, ties in the order tried", () => {
    expect(indices("", "trial", true)).toEqual([0, 1, 2]);
    expect(indices("", "trial", false)).toEqual([2, 1, 0]);
    // The average wait: 270 s, 14.7 s and 1.5 s, compared as numbers (4.5 min shows as such).
    expect(indices("", "objective", true)).toEqual([2, 1, 0]);
    expect(indices("", "objective", false)).toEqual([0, 1, 2]);
    expect(indices("", "set:tills", false)).toEqual([2, 1, 0]);
    expect(indices("", "feasible", true)).toEqual([2, 0, 1]);
  });

  it("filters by the text shown in any cell", () => {
    expect(indices("best", "trial", true)).toEqual([1]);
    expect(indices("  no ", "trial", true)).toEqual([2]);
    expect(indices("nothing like it", "trial", true)).toEqual([]);
  });
});
