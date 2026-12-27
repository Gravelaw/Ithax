/**
 * An answer as text for a report or a spreadsheet (issue 1031): the inputs it is the answer to,
 * its values and tables with every figure, what it does not show, and the source. A tab stands
 * between cells, so that a spreadsheet takes it as columns.
 */
import type { Calculated, CalculatedTable, Calculator, CalculatorSchema } from "../api/types";
import { type Draft, type Fields, headed, kindOf, optionsOf } from "./draft";

type Line = (string | number)[];

/** What the inputs are, for whoever reads the copy later. */
export type InputsFrom = "example" | "mixed" | "user";

const INPUTS: Record<InputsFrom, string> = {
  example: "Inputs (the published worked example)",
  mixed: "Inputs (the published worked example, changed)",
  user: "Inputs",
};

export function copyOf(
  calculator: Calculator,
  fields: Fields,
  from: InputsFrom,
  answer: NonNullable<Calculated["answer"]>,
): string {
  const { citation } = calculator;
  const blocks: Line[][] = [
    [[calculator.title]],
    [[INPUTS[from]], ...linesOf(calculator.inputs, fields)],
    [
      ["Answer"],
      ...answer.values.map((item): Line => [headed(item.title, item.unit), cell(item.value)]),
    ],
    ...answer.tables.map(tableLines),
    answer.not_shown.length === 0
      ? []
      : [["What this does not show"], ...answer.not_shown.map((sentence): Line => [sentence])],
    [
      ["Source"],
      ["Formula", citation.formula],
      ["Worked example", citation.example],
      ...(citation.url === null ? [] : [["Link", citation.url]]),
      ["Calculated with", "Ithax"],
    ],
  ];
  return `${blocks
    .filter((lines) => lines.length > 0)
    .map((lines) => lines.map((line) => line.map(plain).join("\t")).join("\n"))
    .join("\n\n")}\n`;
}

const cell = (value: number | string | null) => value ?? "none";

/** A cell in one line, without the signs that divide cells. */
const plain = (value: string | number) => String(value).replace(/\s+/g, " ").trim();

function tableLines(table: CalculatedTable): Line[] {
  return [
    [table.title],
    table.columns.map((column) => headed(column.title, column.unit)),
    ...table.rows.map((row) => row.map(cell)),
  ];
}

/** A line for each entry of an object, under its title; a list of rows is a table. */
function linesOf(schema: CalculatorSchema, fields: Fields): Line[] {
  return Object.entries(schema.properties ?? {}).flatMap(([name, field]): Line[] => {
    const draft = fields[name];
    const title = field.title ?? name;
    if (draft === undefined) return [];
    if (draft.is === "part") {
      if (draft.fields === null) return [];
      return linesOf(field, draft.fields).map(([first = "", ...rest]) => [
        `${title}: ${first}`,
        ...rest,
      ]);
    }
    if (draft.is === "rows") {
      const columns = Object.entries(field.items?.properties ?? {});
      return [
        [title, ...columns.map(([column, item]) => item.title ?? column)],
        ...draft.rows.map(
          (row, at): Line => [
            at + 1,
            ...columns.map(([column, item]) => entered(item, row.fields[column])),
          ],
        ),
      ];
    }
    const text = entered(field, draft);
    return text === "" ? [] : [[title, text]];
  });
}

/** One entry as typed, a choice by its words, and the default that an empty one counts as. */
function entered(schema: CalculatorSchema, draft: Draft | undefined): string {
  if (draft === undefined || draft.is === "part" || draft.is === "rows") return "";
  const text = draft.text.trim();
  if (text === "")
    return schema.default === undefined ? "" : String(wordOf(schema, schema.default));
  const kind = kindOf(schema);
  if (kind === "names") return text.split(/\s*\n\s*/).join("; ");
  if (kind === "numbers") {
    return text
      .split(/[\s;]+/)
      .map((part) => part.replace(/,$/, ""))
      .join("; ");
  }
  return draft.is === "own" ? text : String(wordOf(schema, text));
}

const wordOf = (schema: CalculatorSchema, value: string | number) =>
  optionsOf(schema).find((option) => option.const === value)?.title ?? value;
