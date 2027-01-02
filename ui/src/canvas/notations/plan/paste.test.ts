/** A block of spreadsheet cells pasted into a plan's tables (issue 822). */
import { describe, expect, it } from "vitest";
import type { Model } from "../../../api/types";
import { cellsOf, pasteEdits } from "./paste";
import { renameDecisions } from "./plan";

const mix = (): Model => ({
  domain: "optimization",
  variables: [
    { id: "chairs", type: "continuous", lower: 0 },
    { id: "tables", type: "continuous", lower: 0, upper: 9 },
  ],
  objective: { sense: "maximize", linear: { chairs: 45 } },
  constraints: [
    { id: "wood", linear: { chairs: 5, tables: 20 }, op: "<=", rhs: 400 },
    { id: "labour", linear: { chairs: 10 }, op: "<=", rhs: 450 },
  ],
});

const paste = (path: string, clipboard: string, model = mix()) =>
  pasteEdits(model, path, cellsOf(clipboard) ?? []);
const set = (path: string, value: unknown) => ({ edit: "set_path", path, value });

describe("cellsOf", () => {
  it("leaves one cell to its box and reads a block as the spreadsheet showed it", () => {
    expect(cellsOf("5")).toBeNull();
    expect(cellsOf("5\r\n")).toBeNull();
    expect(cellsOf("1\t2\r\n3\r\n")).toEqual([
      ["1", "2"],
      ["3", ""],
    ]);
    expect(cellsOf("1\n2")).toEqual([["1"], ["2"]]);
  });
});

describe("a block pasted into the limits", () => {
  it("fills right and down from the focused cell, as one batch", () => {
    expect(paste("/constraints/0/linear/tables", "7\t<=\t100\n8\tat least (≥)\t1,234.5")).toEqual({
      label: "paste 6 cells into the limits",
      edits: [
        set("/constraints/0/linear", { chairs: 5, tables: 7 }),
        set("/constraints/0/rhs", 100),
        set("/constraints/1/linear", { chairs: 10, tables: 8 }),
        set("/constraints/1/op", ">="),
        set("/constraints/1/rhs", 1234.5),
      ],
    });
  });

  it("adds the rows past the last, each once and whole", () => {
    expect(paste("/constraints/1/id", "labour\t10\t15\t≤\t450\nspace\t2\t\t=\t30")).toEqual({
      label: "paste 10 cells into the limits",
      edits: [
        set("/constraints/1/linear", { chairs: 10, tables: 15 }),
        set("/constraints/-", { id: "space", linear: { chairs: 2 }, op: "==", rhs: 30 }),
      ],
    });
  });

  it("takes the hours after the uses as the limit, where no column says how it holds (issue 1139)", () => {
    expect(paste("/constraints/0/id", "cutting\t1\t3\t240\nspace\t2\t1\t30")).toEqual({
      label: "paste 8 cells into the limits",
      edits: [
        set("/constraints/0/id", "cutting"),
        set("/constraints/0/linear", { chairs: 1, tables: 3 }),
        set("/constraints/0/rhs", 240),
        set("/constraints/1/id", "space"),
        set("/constraints/1/linear", { chairs: 2, tables: 1 }),
        set("/constraints/1/rhs", 30),
      ],
    });
    expect(paste("/constraints/0/id", "cutting\t1\t3\t240\t5")).toEqual({
      refused:
        "Nothing was pasted: the column for how each limit must hold has numbers in it. Give it at most, at least or exactly, or leave it out.",
    });
  });

  it("reads the column for how a limit must hold by its words, not by what its numbers look like", () => {
    const rhs = (cells: string, path = "/constraints/0/linear/chairs") => {
      const edits = (paste(path, cells) as { edits: { path: string; value: unknown }[] }).edits;
      return edits
        .filter((edit) => /(op|rhs)$/.test(edit.path))
        .map(({ path, value }) => [path, value]);
    };
    const limits = (one: unknown, two: unknown) => [
      ["/constraints/0/rhs", one],
      ["/constraints/1/rhs", two],
    ];
    expect(rhs("1\t3\t1,234\n2\t1\t30")).toEqual(limits("1,234", 30));
    expect(rhs("1\t3\t240 h\n2\t1\t$240")).toEqual(limits("240 h", "$240"));
    expect(rhs("241\n31", "/constraints/0/op")).toEqual(limits(241, 31));
    expect(rhs("1\t3\tat least\n2\t1\t31")).toEqual([
      ["/constraints/0/op", ">="],
      ["/constraints/1/op", "31"],
    ]);
    expect(paste("/constraints/0/linear/chairs", "1\t3\t1,234\t5")).toHaveProperty("refused");
  });

  it("starts the list of a plan that has none", () => {
    const { constraints: _, ...bare } = mix();
    expect(paste("/constraints/0/linear/chairs", "1\t2\n3\t4", bare)).toMatchObject({
      edits: [
        set("/constraints", [
          { id: "limit_1", linear: { chairs: 1, tables: 2 }, op: "<=", rhs: 0 },
          { id: "limit_2", linear: { chairs: 3, tables: 4 }, op: "<=", rhs: 0 },
        ]),
      ],
    });
  });

  it("takes a coefficient out for an empty cell, and leaves what must have a value", () => {
    expect(paste("/constraints/0/linear/chairs", "\t20\t\t\n\t\t\t")).toEqual({
      label: "paste 8 cells into the limits",
      edits: [set("/constraints/0/linear", { tables: 20 }), set("/constraints/1/linear", {})],
    });
  });

  it("keeps a number that could be read two ways as it is typed", () => {
    expect(paste("/constraints/0/rhs", "1,234\n1,234,567")).toMatchObject({
      edits: [set("/constraints/0/rhs", "1,234"), set("/constraints/1/rhs", 1234567)],
    });
  });

  it("changes nothing for a block that is too wide, and says what fits", () => {
    expect(paste("/constraints/0/linear/tables", "1\t2\t3\t4")).toEqual({
      refused:
        "Nothing was pasted: the block is 4 columns wide, and only 3 columns fit from this cell on (tables, how it must hold and limit).",
    });
    expect(paste("/constraints/0/rhs", "1\t2")).toMatchObject({
      refused: expect.stringContaining("only 1 column fits from this cell on (limit)"),
    });
  });

  it("fills the rows as they are drawn, past an entry that is no limit", () => {
    const model = mix();
    const [wood, labour] = mix().constraints as unknown[];
    model.constraints = [wood, 7, labour] as never;
    expect(paste("/constraints/0/rhs", "1\n2\n3", model)).toMatchObject({
      edits: [
        set("/constraints/0/rhs", 1),
        set("/constraints/2/rhs", 2),
        set("/constraints/-", { id: "limit_1", linear: {}, op: "<=", rhs: 3 }),
      ],
    });
  });

  it("is refused past 1,000 rows, and says to paste it in parts", () => {
    const column = (rows: number) => "1\n".repeat(rows);
    expect(paste("/constraints/0/rhs", column(1_000))).toMatchObject({
      edits: expect.arrayContaining([set("/constraints/1/rhs", 1)]),
    });
    expect(paste("/constraints/0/rhs", column(200_000))).toEqual({
      refused:
        "Nothing was pasted: the block has 200,000 rows and 200,000 cells, and one paste takes at most 1,000 rows and 50,000 cells. Paste it in parts.",
    });
  });

  it("counts a ragged block before it is filled up", () => {
    const text = `${"1\n".repeat(900)}${"\t".repeat(3_000)}`;
    expect(cellsOf(text)?.[0]).toHaveLength(1);
    expect(paste("/constraints/0/rhs", text)).toMatchObject({
      refused: expect.stringContaining("901 rows and 2,703,901 cells"),
    });
  });

  it("does not write over a limit's table", () => {
    const model = mix();
    model.constraints = [{ id: "supply", linear: {}, op: "<=", rhs: { $table: "supply" } }];
    expect(paste("/constraints/0/op", "<=\t5", model)).toMatchObject({
      refused: expect.stringContaining("the limit of supply is a table"),
    });
  });
});

describe("a block pasted into the goal", () => {
  it("takes a row or a column", () => {
    const edits = [set("/objective/linear", { chairs: 1, tables: 2 })];
    expect(paste("/objective/linear/chairs", "1\t2")).toEqual({
      label: "paste 2 cells into the goal",
      edits,
    });
    expect(paste("/objective/linear/chairs", "1\n2")).toMatchObject({ edits });
    expect(paste("/objective/linear/tables", "1\n2")).toMatchObject({
      refused: expect.stringContaining("only 1 column fits"),
    });
    expect(paste("/objective/linear/chairs", "1\t2\n3\t4")).toMatchObject({
      refused: expect.stringContaining("one row or one column"),
    });
  });
});

describe("a block pasted into the decisions", () => {
  it("renames with the uses, sets bounds and kinds, and adds rows", () => {
    expect(
      paste(
        "/variables/0/id",
        "tables\tInteger (whole numbers)\t1\t5\nchairs\t\t\t\nlamps\tbinary\t\t",
      ),
    ).toEqual({
      label: "paste 12 cells into the decisions",
      edits: [
        set("/variables/0/id", "tables"),
        set("/variables/1/id", "chairs"),
        set("/objective/linear", { tables: 45 }),
        set("/constraints/0/linear", { tables: 5, chairs: 20 }),
        set("/constraints/1/linear", { tables: 10 }),
        set("/variables/0/type", "integer"),
        set("/variables/0/lower", 1),
        set("/variables/0/upper", 5),
        { edit: "remove_path", path: "/variables/1/lower" },
        { edit: "remove_path", path: "/variables/1/upper" },
        set("/variables/-", { id: "lamps", type: "binary" }),
      ],
    });
  });

  it("is refused when two decisions would share a name, and a coefficient is never lost", () => {
    const model = mix();
    model.variables = ["a", "b", "c"].map((id) => ({ id, type: "continuous" }));
    model.objective = { sense: "maximize", linear: { a: 1, b: 2, c: 3 } };
    model.constraints = [];
    expect(paste("/variables/0/id", "b\nc", model)).toMatchObject({
      refused: expect.stringContaining("two decisions would have the name c"),
    });
    expect(paste("/variables/2/id", "d\na", model)).toMatchObject({
      refused: expect.stringContaining("the name a,"),
    });
    // Typed one at a time, what is under a name in use stays there.
    const names = new Map([
      [0, "b"],
      [1, "c"],
    ]);
    expect(renameDecisions(model, names)).toEqual([
      set("/variables/0/id", "b"),
      set("/variables/1/id", "c"),
    ]);
    // Nor is a coefficient written over that names no decision yet.
    model.objective = { sense: "maximize", linear: { a: 1, z: 2 } };
    expect(renameDecisions(model, new Map([[0, "z"]]))).toEqual([set("/variables/0/id", "z")]);
    expect(paste("/variables/0/id", "z\nd", model)).toMatchObject({
      refused: expect.stringContaining("the numbers of a could not follow it to the name z"),
    });
    // A name given twice by mistake and then corrected takes nothing from the other decision.
    model.variables = ["b", "b"].map((id) => ({ id, type: "continuous" }));
    model.objective = { sense: "maximize", linear: { a: 1, b: 2 } };
    expect(renameDecisions(model, new Map([[0, "q"]]))).toEqual([set("/variables/0/id", "q")]);
  });

  it("is refused past the last column, and leaves other fields to themselves", () => {
    expect(paste("/variables/0/lower", "1\t2\t3")).toMatchObject({
      refused: expect.stringContaining("lower bound and upper bound"),
    });
    expect(paste("/solver/time_limit", "1\t2")).toBeNull();
  });
});

describe("a block pasted into a table or a set of an indexed plan", () => {
  const towns = ["a", "b", "c"];
  const flows = (): Model => ({
    domain: "optimization",
    sets: { towns: [...towns], goods: ["ore", "coal"] },
    tables: {
      need: { over: ["towns"], values: { a: 1, b: 2, c: 3 } },
      cost: { over: ["towns", "goods"], values: { a: { ore: 1, coal: 2 }, b: { ore: 3 } } },
      fee: { over: [], values: 3 },
    },
  });
  const into = (path: string, clipboard: string) => paste(path, clipboard, flows());

  it("fills the numbers right and down, with the levels of a new member", () => {
    expect(into("/tables/cost/values/b/ore", "3\t4\n5\t")).toEqual({
      label: "paste 4 cells into cost",
      edits: [
        set("/tables/cost/values", {
          a: { ore: 1, coal: 2 },
          b: { ore: 3, coal: 4 },
          c: { ore: 5 },
        }),
      ],
    });
    // A table over one set takes a row as it does a column, and an empty cell empties.
    for (const cells of ["5\t\t7", "5\n\n7"]) {
      expect(into("/tables/need/values/a", cells)).toMatchObject({
        edits: [set("/tables/need/values", { a: 5, c: 7 })],
      });
    }
    expect(into("/tables/need/values/a", "1\n2")).toMatchObject({ edits: [] });
  });

  it("is refused where it does not fit", () => {
    const refusal = (path: string, cells: string) => {
      const said = into(path, cells);
      return said !== null && "refused" in said ? said.refused : "";
    };
    expect(refusal("/tables/cost/values/a/coal", "1\t2")).toMatch(
      /2 columns wide, and only 1 column fits from this cell on \(coal\)/,
    );
    expect(refusal("/tables/need/values/b", "1\n2\n3")).toMatch(
      /the block has 3 rows, and need has only 2 from this cell on/,
    );
    expect(refusal("/tables/fee/values", "1\n2")).toMatch(/fee has only 1/);
    expect(refusal("/sets/towns/0", "x\ty\nz\tw")).toMatch(/one column or one row of names/);
    expect(refusal("/sets/towns/0", "c\nd")).toMatch(/towns would have two members called c/);
    expect(refusal("/sets/towns/2", "x\nX")).toMatch(/two members called x/);
  });

  it("moves no member's numbers to another: a name in another place is refused", () => {
    // One new name at the top would shift every number by one; an order of one's own swaps them.
    for (const cells of ["new_one\na\nb\nc", "b\na\nc", "b\nc\na", "x\ny\nz\na\nb\nc"]) {
      expect(into("/sets/towns/0", cells)).toEqual({
        refused: expect.stringMatching(/^Nothing was pasted: \w is already a member of towns/),
      });
    }
    expect(into("/sets/towns/0", "a\nb\nc\nnew_one")).toMatchObject({
      edits: [set("/sets/towns/-", "new_one")],
    });
  });

  it("begins at a member, and in an empty set at its Add button", () => {
    expect(into("/sets/towns", "x\ny")).toBeNull();
    const none = { ...flows(), sets: { towns: [] } } as Model;
    expect(paste("/sets/towns", "x\ny", none)).toMatchObject({
      edits: [set("/sets/towns/-", "x"), set("/sets/towns/-", "y")],
    });
  });

  it("names the members of a set, and adds those past its last", () => {
    expect(into("/sets/towns/1", "New Town\n\nmill")).toEqual({
      label: "paste 3 names into towns",
      edits: [
        set("/sets/towns/1", "new_town"),
        set("/tables/need/values", { a: 1, new_town: 2, c: 3 }),
        set("/tables/cost/values", { a: { ore: 1, coal: 2 }, new_town: { ore: 3 } }),
        set("/sets/towns/-", "mill"),
      ],
    });
  });
});

describe("a block pasted into the scenarios (issue 835)", () => {
  const varied = (): Model => ({
    ...mix(),
    parameters: { hours: { type: "number", value: 450 }, growth: { type: "number", value: 1 } },
    scenarios: [
      { id: "more", set: { hours: 500, growth: 2 } },
      { id: "less", set: {} },
    ],
  });

  it("fills them right and down, and adds those past the last", () => {
    expect(paste("/scenarios/0/id", "busy\t600\t\n\t1,234.5\t1\nquiet\t1\t2", varied())).toEqual({
      label: "paste 9 cells into the scenarios",
      edits: [
        { edit: "set_path", path: "/scenarios/0/id", value: "busy" },
        { edit: "set_path", path: "/scenarios/0/set", value: { hours: 600 } },
        { edit: "set_path", path: "/scenarios/1/set", value: { hours: 1234.5, growth: 1 } },
        {
          edit: "set_path",
          path: "/scenarios/-",
          value: { id: "quiet", set: { hours: 1, growth: 2 } },
        },
      ],
    });
  });

  it("names the rows it adds from a column of values", () => {
    expect(paste("/scenarios/1/set/growth", "3\n4\n5", varied())).toEqual({
      label: "paste 3 cells into the scenarios",
      edits: [
        { edit: "set_path", path: "/scenarios/1/set", value: { growth: 3 } },
        {
          edit: "set_path",
          path: "/scenarios/-",
          value: { id: "scenario_1", set: { growth: 4 } },
        },
        {
          edit: "set_path",
          path: "/scenarios/-",
          value: { id: "scenario_2", set: { growth: 5 } },
        },
      ],
    });
  });

  it("is refused where it is too wide, doubles a name or is for the parameters", () => {
    for (const [path, block, why] of [
      ["/scenarios/0/set/growth", "1\t2", /only 1 column fits from this cell on \(growth\)/],
      ["/scenarios/0/id", "a\nmore\na", /two scenarios would have the name a/],
      ["/parameters/hours/value", "1\t2", /one cell at a time/],
    ] as const) {
      expect(paste(path, block, varied())).toEqual({ refused: expect.stringMatching(why) });
    }
    expect(paste("/scenarios/0/set/gone", "1\t2", varied())).toBeNull();
  });
});
