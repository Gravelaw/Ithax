/** "Fill from a file" on a form (issue 951): what is said, and when it stops being true. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import type { Calculator, FileColumns } from "../api/types";
import { FakeService } from "../test/fakes";
import { type Fields, fieldsOf, inputsOf } from "./draft";
import { FillFromFile } from "./FillFromFile";

const COSTS: Calculator = {
  kind: "costs",
  title: "Costs",
  summary: "",
  domain: "money",
  inputs: {
    type: "object",
    properties: {
      flows: { title: "Flows", type: "array", items: { type: "number" } },
      rate: { title: "Rate", type: "number" },
    },
    required: ["flows", "rate"],
  },
  citation: { formula: "", example: "", url: null },
  example: { flows: [1, 2], rate: 7 },
  rows: "apart",
};

const read = (name: string, values: number[]): FileColumns => ({
  name,
  sheet: null,
  sheets: [],
  records: values.length,
  first: 2,
  rows: values.map((_, at) => at + 2),
  columns: [
    { name: "flow", type: "number", values, cut: false },
    { name: "euro", type: "text", values: values.map(() => "3,5"), cut: false },
    { name: "note", type: "empty", values: values.map(() => null), cut: false },
  ],
});

let sent: Record<string, unknown> = {};

function Form({ service }: { service: FakeService }) {
  const [client] = useState(() => service.client());
  const [fields, setFields] = useState<Fields>(() => fieldsOf(COSTS.inputs, COSTS.example));
  sent = inputsOf(COSTS.inputs, fields);
  return (
    <>
      <FillFromFile client={client} calculator={COSTS} fields={fields} onFill={setFields} />
      <button type="button" onClick={() => setFields(fieldsOf(COSTS.inputs, COSTS.example))}>
        Example
      </button>
    </>
  );
}

const file = (name: string) => new File(["flow\n1\n"], name, { type: "text/csv" });
const picker = () => screen.getByLabelText("CSV, Excel or Parquet file");
const ROUTE = "POST /v1/calculators/columns";

async function opened() {
  const service = new FakeService();
  service.answer(ROUTE, read("a.csv", [3, 4]));
  render(<Form service={service} />);
  const user = userEvent.setup();
  await user.upload(picker(), file("a.csv"));
  await screen.findByText(/^a\.csv: 2 rows in 3 columns/);
  return { service, user };
}

describe("Fill from a file", () => {
  it("names the columns that can name groups, and the list emptied for want of a column", async () => {
    const list = { type: "array", items: { type: "number" } };
    const named = { type: "object", properties: { name: { type: "string" }, values: list } };
    const properties = {
      groups: { title: "Groups", type: "array", items: named, maxItems: 5 },
      others: { title: "Others", ...list },
    };
    const calculator = { ...COSTS, inputs: { type: "object", properties } } as Calculator;
    const service = new FakeService();
    const found = read("a.csv", [3, 4]);
    const coded = { name: "code", type: "text", values: ["1.1b", 1.1], cut: false } as const;
    service.answer(ROUTE, { ...found, columns: [...found.columns, coded] });
    const from = fieldsOf(calculator.inputs, { others: [5] });
    const client = service.client();
    const user = userEvent.setup();
    const { rerender } = render(<p />);
    const show = (fields: Fields) =>
      rerender(
        <FillFromFile client={client} calculator={calculator} fields={fields} onFill={show} />,
      );
    show(from);
    await user.upload(picker(), file("a.csv"));
    expect(await screen.findByText(/Still able to name groups: ‘euro’\.$/)).toBeVisible();
    await user.click(screen.getByRole("checkbox", { name: "flow" }));
    await user.click(screen.getByRole("button", { name: "Fill the form" }));
    expect(screen.getByRole("status")).toHaveTextContent("Emptied, with no column chosen: Others.");
  });

  it("says what was taken and emptied, until the form is changed otherwise", async () => {
    const { user } = await opened();
    expect(screen.getByText(/No list can take a column that holds text: ‘euro’/)).toBeVisible();
    expect(screen.getByText("Empty in every row, so not offered: ‘note’.")).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Flows: the column"), "flow");
    await user.click(screen.getByRole("button", { name: "Fill the form" }));
    expect(sent).toEqual({ flows: [3, 4] });
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Filled in from 2 rows of a.csv.");
    expect(status).toHaveTextContent("still the worked example's: Rate.");
    await user.click(screen.getByRole("button", { name: "Example" }));
    expect(status).not.toHaveTextContent("Filled in");
  });

  it("does not fill from the last file while another is read, and keeps the focus", async () => {
    const { service, user } = await opened();
    await user.selectOptions(screen.getByLabelText("Flows: the column"), "flow");
    service.answer(ROUTE, read("b.csv", [8, 9]));
    const go = service.hold(ROUTE);
    picker().focus();
    await user.upload(picker(), file("b.csv"));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Reading the file…"));
    expect(picker()).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Fill the form" }));
    expect(sent).toEqual({ flows: [1, 2], rate: 7 });
    go();
    await screen.findByText(/^b\.csv: 2 rows/);
  });
});
