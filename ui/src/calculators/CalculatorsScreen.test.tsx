/**
 * The Calculators screen (issue 783): each calculator the service lists is filled in from its
 * worked example, answered, and read with its source; problems show beside their field. The
 * service's own calculators are used in `e2e/calculators.spec.ts`.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Calculated, Calculator, CalculatorIssue } from "../api/types";
import { LOST_CONTACT } from "../components/ServiceProblem";
import { FakeService } from "../test/fakes";
import { CalculatorsScreen } from "./CalculatorsScreen";
import { cellText } from "./draft";
import { OWN_NUMBER } from "./fields";

const CITATION = { formula: "A formula", example: "Its example 3.1", url: "https://example.org/a" };
const NAME = { title: "Name", type: "string" };

const STOCK: Calculator = {
  kind: "stock",
  title: "Order quantity",
  summary: "How much to order.",
  domain: "inventory",
  inputs: {
    type: "object",
    properties: {
      cost: { title: "Cost", type: "number", description: "Of one order." },
      demand: { title: "Demand", type: "array", items: { type: "number" } },
      rate: { title: "Rate", type: "string", examples: ["10 1/h"] },
      wait: { title: "Wait", type: "integer", default: 0 },
    },
    required: ["cost", "demand"],
  },
  citation: CITATION,
  example: { cost: 8.5, demand: [90, 120] },
  rows: "apart",
};

const FACTOR = {
  title: "Stress",
  anyOf: [{ oneOf: [{ const: "high", title: "High (2)" }] }, { type: "number" }],
  default: 1,
};

const TREE: Calculator = {
  kind: "tree",
  title: "Fault tree",
  summary: "How likely the top event is.",
  domain: "human_reliability",
  inputs: {
    type: "object",
    properties: {
      events: {
        title: "Events",
        type: "array",
        maxItems: 3,
        items: {
          type: "object",
          properties: {
            id: NAME,
            of: { title: "Made of", type: "array", items: { type: "string" } },
          },
          required: ["id"],
        },
      },
      action: { title: "Action", type: "object", properties: { stress: FACTOR } },
    },
    required: ["events"],
  },
  citation: { ...CITATION, url: null },
  example: { events: [{ id: "valve", of: ["pump 1", "pump 2"] }], action: { stress: 3 } },
  rows: "apart",
};

const answer = (kind: string, own: Partial<Calculated> = {}): Calculated => ({
  kind,
  answer: {
    values: [
      { name: "quantity", title: "Order quantity", value: 304.05467, unit: "1" },
      { name: "load", title: "Load", value: 0.0000142, unit: "kg" },
      { name: "best", title: "Best", value: "weibull", unit: null },
    ],
    tables: [
      {
        name: "plan",
        title: "Plan",
        columns: [
          { name: "period", title: "Period", unit: "1" },
          { name: "time", title: "Time", unit: "h" },
        ],
        rows: [[1, null]],
        chart: null,
      },
    ],
    not_shown: [],
  },
  citation: CITATION,
  issues: [],
  ...own,
});

const issue = (path: string, message: string): CalculatorIssue => ({
  code: "E412",
  severity: "error",
  component: null,
  path,
  message,
  hint: "Give another.",
});

async function shown(fake: FakeService): Promise<ReturnType<typeof userEvent.setup>> {
  fake.answer("GET /v1/calculators", [STOCK, TREE]);
  render(<CalculatorsScreen client={fake.client()} />);
  await screen.findByRole("heading", { name: "Order quantity" });
  return userEvent.setup();
}

const calculate = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole("button", { name: "Calculate" }));

const sent = (fake: FakeService) =>
  fake.requests.filter((one) => one.method === "POST").map((one) => one.body);

describe("Calculators", () => {
  it("lists the calculators by domain and opens the first on its worked example", async () => {
    await shown(new FakeService());
    const list = screen.getByRole("navigation", { name: "Calculators" });
    const domains = within(list).getAllByRole("heading");
    expect(domains.map((one) => one.textContent)).toEqual(["Inventory", "Human reliability"]);
    expect(within(list).getByRole("button", { name: "Order quantity" })).toHaveAttribute(
      "aria-current",
      "true",
    );
    expect(screen.getByRole("textbox", { name: "Cost" })).toHaveValue("8.5");
    expect(screen.getByRole("textbox", { name: "Cost" })).toHaveAccessibleDescription(
      "Of one order.",
    );
    expect(screen.getByRole("textbox", { name: "Demand" })).toHaveValue("90\n120");
    expect(screen.getByRole("textbox", { name: "Rate (optional)" })).toHaveAccessibleDescription(
      "Such as 10 1/h.",
    );
    expect(screen.getByRole("textbox", { name: "Wait (optional)" })).toHaveAccessibleDescription(
      "0 when left empty.",
    );
    expect(screen.getByText("Worked example: Its example 3.1")).toBeVisible();
    expect(
      screen.getByRole("link", { name: `${CITATION.url} (opens your browser)` }),
    ).toHaveAttribute("href", CITATION.url);
  });

  it("sends numbers as numbers, leaves out what is empty, and shows the answer", async () => {
    const fake = new FakeService().answer("POST /v1/calculators/stock", answer("stock"));
    const user = await shown(fake);
    await user.clear(screen.getByRole("textbox", { name: "Demand" }));
    await user.type(screen.getByRole("textbox", { name: "Demand" }), "1, 2.5 3e2{Enter}4");
    await calculate(user);
    const found = await screen.findByRole("region", { name: "Answer" });
    expect(sent(fake)).toEqual([{ inputs: { cost: 8.5, demand: [1, 2.5, 300, 4] } }]);
    expect(within(found).getByRole("row", { name: "Order quantity 304.055" })).toBeVisible();
    expect(within(found).getByRole("row", { name: "Load (kg) 0.0000142" })).toBeVisible();
    expect(within(found).getByRole("row", { name: "Best weibull" })).toBeVisible();
    const plan = within(found).getByRole("table", { name: "Plan" });
    expect(within(plan).getByRole("columnheader", { name: "Time (h)" })).toBeVisible();
    expect(within(plan).getByRole("row", { name: "1 none" })).toBeVisible();
    expect(within(found).queryByRole("heading", { name: "What this does not show" })).toBeNull();
  });

  it("says under the answer what it does not show", async () => {
    const plain = answer("stock");
    const told = ["It does not show the cause.", "It compares means."];
    const fake = new FakeService().answer("POST /v1/calculators/stock", {
      ...plain,
      answer: plain.answer && { ...plain.answer, not_shown: told },
    });
    const user = await shown(fake);
    await calculate(user);
    const found = await screen.findByRole("region", { name: "Answer" });
    const list = within(found).getByRole("list", { name: "What this does not show" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((one) => one.textContent),
    ).toEqual(told);
  });

  it("sends text that is no number as it is, and shows the problem at its field", async () => {
    const issues = [
      issue("/inputs/demand/1", "'Demand, item 2' must be a number."),
      issue("/inputs", "The two do not fit."),
    ];
    const fake = new FakeService().answer(
      "POST /v1/calculators/stock",
      answer("stock", { answer: null, issues }),
    );
    const user = await shown(fake);
    await user.clear(screen.getByRole("textbox", { name: "Demand" }));
    await user.type(screen.getByRole("textbox", { name: "Demand" }), "1 1,5 0x10");
    await calculate(user);
    expect(await screen.findByText(/One place in the form needs a change/)).toBeVisible();
    expect(sent(fake)).toEqual([{ inputs: { cost: 8.5, demand: [1, "1,5", "0x10"] } }]);
    const demand = screen.getByRole("textbox", { name: "Demand" });
    expect(demand).toHaveAttribute("aria-invalid", "true");
    expect(demand).toHaveAccessibleDescription(/'Demand, item 2' must be a number/);
    expect(screen.getByRole("textbox", { name: "Cost" })).not.toHaveAttribute("aria-invalid");
    expect(screen.getByRole("alert")).toHaveTextContent("The two do not fit.");
    expect(screen.queryByRole("region", { name: "Answer" })).toBeNull();
    // The next change takes the old problems away.
    await user.type(demand, "0");
    expect(demand).not.toHaveAttribute("aria-invalid");
  });

  it("drops an answer to inputs that have changed since", async () => {
    const fake = new FakeService().answer("POST /v1/calculators/stock", answer("stock"));
    const release = fake.hold("POST /v1/calculators/stock");
    const user = await shown(fake);
    await calculate(user);
    expect(screen.getByRole("button", { name: "Calculating…" })).toBeVisible();
    await user.type(screen.getByRole("textbox", { name: "Cost" }), "1");
    release();
    expect(await screen.findByRole("button", { name: "Calculate" })).toBeVisible();
    expect(screen.queryByRole("region", { name: "Answer" })).toBeNull();
  });

  it("fills in rows, names, a part and a factor of one's own", async () => {
    const issues = [issue("/inputs/events/1/id", "Two have one name.")];
    const fake = new FakeService().answer(
      "POST /v1/calculators/tree",
      answer("tree", { answer: null, issues }),
    );
    const user = await shown(fake);
    await user.click(screen.getByRole("button", { name: "Fault tree" }));
    expect(screen.getByRole("textbox", { name: "Made of 1" })).toHaveValue("pump 1\npump 2");
    expect(screen.getByRole("textbox", { name: "Stress: the number" })).toHaveValue("3");
    await user.click(screen.getByRole("button", { name: "Add a row to Events" }));
    await user.type(screen.getByRole("textbox", { name: "Name 2" }), "valve");
    await user.selectOptions(screen.getByRole("combobox", { name: "Stress (optional)" }), "high");
    await calculate(user);
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Name 2" })).toHaveAccessibleDescription(
        /Two have one name/,
      ),
    );
    const events = [{ id: "valve", of: ["pump 1", "pump 2"] }, { id: "valve" }];
    expect(sent(fake)).toEqual([{ inputs: { events, action: { stress: "high" } } }]);

    await user.click(screen.getByRole("button", { name: "Add a row to Events" }));
    expect(screen.getByRole("button", { name: "Add a row to Events" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Remove row 1" }));
    await user.click(screen.getByRole("button", { name: "Remove row 2" }));
    expect(screen.getByRole("button", { name: "Add a row to Events" })).toHaveFocus();
    expect(screen.getByRole("textbox", { name: "Name 1" })).toHaveValue("valve");
    await user.click(screen.getByRole("checkbox", { name: "Action" }));
    await calculate(user);
    await waitFor(() => expect(sent(fake)).toHaveLength(2));
    expect(sent(fake)[1]).toEqual({ inputs: { events: [{ id: "valve" }] } });
  });

  it("keeps the focus in a list that was full, when a row goes", async () => {
    const user = await shown(new FakeService());
    await user.click(screen.getByRole("button", { name: "Fault tree" }));
    const add = screen.getByRole("button", { name: "Add a row to Events" });
    await user.click(add);
    await user.click(add);
    expect(add).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Remove row 1" }));
    expect(add).toHaveFocus();
  });

  it("keeps the fields, and a pending answer, when the screen is drawn again", async () => {
    const fake = new FakeService()
      .answer("GET /v1/calculators", [TREE])
      .answer("POST /v1/calculators/tree", answer("tree"));
    const release = fake.hold("POST /v1/calculators/tree");
    const client = fake.client();
    const view = render(<CalculatorsScreen client={client} />);
    const name = await screen.findByRole("textbox", { name: "Name 1" });
    await calculate(userEvent.setup());
    view.rerender(<CalculatorsScreen client={client} />);
    release();
    expect(await screen.findByRole("region", { name: "Answer" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Name 1" })).toBe(name);
  });

  it.each([
    [1e-120, "1 × 10⁻¹²⁰"],
    [5e-324, "4.94066 × 10⁻³²⁴"],
    [-2.5e-7, "-2.5 × 10⁻⁷"],
    [0.0000142, "0.0000142"],
    [0.99999995, "0.99999995"],
    [1 - 2 ** -53, "0.9999999999999999"],
    [1, "1"],
    [0, "0"],
    [1040444.375, "1,040,444.375"],
    [null, "none"],
  ])("shows %s as %s", (value, text) => {
    expect(cellText(value)).toBe(text);
  });

  it("sends a number too small to hold as its text, never as 0", async () => {
    const fake = new FakeService().answer("POST /v1/calculators/stock", answer("stock"));
    const user = await shown(fake);
    const cost = screen.getByRole("textbox", { name: "Cost" });
    await user.clear(cost);
    await user.type(cost, "1e-400");
    await calculate(user);
    await screen.findByRole("region", { name: "Answer" });
    expect(sent(fake)).toEqual([{ inputs: { cost: "1e-400", demand: [90, 120] } }]);
  });

  it("sends an own number that was not typed, so the service names it", async () => {
    const fake = new FakeService().answer("POST /v1/calculators/tree", answer("tree"));
    const user = await shown(fake);
    await user.click(screen.getByRole("button", { name: "Fault tree" }));
    await user.clear(screen.getByRole("textbox", { name: "Stress: the number" }));
    await calculate(user);
    await screen.findByRole("region", { name: "Answer" });
    expect(sent(fake)[0]).toMatchObject({ inputs: { action: { stress: "" } } });
    expect(screen.getByRole("combobox", { name: "Stress (optional)" })).toHaveValue(OWN_NUMBER);
  });

  it("clears the form, fills it in again, and keeps each calculator's while it is open", async () => {
    const user = await shown(new FakeService());
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByRole("textbox", { name: "Cost" })).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Fault tree" }));
    await user.click(screen.getByRole("button", { name: "Order quantity" }));
    expect(screen.getByRole("textbox", { name: "Cost" })).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Use the worked example" }));
    expect(screen.getByRole("textbox", { name: "Cost" })).toHaveValue("8.5");
  });

  it("says when the service cannot be reached", async () => {
    const fake = new FakeService().on("POST /v1/calculators/stock", () => "unreachable");
    const user = await shown(fake);
    await calculate(user);
    expect(await screen.findByText(LOST_CONTACT)).toBeVisible();
  });
});
