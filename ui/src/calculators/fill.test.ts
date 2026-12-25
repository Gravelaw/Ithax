/** Lists filled from a file's columns (issue 951): which there are, and what is left out. */
import { describe, expect, it } from "vitest";
import type { Calculator, CalculatorSchema, FileColumn } from "../api/types";
import { fieldsOf, inputsOf } from "./draft";
import { type Choices, filled, names, targetsOf } from "./fill";

const NUMBERS: CalculatorSchema = { title: "Values", type: "array", items: { type: "number" } };
const NAMED: CalculatorSchema = {
  type: "object",
  properties: { name: { title: "Name", type: "string" }, values: NUMBERS },
};

const column = (name: string, values: FileColumn["values"]): FileColumn => ({
  name,
  type: typeof values.find((one) => one !== null) === "string" ? "text" : "number",
  values,
  cut: false,
});

const COLUMNS = [
  column("line", ["old", "new", null, "old"]),
  column("minutes", [32, 29, 30, null]),
  column("crew", [2, 3, null, 2]),
];

function calculator(
  properties: Record<string, CalculatorSchema>,
  rows: Calculator["rows"] = "apart",
): Calculator {
  return {
    kind: "one",
    title: "One",
    summary: "",
    domain: "statistics",
    inputs: { type: "object", properties, required: Object.keys(properties) },
    citation: { formula: "", example: "", url: null },
    example: {},
    rows,
  };
}

const GROUPS = calculator({
  groups: { title: "Groups", type: "array", maxItems: 2, items: NAMED },
});
const MODEL = calculator(
  {
    outcome: { title: "Outcome", ...NAMED },
    factors: { title: "Factors", type: "array", maxItems: 20, items: NAMED },
    level: { title: "Level", type: "number" },
  },
  "together",
);

/** `columns` in a file with a header, whose records are on the `rows` after it. */
const inFile = (columns: FileColumn[], rows = columns[0]?.values.map((_, at) => at + 2) ?? []) => ({
  first: 2,
  columns,
  rows,
});

function fill(of: Calculator, choices: Choices, from: unknown = {}, file = inFile(COLUMNS)) {
  const result = filled(of, fieldsOf(of.inputs, from), file, choices);
  if (result.is === "problem") return result.message;
  const { rows, left, unnamed } = result;
  const inputs = inputsOf(of.inputs, result.fields);
  return { inputs, rows, left, ...(unnamed > 0 ? { unnamed } : {}) };
}

describe("Lists filled from a file", () => {
  it("finds the lists of numbers of a form, and no other field", () => {
    expect(targetsOf(MODEL.inputs).map(({ is, field }) => [is, field])).toEqual([
      ["named", "outcome"],
      ["several", "factors"],
    ]);
    const rest = calculator({
      times: NUMBERS,
      made: { type: "array", items: { type: "string" } },
      gates: { type: "array", items: { type: "object", properties: { id: { type: "string" } } } },
    });
    expect(targetsOf(rest.inputs).map(({ is, field }) => [is, field])).toEqual([["list", "times"]]);
  });

  it("takes each column as a list, without its own empty cells", () => {
    expect(fill(GROUPS, { groups: { columns: [1, 2], by: null } })).toEqual({
      inputs: {
        groups: [
          { name: "minutes", values: [32, 29, 30] },
          { name: "crew", values: [2, 3, 2] },
        ],
      },
      rows: 4,
      left: 2,
    });
  });

  it("divides a column by the words of another, and counts what neither names", () => {
    expect(fill(GROUPS, { groups: { columns: [1], by: 0 } })).toEqual({
      inputs: {
        groups: [
          { name: "old", values: [32] },
          { name: "new", values: [29] },
        ],
      },
      rows: 3,
      left: 1,
      unnamed: 1,
    });
  });

  it("counts numbers with no name beside them apart from empty cells", () => {
    // Merged cells give their word to the first row only (found in review).
    const line = column("line", ["A", null, " ", "B", null]);
    const file = inFile([line, column("x", [1, 2, 3, 4, null])]);
    const divided = fill(GROUPS, { groups: { columns: [1], by: 0 } }, {}, file);
    expect(divided).toMatchObject({ rows: 3, left: 1, unnamed: 2 });
    const whole = fill(GROUPS, { groups: { columns: [1], by: null } }, {}, file);
    expect(whole).toMatchObject({ rows: 5, left: 1 });
  });

  it("names a group with no number, and leaves the form when nothing can be taken", () => {
    const some = inFile([column("line", ["a", "b", null]), column("x", [1, null, 3])]);
    const by = { groups: { columns: [1], by: 0 } };
    const of = (file: ReturnType<typeof inFile>) =>
      filled(GROUPS, fieldsOf(GROUPS.inputs, {}), file, by);
    expect(of(some)).toMatchObject({ is: "filled", missing: ["b"] });
    const none = inFile([column("line", ["a", null]), column("x", [null, 3])]);
    expect(of(none)).toMatchObject({ is: "problem", message: expect.stringContaining("‘line’") });
    const both = { outcome: { columns: [0], by: null }, factors: { columns: [1], by: null } };
    const apart = inFile([column("y", [1, null]), column("x", [null, 3])]);
    expect(fill(MODEL, both, {}, apart)).toContain("No row of the file has a number in every");
  });

  it("says when a column divides into more lists than are taken", () => {
    const three = { ...COLUMNS[0], values: ["a", "b", "c", "a"] } as FileColumn;
    const fields = fieldsOf(GROUPS.inputs, {});
    const choices = { groups: { columns: [1], by: 0 } };
    expect(
      filled(GROUPS, fields, inFile([three, column("minutes", [1, 2, 3, 4])]), choices),
    ).toEqual({
      is: "problem",
      message: expect.stringContaining("3 lists"),
    });
  });

  it("keeps lists that go together in step: a row with an empty cell leaves all of them", () => {
    const choices = {
      outcome: { columns: [1], by: null },
      factors: { columns: [2], by: null },
    };
    expect(fill(MODEL, choices, { level: 0.9 })).toEqual({
      inputs: {
        outcome: { name: "minutes", values: [32, 29] },
        factors: [{ name: "crew", values: [2, 3] }],
        level: 0.9,
      },
      rows: 2,
      left: 2,
    });
  });

  it("empties a list with no column, and each entry that is still the worked example's", () => {
    const example = { outcome: { name: "y", values: [1, 2] }, factors: [], level: 0.5 };
    const opened = { ...MODEL, example };
    const choices = { factors: { columns: [2], by: null } };
    // Whether or not another part of the example was changed since.
    for (const from of [example, { ...example, outcome: { name: "mine", values: [4] } }]) {
      expect(fill(opened, choices, from)).toEqual({
        inputs: { outcome: {}, factors: [{ name: "crew", values: [2, 3, 2] }] },
        rows: 3,
        left: 1,
      });
    }
    const typed = fill(opened, choices, { ...example, level: 0.7 });
    expect(typed).toMatchObject({ inputs: { level: 0.7 } });
    const said = filled(opened, fieldsOf(MODEL.inputs, example), inFile(COLUMNS), choices);
    expect(said).toMatchObject({ cleared: ["Level"] });
    expect(fill(MODEL, {})).toBe("Choose at least one column.");
  });

  it("names each list that held something and is emptied for want of a column", () => {
    // Failures from one file, then units still running from another (found in review).
    const both = {
      failed: { ...NUMBERS, title: "Failed" },
      running: { ...NUMBERS, title: "Running" },
    };
    const life = calculator(both);
    const emptied = (from: unknown) => {
      const choices = { failed: { columns: [0], by: null } };
      const file = inFile([column("x", [1, 2])]);
      const result = filled(life, fieldsOf(life.inputs, from), file, choices);
      return result.is === "filled" ? result.emptied : null;
    };
    expect(emptied({ failed: [3], running: [500, 500] })).toEqual(["Running"]);
    expect(emptied({ failed: [3] })).toEqual([]);
    // A row added to the factors and left blank held nothing.
    const rowed = (factors: unknown) => {
      const from = fieldsOf(MODEL.inputs, { factors });
      const result = filled(MODEL, from, inFile([column("x", [1, 2])]), {
        outcome: { columns: [0], by: null },
      });
      return result.is === "filled" ? result.emptied : null;
    };
    expect(rowed([{}])).toEqual([]);
    expect(rowed([{ name: "heat" }])).toEqual(["Factors"]);
  });

  it("refuses a gap where each row is a period, and names its row in the file", () => {
    const flows = calculator({ flows: NUMBERS }, "periods");
    const choice = { flows: { columns: [0], by: null } };
    const of = (values: (number | null)[], rows?: number[]) =>
      fill(flows, choice, {}, inFile([column("flow", values)], rows));
    expect(of([-1000, 500, 700], [2, 4, 5])).toContain("Row 3 of the file has no number in ‘flow’");
    expect(of([-1000, null, 700])).toContain("Row 3 of the file");
    expect(of([null, 500, 700])).toContain("Row 2 of the file");
    // A row all empty right after the header.
    expect(of([-1000, 500], [3, 4])).toContain("Row 2 of the file");
    // A longer column beside it leaves the end empty: no period is missing.
    expect(of([-1000, 500, null])).toEqual({ inputs: { flows: [-1000, 500] }, rows: 3, left: 1 });
  });

  it("counts the rows that are all empty with what was left out", () => {
    const file = inFile([column("a", [1, 2, 3]), column("b", [4, 5, 6])], [2, 3, 6]);
    expect(fill(GROUPS, { groups: { columns: [0], by: null } }, {}, file)).toMatchObject({
      left: 2,
    });
    const both = { outcome: { columns: [0], by: null }, factors: { columns: [1], by: null } };
    expect(fill(MODEL, both, {}, file)).toMatchObject({ rows: 3, left: 2 });
    const late = inFile([column("a", [1, 2])], [4, 5]);
    expect(fill(GROUPS, { groups: { columns: [0], by: null } }, {}, late)).toMatchObject({
      left: 2,
    });
  });

  it("says that something moved up only when it did", () => {
    const moved = (cells: FileColumn[], choices: Choices, rows?: number[], of = GROUPS) => {
      const result = filled(of, fieldsOf(of.inputs, {}), inFile(cells, rows), choices);
      return result.is === "filled" ? result.moved : null;
    };
    const both = { groups: { columns: [0, 1], by: null } };
    // Lists of unlike length: what is missing is at the end.
    expect(moved([column("a", [1, 2, 3]), column("b", [4, 5, null])], both)).toBe(false);
    expect(moved([column("a", [1, 2, 3]), column("b", [4, null, 5])], both)).toBe(true);
    expect(moved([column("a", [1, 2]), column("b", [4, 5])], both, [3, 4])).toBe(true);
    const divided = { groups: { columns: [1], by: 0 } };
    const x = column("x", [1, 2, 3]);
    expect(moved([column("line", ["a", "b", null]), x], divided)).toBe(false);
    expect(moved([column("line", ["a", null, "b"]), x], divided)).toBe(true);
    const model = { outcome: { columns: [0], by: null }, factors: { columns: [1], by: null } };
    const pair = (cells: (number | null)[]) => [x, column("y", cells)];
    expect(moved(pair([1, 2, null]), model, undefined, MODEL)).toBe(false);
    expect(moved(pair([null, 1, 2]), model, undefined, MODEL)).toBe(true);
  });

  it("names groups by words and whole numbers, not by decimals, long numbers or cut text", () => {
    expect(names(column("lot", [1, 2, null]))).toBe(true);
    expect(names(column("lot", ["a", null]))).toBe(true);
    expect(names(column("lot", [1.1, 1.2]))).toBe(false);
    expect(names(column("lot", [2 ** 53, 1]))).toBe(false);
    expect(names({ ...column("version", [1.1, "1.2b"]), type: "text" })).toBe(false);
    expect(names({ ...column("lot", ["a…"]), cut: true })).toBe(false);
    const file = inFile([column("line", ["old", "old ", " new"]), column("x", [1, 2, 3])]);
    expect(fill(GROUPS, { groups: { columns: [1], by: 0 } }, {}, file)).toMatchObject({
      inputs: {
        groups: [
          { name: "old", values: [1, 2] },
          { name: "new", values: [3] },
        ],
      },
    });
  });
});
