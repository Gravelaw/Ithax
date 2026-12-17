/**
 * The Canvas screen of an optimization model (spec 3 "Canvas behaviour", Optimization
 * models; `docs/design/wireframes/09-optimization.svg`), against the fake service.
 */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Issue, Model, Project } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { ModelService, PID } from "../test/fakeModel";
import { FakeService, SETTINGS } from "../test/fakes";
import { CanvasScreen, WAIT } from "./CanvasScreen";

const PROJECT: Project = {
  id: PID,
  name: "Mix",
  created: "2026-11-08T10:00:00Z",
  layout_version: 1,
  model_revision: 0,
  path: "/p1",
  available: true,
  opened: null,
  template: null,
  lesson_step: null,
  edited: null,
};
const EDITS = `/v1/projects/${PID}/model/edits`;

function plan(): Model {
  return {
    format_version: "0.1",
    meta: { name: "Mix" },
    domain: "optimization",
    variables: [],
    objective: { sense: "maximize", linear: {} },
    constraints: [],
    run: { target: "local", fidelity: "standard" },
  };
}

function mix(): Model {
  return {
    ...plan(),
    variables: [
      { id: "chairs", type: "continuous", lower: 0 },
      { id: "tables", type: "continuous", lower: 0 },
    ],
    objective: { sense: "maximize", linear: { chairs: 45, tables: 80 } },
    constraints: [
      { id: "wood", linear: { chairs: 5, tables: 20 }, op: "<=", rhs: 400 },
      { id: "labour", linear: { chairs: 10, tables: 15 }, op: "<=", rhs: 450 },
    ],
  };
}

function renderPlan(model: Model = plan(), validate?: (model: Model) => Issue[]) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model, revision: 1, ...(validate ? { validate } : {}) });
  const go = vi.fn();
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <CanvasScreen client={client} project={PROJECT} toolbar={toolbar} onGo={go} />
    </SettingsProvider>,
  );
  return { fake, service, go, toolbar, user: userEvent.setup() };
}

async function settled(toolbar: HTMLElement) {
  await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved"));
  const counts = within(screen.getByRole("region", { name: "Problems" })).getByRole("status");
  await waitFor(() => expect(counts).not.toHaveTextContent("Checking"));
}

function lastEdits(fake: FakeService): unknown {
  const body = fake.requested("POST", EDITS).at(-1)?.body as { edits: unknown } | undefined;
  return body?.edits;
}

const box = (name: string) => screen.getByRole("textbox", { name });

describe("the Table view of a plan", () => {
  it("opens first, with Decisions, the Goal and Limits, and no experiment picker", async () => {
    const { toolbar } = renderPlan(mix());
    expect(await screen.findByRole("heading", { name: /^Decisions/ })).toBeVisible();
    expect(screen.getByRole("heading", { name: /^Goal/ })).toBeVisible();
    expect(screen.getByRole("heading", { name: /^Limits/ })).toBeVisible();
    expect(screen.getByRole("button", { name: "Table" })).toHaveAttribute("aria-pressed", "true");
    expect(box("Name of decision 1")).toHaveValue("chairs");
    expect(box("Coefficient of tables in wood")).toHaveValue("20");
    expect(screen.getByText("Maximize 45 × chairs + 80 × tables")).toBeVisible();
    await settled(toolbar);
    expect(within(toolbar).queryByRole("combobox")).toBeNull();
    expect(within(toolbar).getByRole("button", { name: "Run" })).not.toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("starts its run with no experiment, and opens the Run monitor at it", async () => {
    const { fake, go, toolbar, user } = renderPlan(mix());
    fake.answer(`POST /v1/projects/${PID}/runs`, { run_id: "20261108T100000-BBBBBB" }, 202);
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Run" }));
    await waitFor(() =>
      expect(go).toHaveBeenCalledWith({
        screen: "monitor",
        projectId: PID,
        runId: "20261108T100000-BBBBBB",
      }),
    );
    expect(fake.requested("POST", `/v1/projects/${PID}/runs`)[0]?.body).toEqual({});
  });

  it("adds a decision and edits its name, kind, bound and goal coefficient", {
    timeout: 20_000,
  }, async () => {
    const { fake, toolbar, user } = renderPlan();
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Add decision" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/variables/-", value: { id: "decision_1", type: "continuous" } },
    ]);
    // The new row's name takes the focus.
    await waitFor(() => expect(box("Name of decision 1")).toHaveFocus());
    await user.clear(box("Name of decision 1"));
    await user.type(box("Name of decision 1"), "chairs{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/variables/0/id", value: "chairs" },
    ]);
    await user.selectOptions(screen.getByRole("combobox", { name: "Kind of chairs" }), "integer");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/variables/0/type", value: "integer" },
    ]);
    await user.type(box("Lower bound of chairs"), "0{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_path", path: "/variables/0/lower", value: 0 }]);
    await user.type(box("Coefficient of chairs in the goal"), "45{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/objective/linear/chairs", value: 45 },
    ]);
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Maximize or minimize" }),
      "minimize",
    );
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/objective/sense", value: "minimize" },
    ]);
  });

  it("adds a limit and edits its coefficient, how it must hold and its limit", {
    timeout: 20_000,
  }, async () => {
    const model = plan();
    model.variables = [{ id: "chairs", type: "continuous" }];
    const { fake, service, toolbar, user } = renderPlan(model);
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Add limit" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      {
        edit: "set_path",
        path: "/constraints/-",
        value: { id: "limit_1", linear: {}, op: "<=", rhs: 0 },
      },
    ]);
    await user.type(box("Coefficient of chairs in limit_1"), "5{Enter}");
    await settled(toolbar);
    await user.selectOptions(screen.getByRole("combobox", { name: "How limit_1 must hold" }), ">=");
    await settled(toolbar);
    await user.clear(box("Limit of limit_1"));
    await user.type(box("Limit of limit_1"), "400{Enter}");
    await settled(toolbar);
    expect(service.model.constraints).toEqual([
      { id: "limit_1", linear: { chairs: 5 }, op: ">=", rhs: 400 },
    ]);
  });

  it("clears an optional field, renames and removes with the coefficients, and undoes", {
    timeout: 20_000,
  }, async () => {
    const { fake, service, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    await user.clear(box("Lower bound of chairs"));
    await user.tab();
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/variables/0/lower" }]);
    await user.clear(box("Name of decision 1"));
    await user.type(box("Name of decision 1"), "seats{Enter}");
    await settled(toolbar);
    expect(service.model.objective).toEqual({
      sense: "maximize",
      linear: { seats: 45, tables: 80 },
    });
    expect((service.model.constraints as { linear: unknown }[])[0]?.linear).toEqual({
      seats: 5,
      tables: 20,
    });
    await user.click(screen.getByRole("button", { name: "Remove decision seats" }));
    await settled(toolbar);
    expect((service.model.variables as { id: string }[]).map((item) => item.id)).toEqual([
      "tables",
    ]);
    expect(service.model.objective).toEqual({ sense: "maximize", linear: { tables: 80 } });
    await user.click(screen.getByRole("button", { name: "Remove limit wood" }));
    await settled(toolbar);
    expect((service.model.constraints as { id: string }[]).map((item) => item.id)).toEqual([
      "labour",
    ]);
    await user.click(within(toolbar).getByRole("button", { name: "Undo: remove wood" }));
    await settled(toolbar);
    expect(service.model.constraints).toHaveLength(2);
  });

  it("shows the service's issues at the field their path names, and from the problems list", async () => {
    const issue: Issue = {
      code: "E175",
      severity: "error",
      component: null,
      path: "/constraints/0/linear/desks",
      message: "'desks' names no variable.",
      hint: null,
    };
    const typeIssue: Issue = {
      code: "E120",
      severity: "error",
      component: null,
      path: "/variables/0/type",
      message: "'type' must be continuous, integer or binary.",
      hint: null,
    };
    const model = mix();
    model.variables = [
      { id: "chairs", type: "real" },
      { id: "tables", type: "continuous", lower: 0 },
    ];
    model.constraints = [
      { id: "wood", linear: { chairs: 5, tables: 20, desks: 1 }, op: "<=", rhs: 400 },
    ];
    const { toolbar, user } = renderPlan(model, () => [typeIssue, issue]);
    await settled(toolbar);
    const kind = screen.getByRole("combobox", { name: "Kind of chairs" });
    expect(kind).toHaveValue("real");
    expect(kind.closest("td")).toHaveTextContent(
      "E120 'type' must be continuous, integer or binary.",
    );
    // A coefficient for no decision has no field: it shows under its row.
    expect(box("Name of limit 1").closest("tr")?.nextElementSibling).toHaveTextContent(
      "E175 'desks' names no variable.",
    );
    expect(within(toolbar).getByText("2 errors. Fix them to run.")).toBeVisible();
    const problems = screen.getByRole("region", { name: "Problems" });
    await user.click(within(problems).getByRole("button", { name: /E175/ }));
    await waitFor(() => expect(box("Name of limit 1")).toHaveFocus());
  });

  it("refuses a commit while a write awaits its answer, and says so", async () => {
    const { fake, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Add limit" }));
    await user.clear(box("Limit of wood"));
    await user.type(box("Limit of wood"), "500{Enter}");
    expect(screen.getByText(WAIT)).toBeVisible();
    expect(box("Limit of wood")).toHaveValue("400");
    release();
    await settled(toolbar);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
  });
});

describe("the solver's limits (issue 416)", () => {
  it("sets the time limit and the gap limit, and clears one", { timeout: 15_000 }, async () => {
    const { fake, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    expect(screen.getByRole("heading", { name: /Solver limits/ })).toBeVisible();
    await user.type(box("Time limit (optional)"), "10 min{Enter}");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([
        { edit: "set_path", path: "/solver", value: { time_limit: "10 min" } },
      ]),
    );
    await settled(toolbar);
    await user.type(box("Gap limit (optional)"), "0.01{Enter}");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([{ edit: "set_path", path: "/solver/mip_gap", value: 0.01 }]),
    );
    await settled(toolbar);
    await user.clear(box("Time limit (optional)"));
    await user.type(box("Time limit (optional)"), "{Enter}");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/solver/time_limit" }]),
    );
  });
});

describe("the Diagram view", () => {
  it("draws decision cards linked to the goal and limits by their coefficients", async () => {
    const { toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    expect(screen.getByRole("button", { name: "chairs decision, continuous ≥ 0" })).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Goal Maximize 45 × chairs + 80 × tables" }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "wood 5 × chairs + 20 × tables ≤ 400" }),
    ).toBeVisible();
    expect(document.querySelectorAll(".plan-line")).toHaveLength(6);
    expect(
      [...document.querySelectorAll(".plan-line-text")].map((label) => label.textContent),
    ).toEqual(["45", "80", "5", "20", "10", "15"]);
    await user.click(screen.getByRole("button", { name: /^labour/ }));
    await waitFor(() => expect(box("Name of limit 2")).toHaveFocus());
  });
});

describe("a plan with nothing to decide (#80, D2)", () => {
  const empty: Issue = {
    code: "E179",
    severity: "error",
    component: null,
    path: "/variables",
    message: "The plan has no decisions: 'variables' is empty, so there is nothing to choose.",
    hint: "Add a variable to 'variables', a quantity the optimizer chooses.",
  };
  const loose: Issue = {
    code: "E179",
    severity: "error",
    component: null,
    path: "/constraints/0/linear",
    message: "The constraint 'wood' has an empty 'linear', so it limits no variable.",
    hint: null,
  };

  it("warns on the plan and on its goal and limit cards, with the message as the tooltip", async () => {
    const model = plan();
    model.constraints = [{ id: "wood", linear: {}, op: "<=", rhs: 400 }];
    const { toolbar, user } = renderPlan(model, () => [empty, loose]);
    await settled(toolbar);
    const heading = screen.getByRole("heading", { name: /^Plan: decisions, a goal and limits/ });
    // The plan's own mark lists every E179: no decisions, and the limit with no coefficient.
    const both = `${empty.message}\n${loose.message}`;
    const warning = within(heading.parentElement as HTMLElement).getByRole("img", {
      name: `Warning: ${both}`,
    });
    expect(warning).toHaveAttribute("title", both);
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    const goal = screen.getByRole("button", { name: /^Goal/ });
    expect(goal).toHaveAttribute("title", empty.message);
    expect(goal.querySelector(".badge-warning")).not.toBeNull();
    const wood = screen.getByRole("button", { name: /^wood/ });
    expect(wood).toHaveAttribute("title", `${empty.message}\n${loose.message}`);
  });

  it("warns on the plan when only a limit has no coefficient (review of pull request 167)", async () => {
    const model = mix();
    model.constraints = [{ id: "wood", linear: {}, op: "<=", rhs: 400 }];
    const { toolbar, user } = renderPlan(model, () => [loose]);
    await settled(toolbar);
    const heading = screen.getByRole("heading", { name: /^Plan: decisions, a goal and limits/ });
    expect(
      within(heading.parentElement as HTMLElement).getByRole("img", {
        name: `Warning: ${loose.message}`,
      }),
    ).toHaveAttribute("title", loose.message);
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    expect(screen.getByRole("button", { name: /^wood/ })).toHaveAttribute("title", loose.message);
    expect(screen.getByRole("button", { name: /^Goal/ })).not.toHaveAttribute("title");
  });

  it("draws no warning on a plan that has decisions", async () => {
    const { toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    expect(screen.queryByRole("img", { name: /^Warning:/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    expect(screen.getByRole("button", { name: /^Goal/ })).not.toHaveAttribute("title");
    expect(document.querySelector(".plan-card .badge-warning")).toBeNull();
  });
});

/** The transport plan of spec 2 "Indexed problems" (format 0.2; AKS-123), as written. */
function transport(): Model {
  return {
    ...plan(),
    format_version: "0.2",
    sets: {
      depots: ["north", "centre", "south"],
      customers: ["city", "harbour", "park", "market"],
    },
    tables: {
      supply: { over: ["depots"], values: { north: 300, centre: 200, south: 250 } },
      demand: { over: ["customers"], values: { city: 180, harbour: 220, park: 150, market: 170 } },
      cost: {
        over: ["depots", "customers"],
        values: {
          north: { city: 4, harbour: 6, park: 9, market: 5 },
          centre: { city: 7, harbour: 3, park: 5, market: 8 },
          south: { city: 6, harbour: 8, park: 4, market: 3 },
        },
      },
    },
    variables: [{ id: "ship", type: "continuous", lower: 0, over: ["depots", "customers"] }],
    objective: {
      sense: "minimize",
      terms: [{ variable: "ship", coefficient: { $table: "cost" } }],
    },
    constraints: [
      {
        id: "supply",
        for: ["depots"],
        terms: [{ variable: "ship" }],
        op: "<=",
        rhs: { $table: "supply" },
      },
      {
        id: "demand",
        for: ["customers"],
        terms: [{ variable: "ship" }],
        op: ">=",
        rhs: { $table: "demand" },
      },
    ],
  };
}

describe("an indexed plan (AKS-123)", () => {
  it("opens in the Table view as written, says it is indexed, and edits what it can", {
    timeout: 15_000,
  }, async () => {
    const { fake, toolbar, user } = renderPlan(transport());
    expect(await screen.findByTestId("indexed-notice")).toHaveTextContent("This plan is indexed");
    expect(box("Name of decision 1")).toHaveValue("ship");
    expect(screen.getByText("one for each depots × customers")).toBeVisible();
    expect(
      screen.getByText(
        "Minimize Σ over depots, customers cost[depots, customers] × ship[depots, customers]",
      ),
    ).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Reads as" })).toBeVisible();
    expect(
      screen.getByText(
        "For each depots: Σ over customers ship[depots, customers] ≤ supply[depots]",
      ),
    ).toBeVisible();
    expect(screen.getByText("table supply")).toBeVisible();
    // An indexed decision has no coefficient field: its coefficients are its terms.
    expect(screen.queryByRole("textbox", { name: "Coefficient of ship in the goal" })).toBeNull();
    expect(screen.queryByRole("textbox", { name: "Limit of supply" })).toBeNull();
    await settled(toolbar);
    // A field it shows still edits: the bound of `ship`.
    await user.clear(box("Upper bound of ship"));
    await user.type(box("Upper bound of ship"), "500{Enter}");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([
        { edit: "set_path", path: "/variables/0/upper", value: 500 },
      ]),
    );
  });

  it("draws the Diagram view with a line per term", async () => {
    const { toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    expect(
      screen.getByRole("button", {
        name: "ship decision, continuous ≥ 0, one for each depots × customers",
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", {
        name: "demand For each customers: Σ over depots ship[depots, customers] ≥ demand[customers]",
      }),
    ).toBeVisible();
    expect(
      [...document.querySelectorAll(".plan-line-text")].map((label) => label.textContent),
    ).toEqual(["cost", "1", "1"]);
  });

  it("renames, adds and removes a set's member as one batch each (issue 118)", {
    timeout: 15_000,
  }, async () => {
    const { fake, toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    const sets = within(screen.getByRole("region", { name: /^Sets/ }));
    // Renaming a depot renames it in place, with every table over depots, in one batch.
    await user.clear(sets.getByRole("textbox", { name: "Member 1 of depots" }));
    await user.type(sets.getByRole("textbox", { name: "Member 1 of depots" }), "hill{Enter}");
    await waitFor(() =>
      expect((lastEdits(fake) as { path: string }[]).map((edit) => edit.path)).toEqual([
        "/sets/depots",
        "/tables/supply/values",
        "/tables/cost/values",
      ]),
    );
    await settled(toolbar);
    expect(sets.getByRole("textbox", { name: "Member 1 of depots" })).toHaveValue("hill");
    expect(
      within(toolbar).getByRole("button", { name: "Undo: rename north to hill in depots" }),
    ).toBeVisible();
    // A name the set has already is refused, with a notice, and nothing is sent.
    const sent = fake.requested("POST", `/v1/projects/${PID}/model/edits`).length;
    await user.clear(sets.getByRole("textbox", { name: "Member 2 of depots" }));
    await user.type(sets.getByRole("textbox", { name: "Member 2 of depots" }), "south{Enter}");
    expect(await screen.findByText("depots already has a member south.")).toBeVisible();
    expect(fake.requested("POST", `/v1/projects/${PID}/model/edits`)).toHaveLength(sent);
    // A new customer adds its cells to every table over customers, and says which.
    await user.type(sets.getByRole("textbox", { name: "New member of customers" }), "airport");
    await user.click(sets.getAllByRole("button", { name: "Add member" })[1] as HTMLElement);
    expect(
      await screen.findByText(
        "airport added to customers: demand and cost gained cells for it, set to 0. Fill them in.",
      ),
    ).toBeVisible();
    await settled(toolbar);
    await user.click(sets.getByRole("button", { name: "Remove city from customers" }));
    await waitFor(() =>
      expect((lastEdits(fake) as { path: string }[])[0]).toEqual({
        edit: "set_path",
        path: "/sets/customers",
        value: ["harbour", "park", "market", "airport"],
      }),
    );
  });

  it("edits a table's cell alone, and takes a bound from a table over the decision's sets", {
    timeout: 15_000,
  }, async () => {
    const { fake, toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    const tables = within(screen.getByRole("region", { name: /^Tables/ }));
    expect(tables.getByRole("table", { name: "cost over depots × customers" })).toBeVisible();
    await user.clear(tables.getByRole("textbox", { name: "cost north, city" }));
    await user.type(tables.getByRole("textbox", { name: "cost north, city" }), "4.5{Enter}");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([
        { edit: "set_path", path: "/tables/cost/values/north/city", value: 4.5 },
      ]),
    );
    await settled(toolbar);
    // A bound from a table: every table over the decision's sets is offered.
    const from = screen.getByRole("combobox", { name: "Upper bound of ship from" });
    expect([...from.querySelectorAll("option")].map((option) => option.textContent)).toEqual([
      "A number",
      "Table supply",
      "Table demand",
      "Table cost",
    ]);
    await user.selectOptions(from, "cost");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([
        { edit: "set_path", path: "/variables/0/upper", value: { $table: "cost" } },
      ]),
    );
    await settled(toolbar);
    expect(screen.queryByRole("textbox", { name: "Upper bound of ship" })).toBeNull();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Upper bound of ship from" }),
      "",
    );
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/variables/0/upper" }]),
    );
  });

  it("opens a flat plan without the notice", async () => {
    const { toolbar } = renderPlan(mix());
    await settled(toolbar);
    expect(screen.queryByTestId("indexed-notice")).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Reads as" })).toBeNull();
  });
});

function hs71(): Model {
  const v = (name: string) => ({ variable: name });
  return {
    ...plan(),
    format_version: "0.5",
    variables: ["x1", "x2", "x3", "x4"].map((id) => ({
      id,
      type: "continuous",
      lower: 1,
      upper: 5,
    })),
    objective: {
      sense: "minimize",
      expression: {
        sum: [{ product: [v("x1"), v("x4"), { sum: [v("x1"), v("x2"), v("x3")] }] }, v("x3")],
      },
    },
    constraints: [
      {
        id: "product",
        expression: { product: [v("x1"), v("x2"), v("x3"), v("x4")] },
        op: ">=",
        rhs: 25,
      },
    ],
    run: { target: "local", fidelity: "standard", engine: "scip" },
  } as Model;
}

describe("a nonlinear plan (issue 414)", () => {
  it("reads its goal and limits out and says they are expressions", async () => {
    const { toolbar } = renderPlan(hs71());
    expect(await screen.findByTestId("nonlinear-notice")).toHaveTextContent(
      "This plan is nonlinear",
    );
    expect(screen.queryByText(/no decision has a coefficient yet/)).toBeNull();
    expect(screen.getByText("Minimize x1 × x4 × (x1 + x2 + x3) + x3")).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Reads as" })).toBeVisible();
    expect(screen.getByText("x1 × x2 × x3 × x4 ≥ 25")).toBeVisible();
    expect(screen.getByRole("combobox", { name: "How product must hold" })).toHaveValue(">=");
    expect(box("Limit of product")).toHaveValue("25");
    await settled(toolbar);
  });

  it("opens a linear plan without the notice", async () => {
    const { toolbar } = renderPlan(mix());
    await settled(toolbar);
    expect(screen.queryByTestId("nonlinear-notice")).toBeNull();
  });
});

describe("an outside change to a plan", () => {
  it("names the client and marks the rows, with Accept and Reject", async () => {
    const { fake, service, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    service.outsideWrite((model) => {
      (model.variables as unknown[]).push({ id: "stools", type: "integer" });
      model.constraints = (model.constraints as { id: string }[]).filter(
        (item) => item.id !== "labour",
      );
      (model.objective as { sense: string }).sense = "minimize";
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    expect(await screen.findByText(/The model was changed by an assistant \(mcp\)/)).toBeVisible();
    expect(within(toolbar).getByRole("button", { name: "3 changes to review" })).toBeVisible();
    expect(box("Name of decision 3").closest("tr")).toHaveClass("mark-added");
    expect(screen.getByRole("region", { name: /^Goal/ })).toHaveClass("mark-changed");
    const list = screen.getByRole("region", { name: "3 changes to review" });
    expect(within(list).getByText("Removed: limit labour")).toBeVisible();
    await user.click(
      within(list).getByRole("button", { name: "Reject the change to limit labour" }),
    );
    await settled(toolbar);
    expect((service.model.constraints as { id: string }[]).map((item) => item.id)).toEqual([
      "wood",
      "labour",
    ]);
    await user.click(within(list).getByRole("button", { name: "Accept the change to the goal" }));
    expect(within(toolbar).getByRole("button", { name: "1 change to review" })).toBeVisible();
  });
});

describe("names Object.prototype also has (review of PR #46)", () => {
  function odd(): Model {
    return JSON.parse(`{
      "format_version": "0.1", "meta": {"name": "Odd"}, "domain": "optimization",
      "variables": [
        {"id": "constructor", "type": "continuous"}, {"id": "__proto__", "type": "continuous"},
        {"id": "toString", "type": "continuous"}, {"id": "hasOwnProperty", "type": "continuous"}
      ],
      "objective": {"sense": "maximize", "linear": {"toString": 3}},
      "constraints": [{"id": "cap", "linear": {"__proto__": 2}, "op": "<=", "rhs": 9}]
    }`) as Model;
  }

  it("shows, sets and removes decisions and coefficients by those names", {
    timeout: 20_000,
  }, async () => {
    const { fake, service, toolbar, user } = renderPlan(odd());
    await settled(toolbar);
    expect(box("Coefficient of constructor in the goal")).toHaveValue("");
    expect(box("Coefficient of toString in the goal")).toHaveValue("3");
    expect(box("Coefficient of __proto__ in cap")).toHaveValue("2");
    expect(box("Coefficient of hasOwnProperty in cap")).toHaveValue("");
    await user.type(box("Coefficient of hasOwnProperty in the goal"), "5{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/objective/linear/hasOwnProperty", value: 5 },
    ]);
    expect(
      Object.hasOwn((service.model.objective as { linear: object }).linear, "hasOwnProperty"),
    ).toBe(true);
    // No coefficient anywhere: only the decision goes.
    await user.click(screen.getByRole("button", { name: "Remove decision constructor" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/variables/0" }]);
    // A coefficient in a limit goes with its decision.
    await user.click(screen.getByRole("button", { name: "Remove decision __proto__" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_path", path: "/variables/0" },
      { edit: "remove_path", path: "/constraints/0/linear/__proto__" },
    ]);
    expect((service.model.variables as { id: string }[]).map((item) => item.id)).toEqual([
      "toString",
      "hasOwnProperty",
    ]);
  });

  it("marks and rejects another client's change to such a coefficient", async () => {
    const { fake, service, toolbar, user } = renderPlan(odd());
    await settled(toolbar);
    service.outsideWrite((model) => {
      Object.defineProperty((model.objective as { linear: object }).linear, "constructor", {
        value: 7,
        enumerable: true,
        writable: true,
        configurable: true,
      });
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    const list = await screen.findByRole("region", { name: "1 change to review" });
    expect(list).toHaveTextContent("Changed: the goal (constructor of linear: (none) → 7)");
    await user.click(within(list).getByRole("button", { name: "Reject the change to the goal" }));
    await settled(toolbar);
    expect((service.model.objective as { linear: object }).linear).toEqual({ toString: 3 });
    expect(screen.queryByRole("region", { name: /to review/ })).toBeNull();
  });
});
