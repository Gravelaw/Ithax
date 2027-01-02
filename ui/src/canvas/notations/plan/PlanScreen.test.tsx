/**
 * The Canvas screen of an optimization model (spec 3 "Canvas behaviour", Optimization
 * models; `docs/design/wireframes/09-optimization.svg`), against the fake service.
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Issue, Model, Project } from "../../../api/types";
import { SettingsProvider } from "../../../settings/SettingsContext";
import { ModelService, PID } from "../../../test/fakeModel";
import { FakeService, SETTINGS } from "../../../test/fakes";
import { CanvasScreen, WAIT } from "../../CanvasScreen";
import { own } from "../../own";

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
  problem: null,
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

describe("cells pasted from a spreadsheet (issue 822)", () => {
  it("fill the table in one step that Undo takes back, and a block too wide is told", async () => {
    const { fake, toolbar, user } = renderPlan(mix());
    await user.click(await screen.findByRole("textbox", { name: "Coefficient of chairs in wood" }));
    await user.paste("1\t2\n3\t4\n5\t6\n");
    await settled(toolbar);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    expect(box("Coefficient of chairs in wood")).toHaveValue("1");
    expect(box("Coefficient of tables in labour")).toHaveValue("4");
    expect(box("Coefficient of tables in limit_1")).toHaveValue("6");
    await user.click(
      within(toolbar).getByRole("button", { name: /Undo.*paste 6 cells into the limits/ }),
    );
    await waitFor(() => expect(box("Coefficient of tables in labour")).toHaveValue("15"));
    expect(screen.queryByRole("textbox", { name: "Coefficient of tables in limit_1" })).toBeNull();
    await user.click(box("Limit of wood"));
    await user.paste("1\t2");
    expect(screen.getByText(/Nothing was pasted: the block is 2 columns wide/)).toBeVisible();
    // What was typed before a block is pasted is not committed over it; a refused one keeps it.
    const wood = "Coefficient of chairs in wood";
    await user.clear(box(wood));
    await user.paste("1\t2\n3\t4");
    await settled(toolbar);
    const writes = fake.requested("POST", EDITS).length;
    await user.tab();
    await settled(toolbar);
    expect(fake.requested("POST", EDITS)).toHaveLength(writes);
    expect(box(wood)).toHaveValue("1");
    await user.clear(box("Limit of wood"));
    await user.type(box("Limit of wood"), "7");
    await user.paste("1\t2");
    expect(box("Limit of wood")).toHaveValue("7");
    // One cell is the box's own.
    await user.clear(box("Limit of wood"));
    await user.paste("500");
    expect(box("Limit of wood")).toHaveValue("500");
  });
});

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
    fireEvent.click(within(toolbar).getByRole("button", { name: "Run options" }));
    expect(within(toolbar).getByRole("group")).toHaveTextContent("Runs go on this computer.");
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
      {
        edit: "set_path",
        path: "/variables/-",
        value: { id: "decision_1", type: "continuous", lower: 0 },
      },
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
    expect(box("Lower bound of chairs")).toHaveValue("0");
    expect(box("Upper bound of chairs")).toHaveAttribute("placeholder", "no limit");
    await user.clear(box("Lower bound of chairs"));
    await user.type(box("Lower bound of chairs"), "5{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_path", path: "/variables/0/lower", value: 5 }]);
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
    expect(kind.closest("td")).toHaveTextContent("'type' must be continuous, integer or binary.");
    // A coefficient for no decision has no field: it shows under its row.
    expect(box("Name of limit 1").closest("tr")?.nextElementSibling).toHaveTextContent(
      "The limit wood counts desks, which is not a decision.",
    );
    expect(within(toolbar).getByText("2 errors. Fix them to run.")).toBeVisible();
    const problems = screen.getByRole("region", { name: "Problems" });
    await user.click(within(problems).getByRole("button", { name: /counts desks/ }));
    await waitFor(() => expect(box("Name of limit 1")).toHaveFocus());
  });

  it("refuses a button while a write awaits its answer, and says so", async () => {
    const { fake, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Add limit" }));
    await user.click(screen.getByRole("button", { name: "Remove limit wood" }));
    expect(screen.getByText(WAIT)).toBeVisible();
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
  const NONE = "The plan has no decisions, so there is nothing to choose.";
  const LOOSE = "The limit wood counts no decision, so it limits nothing.";
  const loose: Issue = {
    code: "E179",
    severity: "error",
    component: null,
    path: "/constraints/0/linear",
    message: "The constraint 'wood' has an empty 'linear', so it limits no variable.",
    hint: null,
  };

  it("shows a guide and no issue while there is no decision, until Run is pressed", async () => {
    const model = plan();
    model.variables = [];
    model.constraints = [{ id: "wood", linear: {}, op: "<=", rhs: 400 }];
    const { fake, toolbar, user } = renderPlan(model, () => [empty, loose]);
    await settled(toolbar);
    expect(screen.getByRole("note", { name: "An empty plan" })).toHaveTextContent(
      "Start with a decision",
    );
    expect(screen.getByText("No problems")).toBeInTheDocument();
    expect(screen.queryByText("To fill in")).toBeNull();
    expect(within(toolbar).getByText("Add a decision to run.")).toBeVisible();
    await user.click(within(toolbar).getByRole("button", { name: "Run" }));
    expect(fake.requested("POST", `/v1/projects/${PID}/runs`)).toHaveLength(0);
    expect(await screen.findByText("2 to fill in")).toBeVisible();
    await waitFor(() => expect(screen.getByRole("button", { name: "Add decision" })).toHaveFocus());
    const problems = screen.getByRole("region", { name: "Problems" });
    expect(problems).toHaveTextContent(NONE);
    expect(problems).toHaveTextContent(LOOSE);
  });

  it("asks for the numbers of a limit on nothing, and leads to the first", async () => {
    const model = mix();
    model.constraints = [{ id: "wood", linear: {}, op: "<=", rhs: 400 }];
    const { toolbar, user } = renderPlan(model, () => [loose]);
    await settled(toolbar);
    expect(screen.queryByRole("note", { name: "An empty plan" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    const wood = screen.getByRole("button", { name: /^To fill in wood/ });
    expect(wood).toHaveAttribute("title", LOOSE);
    expect(screen.getByRole("button", { name: /^Goal/ })).not.toHaveAttribute("title");
    const reason = { name: "1 limit to fill in before you can run." };
    await user.click(within(toolbar).getByRole("button", reason));
    const [first] = await screen.findAllByRole("textbox", { name: /^Coefficient of .* in wood$/ });
    await waitFor(() => expect(first).toHaveFocus());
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

describe("a plan's parameters and scenarios (issue 835)", () => {
  it("are added, named and given values beside the plan", { timeout: 15_000 }, async () => {
    const { fake, toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Add parameter" }));
    await user.clear(await screen.findByRole("textbox", { name: "Name of parameter 1" }));
    await user.type(box("Name of parameter 1"), "growth{Enter}");
    await screen.findByRole("textbox", { name: "Value of growth" });
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Kind of parameter growth" }),
      "integer",
    );
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([{ edit: "set_parameter", id: "growth", type: "integer" }]),
    );
    await user.clear(box("Limit of supply"));
    await user.type(box("Limit of supply"), "supply * growth{Enter}");
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([
        {
          edit: "set_path",
          path: "/constraints/0/rhs",
          value: { product: [{ $table: "supply" }, { $param: "growth" }] },
        },
      ]),
    );
    expect(box("Limit of supply")).toHaveValue("supply * growth");
    expect(screen.getByText(/ ≤ supply\[depots\] × growth$/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Add scenario" }));
    await user.type(
      await screen.findByRole("textbox", { name: "growth in scenario_1" }),
      "2{Enter}",
    );
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([
        { edit: "set_path", path: "/scenarios/0/set/growth", value: 2 },
      ]),
    );
    await user.click(screen.getByRole("button", { name: "Remove scenario scenario_1" }));
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/scenarios/0" }]),
    );
    await user.click(screen.getByRole("button", { name: "Remove parameter growth" }));
    await waitFor(() =>
      expect(lastEdits(fake)).toEqual([{ edit: "remove_parameter", id: "growth" }]),
    );
  });
});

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
    expect(screen.getByRole("textbox", { name: "Limit of supply" })).toHaveValue("supply");
    // An indexed decision has no coefficient field: its coefficients are its terms.
    expect(screen.queryByRole("textbox", { name: "Coefficient of ship in the goal" })).toBeNull();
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

  it("changes a table's number, and names what waits its turn by its members", async () => {
    const { fake, toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    await user.clear(box("cost for north, park"));
    await user.type(box("cost for north, park"), "8{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/tables/cost/values/north/park", value: 8 },
    ]);
    // A cell left while a member is renamed goes to the member under its new name.
    const release = fake.holdWrites();
    await user.clear(box("Name of member 1 of depots"));
    await user.type(box("Name of member 1 of depots"), "New Harbour{Enter}");
    await user.clear(box("supply for north"));
    await user.type(box("supply for north"), "310{Enter}");
    release();
    await waitFor(() => expect(box("supply for new_harbour")).toHaveValue("310"));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/tables/supply/values/new_harbour", value: 310 },
    ]);
    expect(box("cost for new_harbour, park")).toHaveValue("8");
    await user.click(within(toolbar).getByRole("button", { name: /^Undo/ }));
    await settled(toolbar);
    await user.click(
      within(toolbar).getByRole("button", { name: /Undo.*rename north to new_harbour/ }),
    );
    await waitFor(() => expect(box("cost for north, park")).toHaveValue("8"));
  });

  it("adds a member with its numbers to fill in, removes one, and refuses a name taken", async () => {
    const { toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Add to customers" }));
    await waitFor(() => expect(box("Name of member 5 of customers")).toHaveFocus());
    expect(box("cost for south, customer_5")).toHaveAttribute("placeholder", "to fill in");
    expect(screen.getByText("3 to fill in")).toBeVisible();
    await user.clear(box("Name of member 5 of customers"));
    await user.type(box("Name of member 5 of customers"), "Park{Enter}");
    expect(
      screen.getByText(
        'Not saved: Name of member 5 of customers, "Park". Another member of customers is called park.',
      ),
    ).toBeVisible();
    expect(box("Name of member 5 of customers")).toHaveValue("customer_5");
    await user.click(screen.getByRole("button", { name: "Remove customer_5 from customers" }));
    await settled(toolbar);
    expect(screen.queryByText("3 to fill in")).toBeNull();
    // The focus goes to the member that is left, and a block goes only where a name has it.
    await waitFor(() => expect(box("Name of member 4 of customers")).toHaveFocus());
    act(() => screen.getByRole("button", { name: "Remove park from customers" }).focus());
    await user.paste("alpha\nbeta");
    expect(box("Name of member 1 of customers")).toHaveValue("city");
    expect(screen.queryByRole("textbox", { name: "Name of member 5 of customers" })).toBeNull();
  });

  it("opens the first empty number from the reason that Run waits", async () => {
    const model = transport() as { tables: { cost: { values: { centre: object } } } } & Model;
    model.tables.cost.values.centre = { city: 7, harbour: 3, market: 8 };
    const missing: Issue = {
      code: "E177",
      severity: "error",
      component: null,
      path: "/tables/cost/values/centre",
      message: "In table 'cost', 'centre' has no value for 'park' of the set 'customers'.",
      hint: "",
    };
    const { toolbar, user } = renderPlan(model, () => [missing]);
    await settled(toolbar);
    expect(screen.getByText("The table cost has no number for centre, park.")).toBeVisible();
    await user.click(screen.getByText("The table cost has no number for centre, park."));
    await waitFor(() => expect(box("cost for centre, park")).toHaveFocus());
  });

  it("draws a page of a large table, and finds a member of it", async () => {
    const names = Array.from({ length: 60 }, (_, at) => `town_${at + 1}`);
    const values = Object.fromEntries(
      names.map((from) => [from, Object.fromEntries(names.map((to, at) => [to, at]))]),
    );
    const model = {
      ...transport(),
      sets: { towns: names, to: { alias: "towns" }, depots: ["north"], customers: ["city"] },
      tables: { ...(transport().tables as object), way: { over: ["towns", "to"], values } },
    } as unknown as Model;
    const { toolbar, user } = renderPlan(model);
    await settled(toolbar);
    expect(screen.getByText("the members of towns")).toBeVisible();
    const cells = () => screen.getAllByRole("textbox", { name: /^way for/ });
    expect(cells()).toHaveLength(250);
    await user.click(screen.getByRole("button", { name: "Next way columns" }));
    expect(box("way for town_1, town_11")).toHaveValue("10");
    // The rows that are found keep all their columns, and "Town 6" is town_6 as it is in a set.
    await user.type(screen.getByRole("searchbox", { name: "Find a row of way" }), "Town 60");
    await waitFor(() => expect(cells()).toHaveLength(10));
    // From the last page on, what is found is shown from its first.
    await user.clear(screen.getByRole("searchbox", { name: "Find a row of way" }));
    await user.click(screen.getByRole("button", { name: "Next way rows" }));
    await user.click(screen.getByRole("button", { name: "Next way rows" }));
    await user.type(screen.getByRole("searchbox", { name: "Find a row of way" }), "town");
    await waitFor(() => expect(box("way for town_1, town_11")).toBeVisible());
    await user.clear(screen.getByRole("searchbox", { name: "Find a row of way" }));
    await user.type(screen.getByRole("searchbox", { name: "Find a row of way" }), "Town 60");
    await waitFor(() => expect(cells()).toHaveLength(10));
    await user.type(screen.getByRole("searchbox", { name: "Find a column of way" }), "town_60");
    await waitFor(() => expect(cells()).toHaveLength(1));
    // What a block would fill is not what is seen then.
    await user.click(box("way for town_60, town_60"));
    await user.paste("1\t2");
    expect(screen.getByText(/only some members of way are shown/)).toBeVisible();
  });

  it("keeps a Find box that was typed in when its table gets short", async () => {
    const names = Array.from({ length: 26 }, (_, at) => `c${at}`);
    const values = Object.fromEntries(names.map((name, at) => [name, at]));
    const model = {
      ...transport(),
      sets: { ...(transport().sets as object), extra: names },
      tables: { ...(transport().tables as object), need: { over: ["extra"], values } },
    } as unknown as Model;
    const { toolbar, user } = renderPlan(model);
    await settled(toolbar);
    const cells = () => screen.getAllByRole("textbox", { name: /^need for/ });
    const find = () => screen.getByRole("searchbox", { name: "Find a row of need" });
    await user.type(find(), "C25.");
    await waitFor(() => expect(cells()).toHaveLength(1));
    if (screen.queryByRole("button", { name: "Remove c0 from extra" }) === null)
      await user.click(screen.getByText("the members of extra"));
    await user.click(screen.getByRole("button", { name: "Remove c0 from extra" }));
    await settled(toolbar);
    expect(cells()).toHaveLength(1);
    await user.clear(find());
    await waitFor(() => expect(cells()).toHaveLength(25));
    expect(find()).toHaveFocus();
    await user.type(find(), "...");
    await waitFor(() =>
      expect(screen.queryAllByRole("textbox", { name: /^need for/ })).toEqual([]),
    );
  });

  it("takes a decision's bound from a table over its sets", async () => {
    const { fake, toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    const choice = "Upper bound of ship: one number or a table";
    await user.selectOptions(screen.getByRole("combobox", { name: choice }), "from the table cost");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/variables/0/upper", value: { $table: "cost" } },
    ]);
    expect(screen.queryByRole("textbox", { name: "Upper bound of ship" })).toBeNull();
    await user.selectOptions(screen.getByRole("combobox", { name: choice }), "one number");
    await waitFor(() => expect(box("Upper bound of ship")).toHaveValue(""));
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
      "This plan has a formula, which the solver SCIP takes.",
    );
    expect(screen.queryByText(/no decision has a coefficient yet/)).toBeNull();
    expect(screen.getByText("Minimize x1 × x4 × (x1 + x2 + x3) + x3")).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Reads as" })).toBeVisible();
    expect(screen.getByText("x1 × x2 × x3 × x4 ≥ 25")).toBeVisible();
    expect(screen.getByRole("combobox", { name: "How product must hold" })).toHaveValue(">=");
    expect(box("Limit of product")).toHaveValue("25");
    expect(box("Formula of the goal")).toHaveValue("x1 * x4 * (x1 + x2 + x3) + x3");
    expect(box("Formula of product")).toHaveValue("x1 * x2 * x3 * x4");
    expect(screen.queryByRole("button", { name: "Solve with SCIP" })).toBeNull();
    await settled(toolbar);
  });

  it("takes a typed formula, points at what it cannot read, and offers SCIP (issue 853)", async () => {
    const { service, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    expect(screen.queryByRole("textbox", { name: "Formula of the goal" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Write a formula" }));
    const goal = await screen.findByRole("textbox", { name: "Formula of the goal" });
    await waitFor(() => expect(goal).toHaveFocus());

    await user.type(goal, "2 * chars^2{Enter}");
    expect(
      await screen.findByText(/Character 5: chars is no decision, parameter or table/),
    ).toBeVisible();
    expect(goal).toHaveValue("2 * chars^2");
    expect((goal as HTMLInputElement).selectionStart).toBe(4);
    expect(own(service.model.objective, "expression")).toBeUndefined();

    await user.clear(goal);
    await user.type(goal, "-0.1 * chairs^2{Enter}");
    await settled(toolbar);
    expect(own(service.model.objective, "expression")).toEqual({
      product: [-0.1, { power: [{ variable: "chairs" }, 2] }],
    });
    await user.click(screen.getByRole("button", { name: "Solve with SCIP" }));
    await settled(toolbar);
    expect(own(service.model.run, "engine")).toBe("scip");
    expect(screen.queryByRole("button", { name: "Solve with SCIP" })).toBeNull();

    const limit = screen.getAllByRole("textbox", { name: /^Formula of (?!the goal)/ })[0];
    await user.type(limit as HTMLElement, "sqrt(tables){Enter}");
    await settled(toolbar);
    expect(own((service.model.constraints as unknown[])[0], "expression")).toEqual({
      sqrt: { variable: "tables" },
    });
    await user.clear(limit as HTMLElement);
    await user.tab();
    await settled(toolbar);
    expect(own((service.model.constraints as unknown[])[0], "expression")).toBeUndefined();
  });

  it("adds goals weighed against the first, and edits and removes them (issue 1160)", async () => {
    const { service, toolbar, user } = renderPlan(mix());
    await settled(toolbar);
    expect(screen.queryByRole("textbox", { name: "Steps along each goal" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Add another goal" }));
    await settled(toolbar);
    await user.clear(box("Name of goal 2"));
    await user.type(box("Name of goal 2"), "carbon{Enter}");
    await settled(toolbar);
    await user.type(box("Coefficient of chairs in carbon"), "3{Enter}");
    await settled(toolbar);
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Maximize or minimize carbon" }),
      "maximize",
    );
    await settled(toolbar);
    expect(screen.getByText("Maximize 3 × chairs")).toBeVisible();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "How the plans between are found" }),
      "weighted_sum",
    );
    await settled(toolbar);
    await user.clear(box("Steps along each goal"));
    await user.type(box("Steps along each goal"), "9{Enter}");
    await settled(toolbar);
    expect(service.model.trade_off).toEqual({
      method: "weighted_sum",
      points: 9,
      objectives: [{ id: "carbon", sense: "maximize", linear: { chairs: 3 } }],
    });
    await user.click(screen.getByRole("button", { name: "Remove goal carbon" }));
    await settled(toolbar);
    expect(service.model.trade_off).toBeUndefined();
  });

  it("writes a formula to its own goal while another's removal is saved (issue 1160)", async () => {
    const goal = (id: string) => ({ id, sense: "minimize", expression: { variable: "chairs" } });
    const { fake, service, toolbar, user } = renderPlan({
      ...mix(),
      trade_off: { method: "weighted_sum", objectives: [goal("aa"), goal("bb"), goal("cc")] },
    } as unknown as Model);
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove goal aa" }));
    await user.clear(box("Formula of bb"));
    await user.type(box("Formula of bb"), "chairs^3{Enter}");
    release();
    await settled(toolbar);
    expect(own(service.model.trade_off, "objectives")).toEqual([
      { ...goal("bb"), expression: { power: [{ variable: "chairs" }, 3] } },
      goal("cc"),
    ]);
  });

  it("offers a formula for a goal where the decisions are over a set (issue 1160)", async () => {
    const { toolbar } = renderPlan({
      ...mix(),
      sets: { shops: ["a", "b"] },
      variables: [{ id: "chairs", type: "continuous", lower: 0, over: ["shops"] }],
      objective: { sense: "maximize", linear: { "chairs[a]": 1 } },
      constraints: [],
      trade_off: {
        method: "weighted_sum",
        objectives: [{ id: "carbon", sense: "minimize", linear: { "chairs[a]": 3 } }],
      },
    } as unknown as Model);
    await settled(toolbar);
    expect(box("Formula of carbon")).toHaveValue("");
    expect(screen.getByText("Minimize 3 × chairs[a]")).toBeVisible();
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

describe("an outside change to an indexed plan", () => {
  it("is one change for each set and table, reviewed beside it", async () => {
    const { fake, service, toolbar, user } = renderPlan(transport());
    await settled(toolbar);
    service.outsideWrite((model) => {
      const { sets, tables } = model as unknown as {
        sets: { customers: string[] };
        tables: { demand: { values: Record<string, number> } };
      };
      sets.customers.push("mill");
      tables.demand.values.mill = 5;
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    const list = await screen.findByRole("region", { name: "2 changes to review" });
    expect(within(list).getByText(/set customers/)).toBeVisible();
    const accept = screen.getAllByRole("button", {
      name: "Accept the change to the table demand",
    });
    await user.click(accept[0] as HTMLElement);
    await user.click(
      screen.getAllByRole("button", {
        name: /^Reject the change to .*set customers/,
      })[0] as HTMLElement,
    );
    await waitFor(() => expect(box("Name of member 4 of customers")).toHaveValue("market"));
    expect(screen.queryByRole("textbox", { name: "Name of member 5 of customers" })).toBeNull();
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
