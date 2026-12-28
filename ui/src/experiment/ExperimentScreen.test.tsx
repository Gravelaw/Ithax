/**
 * The Experiment screen (spec 3 "Screens" 4; `docs/design/wireframes/04-experiment.svg`)
 * against the fake service: each control sends its model edit through the session, under
 * the Canvas's rules (one write at a time, drafts gone with the model shown, outside
 * changes reviewed).
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DomainDescription, Engine, Model, Project, Run, Settings } from "../api/types";
import { WAIT_MODEL } from "../canvas/ModelFrame";
import { learnDomains } from "../canvas/notations/registry";
import { RUN_WAIT } from "../canvas/Toolbar";
import { SettingsProvider } from "../settings/SettingsContext";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { errorBody, FakeService, issue, SETTINGS } from "../test/fakes";
import { aRun, lineSummary, RID } from "../test/runs";
import { ExperimentScreen } from "./ExperimentScreen";

const PROJECT: Project = {
  id: PID,
  name: "Coffee shop",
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
/** The process engine as `GET /v1/engines` lists it: it runs replications at the same time. */
const SIMPY: Engine = {
  name: "simpy",
  version: "4.1.2",
  domains: ["process"],
  component_types: [],
  hardware: [],
  parallel_modes: ["replications"],
  licence: "MIT",
  invocation: "in-process",
};
const EDITS = `/v1/projects/${PID}/model/edits`;
const MODEL = `/v1/projects/${PID}/model`;

function renderScreen(
  model: Model = coffeeShop(),
  options: { project?: Project | null; settings?: Settings; domains?: object } = {},
) {
  const fake = new FakeService().answer("GET /v1/engines", [SIMPY]);
  const service = new ModelService(fake, { model, revision: 1 });
  if (options.domains !== undefined) {
    fake.answer("GET /v1/schema", { "x-component-types": {}, "x-domains": options.domains });
  }
  const go = vi.fn();
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  render(
    <SettingsProvider
      client={client}
      initial={options.settings ?? SETTINGS}
      root={document.documentElement}
    >
      <ExperimentScreen
        client={client}
        project={options.project === undefined ? PROJECT : options.project}
        toolbar={toolbar}
        onGo={go}
      />
    </SettingsProvider>,
  );
  return { fake, service, go, toolbar, user: userEvent.setup() };
}

async function settled(toolbar: HTMLElement) {
  await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved"));
}

function lastEdits(fake: FakeService): unknown {
  const body = fake.requested("POST", EDITS).at(-1)?.body as { edits: unknown } | undefined;
  return body?.edits;
}

const box = (name: string) => screen.getByRole("textbox", { name });
const picker = (name: string) => screen.getByRole("combobox", { name });

describe("a model of a domain that an extension adds", () => {
  const TIDES: DomainDescription = {
    name: "tides",
    words: "tide table",
    engine: "moon",
    component_types: [],
    experiment_kind: { new: {}, stepped: false, deterministic: true, search: false },
    keys: ["components", "experiments"],
    model_measures: [],
  };
  const model = (): Model => ({ ...coffeeShop(), domain: "tides" });
  afterEach(() => learnDomains(undefined));

  it("shows only what an experiment of it may hold", async () => {
    renderScreen(model(), { domains: { tides: TIDES } });
    expect(await screen.findByRole("textbox", { name: "Run length" })).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Repeat runs" })).toBeNull();
    expect(screen.queryByRole("textbox", { name: "Settling-in time" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add objective" })).toBeNull();
    expect(screen.queryByText(/simulation-based optimization/)).toBeNull();
  });

  it("says that a model solved once has no experiments", async () => {
    renderScreen(model(), { domains: { tides: { ...TIDES, experiment_kind: null } } });
    expect(await screen.findByText(/it is solved once/)).toBeVisible();
  });

  it("shows no form on a guess when the service cannot describe it", async () => {
    const { fake } = renderScreen(model(), { domains: {} });
    cleanup();
    fake.answer("GET /v1/schema", errorBody("E187", "The service failed."), 500);
    render(
      <SettingsProvider client={fake.client()} initial={SETTINGS} root={document.documentElement}>
        <ExperimentScreen
          client={fake.client()}
          project={PROJECT}
          toolbar={document.createElement("div")}
          onGo={vi.fn()}
        />
      </SettingsProvider>,
    );
    expect(await screen.findByText("Something went wrong inside Ithax.")).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Run length" })).toBeNull();
  });
});

describe("the run settings of an experiment", () => {
  it("sets the coffee shop's base experiment from a new project's, field by field", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    expect(await screen.findByRole("heading", { name: "base" })).toBeVisible();
    await settled(toolbar);
    expect(box("Run length")).toHaveValue("8");
    expect(picker("Unit of Run length")).toHaveValue("h");
    await user.clear(box("Run length"));
    await user.type(box("Run length"), "200{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "base", length: "200 h" }]);
    // A unit chosen for a saved time rewrites it in that unit.
    await user.selectOptions(picker("Unit of Settling-in time"), "h");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "base", warmup: "0 h" }]);
    await user.clear(box("Settling-in time"));
    await user.type(box("Settling-in time"), "10{Enter}");
    await settled(toolbar);
    await user.type(box("Seed"), "12345{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "base", seed: 12345 }]);
    expect(service.model.experiments).toEqual([
      { id: "base", length: "200 h", warmup: "10 h", replications: 30, seed: 12345 },
    ]);
  });

  it("names each field in plain words, with its technical term", async () => {
    const { toolbar } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    expect(box("Repeat runs")).toHaveAccessibleDescription(/Replications/);
    expect(box("Settling-in time")).toHaveAccessibleDescription(/Warm-up/);
    expect(box("Sure of the likely range")).toHaveAccessibleDescription(/Confidence level/);
    expect(box("Seed")).toHaveAccessibleDescription(/Empty: chosen at random/);
  });

  it("writes numbers as numbers and other text as typed; clearing removes the field", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(box("Sure of the likely range"), "0.9{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "base", confidence: 0.9 }]);
    await user.clear(box("Repeat runs"));
    await user.type(box("Repeat runs"), "ten{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "base", replications: "ten" }]);
    // An empty time keeps the unit chosen until its number is committed.
    await user.selectOptions(picker("Unit of Record interval"), "min");
    expect(fake.requested("POST", EDITS)).toHaveLength(2);
    await user.type(box("Record interval"), "5{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_experiment", id: "base", record_interval: "5 min" },
    ]);
    // Clearing an optional field removes it with an edit (issue 262).
    await user.clear(box("Sure of the likely range"));
    await user.tab();
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_experiment_field", id: "base", field: "confidence" },
    ]);
    expect(service.model.experiments?.[0]).not.toHaveProperty("confidence");
    expect(
      within(toolbar).getByRole("button", { name: "Undo: clear confidence of experiment base" }),
    ).toBeEnabled();
    // A required field left empty sends nothing, and shows its saved value again.
    const writes = fake.requests.filter((request) => !request.path.endsWith("/validate")).length;
    await user.clear(box("Run length"));
    await user.tab();
    expect(box("Run length")).toHaveValue("8");
    expect(fake.requests.filter((request) => !request.path.endsWith("/validate"))).toHaveLength(
      writes,
    );
  });

  it("says what the results cover on the clock, for a model with shifts", async () => {
    const model = coffeeShop();
    model.experiments = [{ id: "base", length: "30 h", warmup: "6 h" }];
    model.components?.push({ id: "rota", type: "schedule", params: { target: "till" } });
    const { toolbar } = renderScreen(model);
    expect(await screen.findByRole("heading", { name: "base" })).toBeVisible();
    await settled(toolbar);
    expect(box("Run length")).toHaveAccessibleDescription(
      /On the clock: results from day 1, 6:00 to day 2, 6:00$/,
    );
  });

  it("shows a time of another form as text, and the service's issues at the field", async () => {
    const model = coffeeShop();
    model.experiments = [{ id: "base", length: "8 hours", replications: 1 }];
    const fake = new FakeService();
    new ModelService(fake, {
      model,
      revision: 1,
      validate: () => [
        issue("E141", "'8 hours' is not a quantity.", "/experiments/0/length"),
        issue("E170", "replications must be at least 2.", "/experiments/0/replications"),
      ],
    });
    const client = fake.client();
    const toolbar = document.createElement("div");
    render(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <ExperimentScreen client={client} project={PROJECT} toolbar={toolbar} onGo={vi.fn()} />
      </SettingsProvider>,
    );
    expect(await screen.findByText("'8 hours' is not a quantity.")).toBeVisible();
    expect(box("Run length")).toHaveValue("8 hours");
    expect(screen.queryByRole("combobox", { name: "Unit of Run length" })).toBeNull();
    expect(screen.getByText("replications must be at least 2.")).toBeVisible();
    expect(box("Repeat runs")).toHaveAttribute("aria-invalid", "true");
  });
});

describe("the experiments list", () => {
  it("adds, chooses and removes an experiment", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(box("New experiment id"), "long");
    await user.click(screen.getByRole("button", { name: "Add experiment" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "long" }]);
    expect(await screen.findByRole("heading", { name: "long" })).toBeVisible();
    expect(box("New experiment id")).toHaveValue("");
    // An id the model already has is not added over it.
    await user.type(box("New experiment id"), "long");
    await user.click(screen.getByRole("button", { name: "Add experiment" }));
    expect(screen.getByText("There is already an experiment named “long”.")).toBeVisible();
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "base" }));
    expect(screen.getByRole("heading", { name: "base" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Remove experiment base" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "remove_experiment", id: "base" }]);
    expect(service.model.experiments?.map((item) => item.id)).toEqual(["long"]);
    expect(screen.getByRole("heading", { name: "long" })).toBeVisible();
  });

  it("says so when the model has none", async () => {
    const model = coffeeShop();
    model.experiments = [];
    const { toolbar } = renderScreen(model);
    expect(await screen.findByText(/No experiments yet/)).toBeVisible();
    await settled(toolbar);
  });
});

describe("Run", () => {
  const RUNS = `/v1/projects/${PID}/runs`;

  it("starts the experiment shown and opens the Run monitor at it (issue 695)", async () => {
    const model = coffeeShop();
    model.experiments = [
      { id: "base", length: "8 h" },
      { id: "busy", length: "4 h" },
    ];
    const { fake, go, toolbar, user } = renderScreen(model);
    fake.on(`POST ${RUNS}`, () => ({ status: 202, body: { run_id: RID } }));
    await user.click(await screen.findByRole("button", { name: "busy" }));
    const run = within(toolbar).getByRole("button", { name: "Run" });
    await waitFor(() => expect(run).toHaveAttribute("aria-disabled", "false"));
    expect(run).toHaveAttribute("title", "Run experiment busy");
    await user.click(run);
    await waitFor(() =>
      expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: PID, runId: RID }),
    );
    expect(fake.requested("POST", RUNS).map((sent) => sent.body)).toEqual([
      { experiment_id: "busy" },
    ]);
  });

  it("waits for a model without errors, which the Canvas lists", async () => {
    const { fake, go, service, toolbar, user } = renderScreen();
    service.validateIssues = () => [
      issue("E141", "'8 hours' is not a quantity.", "/experiments/0"),
    ];
    const why = await within(toolbar).findByRole("button", { name: "1 error. Fix it to run." });
    await user.click(within(toolbar).getByRole("button", { name: "Run" }));
    expect(fake.requested("POST", RUNS)).toEqual([]);
    await user.click(why);
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: PID });
  });

  it("says why nothing starts when it is pressed while a typed value is saved", async () => {
    const { fake, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(box("Seed"), "7");
    await user.click(within(toolbar).getByRole("button", { name: "Run" }));
    expect(await screen.findByText(RUN_WAIT)).toBeVisible();
    expect(fake.requested("POST", RUNS)).toEqual([]);
  });

  it("says so too when two typed values are to be saved, and both are", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.type(box("Seed"), "7");
    await user.clear(box("Repeat runs"));
    await user.type(box("Repeat runs"), "4");
    await user.click(within(toolbar).getByRole("button", { name: "Run" }));
    expect(await screen.findByText(RUN_WAIT)).toBeVisible();
    expect(box("Repeat runs")).toHaveValue("4");
    release();
    await waitFor(() => expect(fake.requested("POST", EDITS)).toHaveLength(2));
    await settled(toolbar);
    expect(service.model.experiments?.[0]).toMatchObject({ replications: 4 });
    expect(screen.queryByText(/Not saved/)).toBeNull();
    expect(fake.requested("POST", RUNS)).toEqual([]);
  });

  it("is not offered with no experiment to run", async () => {
    const { toolbar } = renderScreen({ ...coffeeShop(), experiments: [] });
    await screen.findByText(/No experiments yet/);
    expect(within(toolbar).queryByRole("button", { name: "Run" })).toBeNull();
  });
});

describe("scenarios", () => {
  /** Three scenarios in the base experiment, whose rows are drawn 40 px apart from y = 0. */
  function withScenarios() {
    const model = coffeeShop();
    const base = model.experiments?.[0] as { scenarios?: unknown };
    base.scenarios = ["quiet", "usual", "busy"].map((id, tills) => ({
      id,
      set: { tills: tills + 1 },
    }));
    const shown = renderScreen(model);
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
      this: HTMLElement,
    ) {
      const at = [...(this.parentElement?.children ?? [])].indexOf(this);
      return { top: at * 40, height: 40 } as DOMRect;
    });
    const order = () =>
      ((shown.service.model.experiments?.[0]?.scenarios ?? []) as { id: string }[]).map(
        ({ id }) => id,
      );
    return { ...shown, order };
  }
  const MOUSE = { pointerId: 1, isPrimary: true };
  const handle = (name: string) =>
    screen
      .getByRole("rowheader", { name: new RegExp(`^${name}`) })
      .closest("tr")
      ?.querySelector(".row-handle") as HTMLElement;

  it("moves a scenario by its buttons, in one step, and keeps the focus on it", async () => {
    const { fake, toolbar, user, order } = withScenarios();
    await screen.findByRole("rowheader", { name: "busy" });
    await settled(toolbar);
    expect(screen.getByText(/the order sets the sign of a difference/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Move quiet up" })).toHaveAttribute("aria-disabled");
    screen.getByRole("button", { name: "Move busy up" }).focus();
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(order()).toEqual(["quiet", "busy", "usual"]);
    const named = { experiment_id: "base" };
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_scenario", ...named, id: "busy" },
      { edit: "remove_scenario", ...named, id: "usual" },
      { edit: "set_scenario", ...named, id: "busy", set: { tills: 3 } },
      { edit: "set_scenario", ...named, id: "usual", set: { tills: 2 } },
    ]);
    expect(screen.getByText("busy is now 2 of 3.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move busy up" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(order()).toEqual(["busy", "quiet", "usual"]);
    // First now: the button is off and keeps the focus.
    expect(screen.getByRole("button", { name: "Move busy up" })).toHaveFocus();
    await user.click(within(toolbar).getByRole("button", { name: "Undo: move scenario busy" }));
    await settled(toolbar);
    expect(order()).toEqual(["quiet", "busy", "usual"]);
  });

  it("moves a scenario by its handle to the line shown; Escape puts it back", async () => {
    const { fake, toolbar, user, order } = withScenarios();
    await screen.findByRole("rowheader", { name: "busy" });
    await settled(toolbar);
    const row = (name: string) =>
      screen.getByRole("rowheader", { name: new RegExp(`^${name}`) }).closest("tr");
    fireEvent.pointerDown(handle("quiet"), { ...MOUSE, button: 0, clientY: 20 });
    fireEvent.pointerMove(handle("quiet"), { ...MOUSE, buttons: 1, clientY: 110 });
    expect(row("quiet")).toHaveAttribute("data-held");
    expect(row("busy")).toHaveAttribute("data-lands", "after");
    await user.keyboard("{Escape}");
    expect(row("busy")).not.toHaveAttribute("data-lands");
    fireEvent.pointerUp(handle("quiet"), { ...MOUSE, clientY: 110 });
    expect(fake.requested("POST", EDITS)).toEqual([]);

    fireEvent.pointerDown(handle("busy"), { ...MOUSE, button: 0, clientY: 100 });
    fireEvent.pointerMove(handle("busy"), { ...MOUSE, buttons: 1, clientY: 5 });
    expect(row("quiet")).toHaveAttribute("data-lands", "before");
    fireEvent.pointerUp(handle("busy"), { ...MOUSE, clientY: 5 });
    await settled(toolbar);
    await waitFor(() => expect(order()).toEqual(["busy", "quiet", "usual"]));
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
  });

  it("keeps the mouse's drag when a finger taps another row's handle", async () => {
    const { toolbar, order } = withScenarios();
    await screen.findByRole("rowheader", { name: /^busy/ });
    await settled(toolbar);
    const finger = { pointerId: 2, isPrimary: true, pointerType: "touch", clientY: 60 };
    fireEvent.pointerDown(handle("quiet"), { ...MOUSE, button: 0, clientY: 20 });
    fireEvent.pointerMove(handle("quiet"), { ...MOUSE, buttons: 1, clientY: 110 });
    fireEvent.pointerDown(handle("usual"), { ...finger, button: 0, buttons: 1 });
    fireEvent.pointerUp(handle("usual"), { ...finger, button: 0 });
    fireEvent.pointerUp(handle("quiet"), { ...MOUSE, clientY: 110 });
    await waitFor(() => expect(order().at(-1)).toBe("quiet"));
    await settled(toolbar);
  });

  it("ends a drag when another program changes the rows, and not when it changes others", async () => {
    const { fake, service, toolbar, order } = withScenarios();
    await screen.findByRole("rowheader", { name: /^busy/ });
    await settled(toolbar);
    const outside = async (change: Parameters<typeof service.outsideWrite>[0]) => {
      service.outsideWrite(change);
      act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "x" }));
    };
    const scenarios = (model: Model) =>
      model.experiments?.[0]?.scenarios as { id: string; set: object }[];
    fireEvent.pointerDown(handle("quiet"), { ...MOUSE, button: 0, clientY: 20 });
    fireEvent.pointerMove(handle("quiet"), { ...MOUSE, buttons: 1, clientY: 110 });
    // The same rows, with another value in one: the drag goes on.
    await outside((model) => {
      (scenarios(model)[1] as { set: object }).set = { tills: 7 };
    });
    await waitFor(() => expect(box("tills in usual")).toHaveValue("7"));
    expect(document.querySelector("[data-held]")).not.toBeNull();
    // A new first row: row 0 is not the row that is held.
    await outside((model) => scenarios(model).unshift({ id: "first", set: {} }));
    await screen.findByRole("rowheader", { name: /^first/ });
    await settled(toolbar);
    expect(document.querySelector("[data-held], [data-lands]")).toBeNull();
    for (const name of ["first", "quiet"]) {
      fireEvent.pointerUp(handle(name), { ...MOUSE, clientY: 110 });
      fireEvent.pointerUp(handle(name), { ...MOUSE, button: 2, clientY: 110 });
    }
    // The experiment goes, and the next one has scenarios of the same names.
    await outside((model) => {
      const [base] = model.experiments ?? [];
      if (base) model.experiments?.splice(1, 0, { ...structuredClone(base), id: "copy" });
    });
    await screen.findByRole("button", { name: "copy" });
    await settled(toolbar);
    fireEvent.pointerDown(handle("quiet"), { ...MOUSE, button: 0, clientY: 60 });
    expect(document.querySelector("[data-held]")).not.toBeNull();
    await outside((model) => void model.experiments?.shift());
    await screen.findByRole("heading", { name: "copy" });
    expect(document.querySelector("[data-held]")).toBeNull();
    expect(fake.requested("POST", EDITS)).toEqual([]);
    expect(order()).toEqual(["first", "quiet", "usual", "busy"]);
  });

  it("drags for the pointer that pressed, while its button is down", async () => {
    const { fake, toolbar } = withScenarios();
    await screen.findByRole("rowheader", { name: "busy" });
    await settled(toolbar);
    const held = () => document.querySelector("[data-held]");
    fireEvent.pointerDown(handle("quiet"), { ...MOUSE, button: 0, clientY: 20 });
    const finger = { pointerId: 2, clientY: 110 };
    fireEvent.pointerDown(handle("busy"), { ...finger, button: 0 });
    fireEvent.pointerMove(handle("quiet"), { ...finger, buttons: 1 });
    expect(document.querySelector("[data-lands]")).toBeNull();
    fireEvent.pointerMove(handle("quiet"), { ...MOUSE, buttons: 1, clientY: 110 });
    expect(document.querySelector("[data-lands]")).not.toBeNull();
    fireEvent.pointerUp(handle("quiet"), finger);
    fireEvent.lostPointerCapture(handle("quiet"), finger);
    expect(held()).toContainElement(handle("quiet"));
    // The release was not heard of: the next move ends the drag, and a right click writes nothing.
    fireEvent.pointerMove(handle("quiet"), { ...MOUSE, buttons: 0, clientY: 110 });
    expect(held()).toBeNull();
    fireEvent.pointerDown(handle("quiet"), { ...MOUSE, button: 0, clientY: 20 });
    fireEvent.pointerMove(handle("quiet"), { ...MOUSE, buttons: 1, clientY: 110 });
    fireEvent.pointerUp(handle("quiet"), { ...MOUSE, button: 2, clientY: 110 });
    expect(held()).toBeNull();
    expect(fake.requested("POST", EDITS)).toEqual([]);
  });

  it("offers no order where it means nothing or cannot be told apart", async () => {
    const model = coffeeShop();
    const base = model.experiments?.[0] as { scenarios?: unknown };
    base.scenarios = [
      { id: "twice", set: {} },
      { id: "twice", set: {} },
    ];
    model.constraints = [
      { id: "one", metric: "till.wait.mean", op: "<=", value: 1 },
      { id: "two", metric: "till.wait.mean", op: "<=", value: 2 },
    ] as never;
    const { toolbar } = renderScreen(model);
    await screen.findAllByRole("rowheader", { name: /^twice/ });
    await settled(toolbar);
    expect(screen.queryByRole("button", { name: /^Move/ })).toBeNull();
  });

  it("adds a scenario, sets a parameter in it, clears it and removes the scenario", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    expect(
      screen.getByText(/No scenarios: the experiment runs the model as written/),
    ).toBeVisible();
    await user.type(box("New scenario id"), "two_tills");
    await user.click(screen.getByRole("button", { name: "Add scenario" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_scenario", experiment_id: "base", id: "two_tills", set: {} },
    ]);
    // One column per parameter; an empty cell shows the parameter's value.
    expect(box("tills in two_tills")).toHaveAttribute("placeholder", "1");
    await user.type(box("tills in two_tills"), "2{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_scenario", experiment_id: "base", id: "two_tills", set: { tills: 2 } },
    ]);
    await user.clear(box("tills in two_tills"));
    await user.tab();
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_scenario", experiment_id: "base", id: "two_tills", set: {} },
    ]);
    // An id the experiment already has is not added again over it.
    await user.type(box("New scenario id"), "two_tills");
    await user.click(screen.getByRole("button", { name: "Add scenario" }));
    expect(screen.getByText("There is already a scenario named “two_tills”.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Remove scenario two_tills" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_scenario", experiment_id: "base", id: "two_tills" },
    ]);
    expect(service.model.experiments?.[0]?.scenarios).toEqual([]);
  });

  it("says when the model as written is not an option, and adds it first in one step", async () => {
    const model = coffeeShop();
    const base = model.experiments?.[0] as { scenarios?: unknown };
    const options = ["three", "four"].map((id, at) => ({ id, set: { tills: at + 3 } }));
    base.scenarios = options;
    const { fake, service, toolbar, user } = renderScreen(model);
    const said = /The model as written is not among these scenarios/;
    expect(await screen.findByText(said)).toBeVisible();
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Add the model as written" }));
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.scenarios).toEqual([
      { id: "baseline", set: {} },
      ...options,
    ]);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    expect(screen.getByRole("rowheader", { name: "baseline as written" })).toBeVisible();
    expect(screen.queryByText(said)).toBeNull();
    expect(screen.getByRole("heading", { name: "Scenarios" })).toHaveFocus();
    // Given a value of its own, it is no longer the model as written.
    await user.type(box("tills in baseline"), "2{Enter}");
    expect(await screen.findByText(said)).toBeVisible();
  });

  it("refuses a name the model would refuse where it is typed, and offers one (issue 798)", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(box("New scenario id"), "3 agents{Enter}");
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    expect(box("New scenario id")).toHaveValue("3 agents");
    expect(box("New scenario id")).toHaveAccessibleDescription(/“3 agents” cannot be the name of/);
    await user.click(screen.getByRole("button", { name: "Use scenario_3_agents" }));
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.scenarios).toEqual([
      { id: "scenario_3_agents", set: {} },
    ]);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(box("New scenario id")).toHaveFocus();
    // An experiment's name by the same check; typing on takes the refusal away.
    await user.type(box("New experiment id"), "Peak{Enter}");
    expect(screen.getByRole("alert")).toHaveTextContent("“Peak” cannot be the name");
    await user.type(box("New experiment id"), "s");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
  });

  it("renames a scenario in its place, its values kept (issue 798)", async () => {
    const model = coffeeShop();
    const base = model.experiments?.[0] as { scenarios?: unknown };
    base.scenarios = [
      { id: "baseline", set: {} },
      { id: "3 agents", set: { tills: 3 } },
      { id: "four", set: { tills: 4 } },
    ];
    const { fake, service, toolbar, user } = renderScreen(model);
    const name = await screen.findByRole("textbox", { name: "Name of scenario 3 agents" });
    await settled(toolbar);
    // A taken name is refused, and the box shows the saved one.
    await user.clear(name);
    await user.type(name, "four{Enter}");
    expect(screen.getByRole("alert")).toHaveTextContent("already a scenario named “four”");
    expect(name).toHaveValue("3 agents");
    expect(screen.getByRole("button", { name: "Use four_2" })).toBeVisible();
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    // What is typed next answers it, though the box is left as it was (issue 872).
    await user.type(name, "x{Escape}");
    expect(name).toHaveValue("3 agents");
    expect(screen.queryByRole("alert")).toBeNull();
    await user.clear(name);
    await user.type(name, "three_agents{Enter}");
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.scenarios).toEqual([
      { id: "baseline", set: {} },
      { id: "three_agents", set: { tills: 3 } },
      { id: "four", set: { tills: 4 } },
    ]);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    expect(box("Name of scenario three_agents")).toHaveFocus();
    expect(
      within(toolbar).getByRole("button", {
        name: "Undo: rename scenario 3 agents to three_agents",
      }),
    ).toBeEnabled();
  });

  it.each([
    ["Name of scenario one", "uno"],
    ["service in one", "2 min"],
  ])("refuses a change of “%s” that would round a number kept (review)", async (field, typed) => {
    const model = coffeeShop();
    model.parameters = {
      ...model.parameters,
      service: { value: "1 min", type: "quantity" },
    };
    const base = model.experiments?.[0] as { scenarios?: unknown };
    // What the browser holds of 9007199254740993: the file's own number is lost here.
    base.scenarios = [{ id: "one", set: { tills: 2 ** 53 } }];
    const { fake, toolbar, user } = renderScreen(model);
    const input = await screen.findByRole("textbox", { name: field });
    await settled(toolbar);
    await user.clear(input);
    await user.type(input, `${typed}{Enter}`);
    expect(
      await screen.findByText(
        "Not changed: a scenario sets tills to a whole number too large for this screen to keep exactly. Change that value first, or make this change in the model file or with an assistant.",
      ),
    ).toBeVisible();
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    expect(box("Name of scenario one")).toHaveValue("one");
    // The value itself can be changed: the number typed replaces it.
    await user.clear(box("tills in one"));
    await user.type(box("tills in one"), "4{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_scenario", experiment_id: "base", id: "one", set: { tills: 4 } },
    ]);
  });

  it("says where to add a parameter when the model has none (issue 798)", async () => {
    const model = coffeeShop();
    model.parameters = {};
    const { go, toolbar, user } = renderScreen(model);
    expect(await screen.findByText(/Add one in the Parameters panel of the canvas/)).toBeVisible();
    await settled(toolbar);
    expect(screen.queryByText(/One column per parameter/)).toBeNull();
    await user.click(screen.getByRole("button", { name: "Go to the model" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: PROJECT.id });
  });

  it("shows the service's refusal of an edit as its issue", async () => {
    const { fake, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    fake.answer(
      `POST ${EDITS}`,
      errorBody("E180", "The scenario 'x' sets 'nope'.", [
        issue("E180", "The scenario 'x' sets 'nope'.", "/edits/0"),
      ]),
      400,
    );
    await user.type(box("New scenario id"), "x");
    await user.click(screen.getByRole("button", { name: "Add scenario" }));
    expect(await screen.findByText("The scenario 'x' sets 'nope'.")).toBeVisible();
    expect(screen.getByRole("alert")).toHaveTextContent("E180");
  });
});

describe("objectives, constraints and the search", () => {
  it("adds an objective and a constraint and edits each field", { timeout: 20_000 }, async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    const add = screen.getByRole("button", { name: "Add objective" });
    await user.click(add);
    const form = screen.getByRole("form", { name: "New objective" });
    // Nothing is sent until the form is complete; "Save" says what is missing (issue 597).
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(within(form).getByRole("alert")).toHaveTextContent("Choose what should be best.");
    expect(picker("What should be best")).toHaveFocus();
    expect(picker("What should be best")).toBeInvalid();
    expect(picker("What should be best")).toHaveAccessibleDescription(
      "Choose what should be best.",
    );
    await user.selectOptions(picker("What should be best"), "arrivals.created");
    expect(within(form).getByRole("alert")).toHaveTextContent("smaller or larger");
    await user.selectOptions(picker("Smaller or larger"), "minimize");
    expect(within(form).queryByRole("alert")).toBeNull();
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    // A save on its way is not called back: the form stays until its answer.
    const release = fake.holdWrites();
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saving"));
    await user.click(within(form).getByRole("button", { name: "Cancel" }));
    await user.click(add);
    expect(screen.getByText(WAIT_MODEL)).toBeVisible();
    await user.selectOptions(picker("Smaller or larger"), "maximize");
    expect(picker("Smaller or larger")).toHaveValue("minimize");
    expect(form).toBeInTheDocument();
    release();
    await settled(toolbar);
    expect(form).not.toBeInTheDocument();
    expect(add).toHaveFocus();
    expect(lastEdits(fake)).toEqual([
      {
        edit: "set_path",
        path: "/objectives",
        value: [{ id: "objective_1", metric: "arrivals.created", sense: "minimize" }],
      },
    ]);
    await user.selectOptions(picker("Metric of objective objective_1"), "till.wait.mean");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/objectives/0/metric", value: "till.wait.mean" },
    ]);
    await user.selectOptions(picker("Goal of objective objective_1"), "maximize");
    await settled(toolbar);
    await user.clear(box("Name of objective 1"));
    await user.type(box("Name of objective 1"), "wait{Enter}");
    await settled(toolbar);
    expect(service.model.objectives).toEqual([
      { id: "wait", metric: "till.wait.mean", sense: "maximize" },
    ]);
    await user.click(screen.getByRole("button", { name: "Add constraint" }));
    await settled(toolbar);
    await user.selectOptions(picker("Must be, for constraint constraint_1"), ">=");
    await settled(toolbar);
    await user.clear(box("Value of constraint constraint_1"));
    await user.type(box("Value of constraint constraint_1"), "5 min{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/constraints/0/value", value: "5 min" },
    ]);
    // A rate with its unit is sent as written (#77; format 0.3).
    await user.clear(box("Value of constraint constraint_1"));
    await user.type(box("Value of constraint constraint_1"), "30 1/h{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/constraints/0/value", value: "30 1/h" },
    ]);
    await user.clear(box("Value of constraint constraint_1"));
    await user.type(box("Value of constraint constraint_1"), "0.85{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_path", path: "/constraints/0/value", value: 0.85 },
    ]);
    await user.click(screen.getByRole("button", { name: "Remove constraint constraint_1" }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/constraints/0" }]);
    await user.click(screen.getByRole("button", { name: "Remove objective wait" }));
    await settled(toolbar);
    expect(service.model.objectives).toEqual([]);
  });

  it("says which selection the search will use (issue 417)", async () => {
    const model = coffeeShop();
    model.objectives = [{ id: "wait", metric: "till.wait.mean", sense: "minimize" }];
    const experiment = model.experiments?.[0];
    if (!experiment) throw new Error("the model has an experiment");
    experiment.search = { objective: "wait", indifference_zone: "30 s" };
    const { toolbar } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    expect(
      screen.getByText(/^With an indifference zone of 30 s and no constraints, Kim and Nelson/),
    ).toBeVisible();
    expect(screen.queryByText(/^The best candidates are run again/)).toBeNull();
  });

  it("says a sketch preview's search confirms without KN (review of pull request 470)", async () => {
    const model = coffeeShop();
    model.objectives = [{ id: "wait", metric: "till.wait.mean", sense: "minimize" }];
    model.run = { target: "local", fidelity: "sketch" };
    const experiment = model.experiments?.[0];
    if (!experiment) throw new Error("the model has an experiment");
    experiment.search = { objective: "wait", indifference_zone: "30 s" };
    const { toolbar } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    expect(screen.getByText(/as this is a sketch preview/)).toBeVisible();
    expect(screen.queryByText(/Kim and Nelson/)).toBeNull();
  });

  it("sets and clears the search's indifference zone (issue 416)", async () => {
    const model = coffeeShop();
    model.objectives = [{ id: "wait", metric: "till.wait.mean", sense: "minimize" }];
    const experiment = model.experiments?.[0];
    if (!experiment) throw new Error("the model has an experiment");
    experiment.search = { objective: "wait" };
    const { fake, service, toolbar, user } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(box("Indifference zone (optional)"), "30 s{Enter}");
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.search).toEqual({
      objective: "wait",
      indifference_zone: "30 s",
    });
    await user.clear(box("Indifference zone (optional)"));
    await user.type(box("Indifference zone (optional)"), "{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_path", path: "/experiments/0/search/indifference_zone" },
    ]);
  });

  it("turns the search on and sets its objective, budget, repeat runs and parameters", {
    timeout: 20_000,
  }, async () => {
    const model = coffeeShop();
    model.objectives = [
      { id: "wait", metric: "till.wait.mean", sense: "minimize" },
      { id: "busy", metric: "till.utilization", sense: "maximize" },
    ];
    const { fake, service, toolbar, user } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.click(
      screen.getByRole("checkbox", { name: "Search for the best parameter values" }),
    );
    const form = screen.getByRole("form", { name: "Search for the best parameter values" });
    expect(picker("Objective of the search")).toHaveValue("wait");
    expect(within(form).getByText("now 1")).toBeVisible();
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    // Cancel leaves the model as it was, and Save sends one batch.
    await user.click(within(form).getByRole("button", { name: "Cancel" }));
    const tick = screen.getByRole("checkbox", { name: "Search for the best parameter values" });
    expect(tick).not.toBeChecked();
    expect(tick).toHaveFocus();
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    await user.click(tick);
    await user.click(screen.getByRole("button", { name: "Save" }));
    await settled(toolbar);
    expect(tick).toBeChecked();
    expect(lastEdits(fake)).toEqual([
      {
        edit: "set_path",
        path: "/experiments/0/search",
        value: { objective: "wait", variables: ["tills"] },
      },
    ]);
    await user.selectOptions(picker("Objective of the search"), "busy");
    await settled(toolbar);
    await user.type(box("Budget"), "20{Enter}");
    await settled(toolbar);
    await user.type(box("Repeat runs each"), "5{Enter}");
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.search).toEqual({
      objective: "busy",
      budget: 20,
      replications: 5,
      variables: ["tills"],
    });
    await user.click(screen.getByRole("checkbox", { name: /tills from 1 to 5/ }));
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_path", path: "/experiments/0/search/variables" },
    ]);
    await user.clear(box("Budget"));
    await user.tab();
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_path", path: "/experiments/0/search/budget" },
    ]);
    await user.click(
      screen.getByRole("checkbox", { name: "Search for the best parameter values" }),
    );
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "remove_path", path: "/experiments/0/search" }]);
    expect(service.model.experiments?.[0]).not.toHaveProperty("search");
  });
});

describe("the one-write rule and outside changes", () => {
  it("saves what is typed while a write awaits its answer after it, and locks the choices", async () => {
    const { fake, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.type(box("Seed"), "1{Enter}");
    await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saving"));
    await user.clear(box("Run length"));
    await user.type(box("Run length"), "9{Enter}");
    expect(box("Run length")).toHaveValue("9");
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Remove experiment base" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    release();
    await waitFor(() => expect(fake.requested("POST", EDITS)).toHaveLength(2));
    await settled(toolbar);
    expect(screen.queryByText(/Not saved/)).toBeNull();
  });

  it("saves a value of a scenario after a rename of it, and tells one whose scenario has gone", async () => {
    const model = coffeeShop();
    model.parameters = { tills: { type: "number", value: 1 } };
    Object.assign(model.experiments?.[0] ?? {}, {
      scenarios: [
        { id: "now", set: {} },
        { id: "more", set: { tills: 2 } },
      ],
    });
    const { fake, service, toolbar, user } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    let release = fake.holdWrites();
    const name = box("Name of scenario more");
    await user.clear(name);
    await user.type(name, "busy{Enter}");
    const value = box("tills in more");
    await user.clear(value);
    await user.type(value, "5{Enter}");
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    release();
    await waitFor(() =>
      expect(service.model.experiments?.[0]?.scenarios).toEqual([
        { id: "now", set: {} },
        { id: "busy", set: { tills: 5 } },
      ]),
    );
    await settled(toolbar);
    expect(screen.queryByText(/Not saved/)).toBeNull();
    release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove scenario busy" }));
    const again = box("tills in busy");
    await user.clear(again);
    await user.type(again, "6{Enter}");
    release();
    expect(await screen.findByText(/^Not saved: .*busy.*"6"\. It was removed\./)).toBeVisible();
    expect(service.model.experiments?.[0]?.scenarios).toEqual([{ id: "now", set: {} }]);
  });

  it("keeps what is still being typed with its own scenario and constraint", async () => {
    const model = coffeeShop();
    model.parameters = { tills: { type: "number", value: 1 } };
    Object.assign(model.experiments?.[0] ?? {}, {
      scenarios: ["a", "b", "c"].map((id) => ({ id, set: { tills: 2 } })),
    });
    model.constraints = ["c1", "c2", "c3"].map((id) => ({
      ...{ id, metric: "till.utilization", op: "<=", value: 1 },
    }));
    const { fake, service, toolbar, user } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    /** Presses `button`, types 9 in `field` before the answer, and leaves it after. */
    const typeOver = async (button: string, field: string) => {
      const release = fake.holdWrites();
      await user.click(screen.getByRole("button", { name: button }));
      await user.clear(box(field));
      await user.type(box(field), "9");
      const before = service.revision;
      release();
      await waitFor(() => expect(service.revision).toBeGreaterThan(before));
      await settled(toolbar);
      // A row that moved past another has left its box, which saved it.
      if (document.activeElement === box(field)) await user.tab();
      await waitFor(() => expect(service.revision).toBe(before + 2));
      await settled(toolbar);
    };
    const tills = () =>
      (
        (service.model.experiments?.[0]?.scenarios ?? []) as {
          id: string;
          set: { tills: number };
        }[]
      ).map(({ id, set }) => `${id} ${set.tills}`);
    await typeOver("Move a down", "tills in a");
    expect(tills()).toEqual(["b 2", "a 9", "c 2"]);
    await typeOver("Remove scenario b", "tills in c");
    expect(tills()).toEqual(["a 9", "c 9"]);
    await typeOver("Remove constraint c1", "Value of constraint c2");
    expect(service.model.constraints).toMatchObject([
      { id: "c2", value: 9 },
      { id: "c3", value: 1 },
    ]);
  });

  it("goes on saying why a name was refused while another change is saved", async () => {
    const model = coffeeShop();
    Object.assign(model.experiments?.[0] ?? {}, { scenarios: [{ id: "b", set: {} }] });
    const { fake, toolbar, user } = renderScreen(model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.type(box("Seed"), "7{Enter}");
    await user.clear(box("Name of scenario b"));
    await user.type(box("Name of scenario b"), "faster till{Enter}");
    release();
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Use faster_till" }));
    await waitFor(() => expect(box("Name of scenario faster_till")).toBeVisible());
    expect(screen.queryByRole("button", { name: "Use faster_till" })).toBeNull();
  });

  it("reloads after another client's write, names it and lists the changes to review", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(box("New scenario id"), "draft");
    service.outsideWrite((model) => {
      (model.experiments?.[0] as Record<string, unknown>).replications = 50;
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    expect(
      await screen.findByText(
        "The model was changed by an assistant (mcp). The model has been reloaded; undo history was cleared.",
      ),
    ).toBeVisible();
    expect(box("Repeat runs")).toHaveValue("50");
    // A name that nothing was made of yet is no change to the model: it stays to be added.
    expect(box("New scenario id")).toHaveValue("draft");
    expect(within(toolbar).getByRole("button", { name: "1 change to review" })).toBeVisible();
    const list = screen.getByRole("region", { name: "1 change to review" });
    await user.click(within(list).getByRole("button", { name: /^Reject the change/ }));
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.replications).toBe(30);
    expect(screen.queryByRole("region", { name: /change to review/ })).toBeNull();
    // Undo and redo name their step.
    await user.click(within(toolbar).getByRole("button", { name: /^Undo: reject/ }));
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.replications).toBe(50);
    await user.click(within(toolbar).getByRole("button", { name: /^Redo: reject/ }));
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.replications).toBe(30);
  });
});

describe("other models and states", () => {
  it("says a plan has no experiments, and goes to the canvas", async () => {
    const model: Model = {
      format_version: "0.1",
      meta: { name: "Mix" },
      domain: "optimization",
      variables: [],
      objective: { sense: "maximize", linear: {} },
      constraints: [],
    };
    const { go, user } = renderScreen(model);
    expect(await screen.findByText(/A plan has no experiments/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Go to the model" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: PID });
  });

  it("waits for its project, and shows why the model cannot be read", async () => {
    renderScreen(coffeeShop(), { project: null });
    expect(screen.getByText("Opening the project…")).toBeVisible();
    const fake = new FakeService().answer(
      `GET ${MODEL}`,
      errorBody("E186", "The project cannot be read.", []),
      400,
    );
    const client = fake.client();
    render(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <ExperimentScreen client={client} project={PROJECT} toolbar={null} onGo={vi.fn()} />
      </SettingsProvider>,
    );
    expect(await screen.findByText("The project cannot be read.")).toBeVisible();
  });
});

describe("the run count (issue 111)", () => {
  const SYSTEM = {
    cores: 8,
    memory: 16 * 1024 ** 3,
    graphics: [],
    tier: "mid",
    workers: 4,
    remote_host: null,
  };
  /** The summary of a run of the screen's experiment: 8 h, no warm-up. */
  const eightHours = (change: Record<string, unknown> = {}) => ({
    summary: { ...lineSummary(), length: 28_800, warmup: 0, ...change },
    findings: [],
    issues: [],
  });
  const HUNDRED_SECONDS = { started: "2026-11-08T10:00:00Z", ended: "2026-11-08T10:01:40Z" };

  it("takes the pace from the last run that was not a search, at the same length", async () => {
    // Review r635a: a newer search run was taken over an earlier plain run.
    const { fake, toolbar, user } = renderScreen();
    fake
      .answer("GET /v1/system", SYSTEM)
      .answer(`GET /v1/projects/${PID}/runs`, [
        aRun(HUNDRED_SECONDS),
        aRun({ run_id: "SEARCH", started: "2026-11-09T10:00:00Z", ended: "2026-11-09T11:00:00Z" }),
      ])
      .answer(`GET /v1/runs/${RID}/summary`, eightHours())
      // Review r635b: a search over listed scenarios writes `searches`.
      .answer("GET /v1/runs/SEARCH/summary", eightHours({ searches: {} }));
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(
      await within(runs).findByText("About 1.67 min, at the pace of the last run."),
    ).toBeVisible();
    // Review r635a: at 80 h the 8 h run's pace no longer says how long a run takes.
    await user.clear(box("Run length"));
    await user.type(box("Run length"), "80{Enter}");
    await settled(toolbar);
    expect(
      await within(runs).findByText(
        "The run length or warm-up has changed since the last run: run once to see how long a run takes now.",
      ),
    ).toBeVisible();
  });

  it("adds the last run's start once, however many runs are asked for", async () => {
    // Issue 739: 10 s to start and end, and 30 runs, 4 at once, in 90 s, 8 rounds of 11.25 s: 60 runs take 15 rounds.
    const { fake, toolbar, user } = renderScreen();
    const replicating = {
      started: "2026-11-08T10:00:08Z",
      ended: "2026-11-08T10:01:38Z",
      at_once: 4,
    };
    fake
      .answer("GET /v1/system", SYSTEM)
      .answer(`GET /v1/projects/${PID}/runs`, [aRun({ ...HUNDRED_SECONDS, replicating })])
      .answer(`GET /v1/runs/${RID}/summary`, eightHours());
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(await within(runs).findByText(/^About 1.67 min/)).toBeVisible();
    await user.clear(box("Repeat runs"));
    await user.type(box("Repeat runs"), "60{Enter}");
    await settled(toolbar);
    expect(await within(runs).findByText(/^About 2.98 min/)).toBeVisible();
  });

  it("counts a remote run's rounds on its host, and reads no pace from another", async () => {
    // Review of pull request 746: 96 runs on 32 cores in 30 s, 3 rounds, were said to take 24.
    const model = coffeeShop();
    model.run = { target: "remote", fidelity: "standard" };
    for (const experiment of model.experiments ?? []) experiment.replications = 96;
    const times = (day: string) => ({
      started: `2026-11-${day}T10:00:00Z`,
      ended: `2026-11-${day}T10:00:32Z`,
      replicating: {
        started: `2026-11-${day}T10:00:01Z`,
        ended: `2026-11-${day}T10:00:31Z`,
        at_once: 32,
      },
    });
    // The review's noted case: the host stored in Settings since the start is not used yet.
    const settings = {
      ...SETTINGS,
      remote: { destination: "me@stored", python: "python3", folder: "ithax-runs" },
    };
    const show = (remote_host: string) => {
      const { fake } = renderScreen(model, { settings });
      fake
        .answer("GET /v1/system", { ...SYSTEM, remote_host })
        .answer(`GET /v1/projects/${PID}/runs`, [
          aRun({ ...times("08"), target: "remote", host: "me@big" }),
          aRun({ ...times("09"), run_id: "HERE" }),
        ])
        .answer(`GET /v1/runs/${RID}/summary`, eightHours({ replications: 96 }));
    };
    show("me@big");
    expect(await screen.findByText("About 32 s, at the pace of the last run.")).toBeVisible();
    // Issue 749: the host's cores, not this machine's 4 workers.
    expect(screen.getByText(/ = 96 runs, up to 32 at a time$/)).toBeVisible();
    cleanup();
    show("me@other");
    expect(await screen.findByText("Run once to see how long a run takes here.")).toBeVisible();
    expect(await screen.findByText(/ = 96 runs$/)).toBeVisible();
  });

  it("reads at most the 10 newest finished runs for a plain one", async () => {
    const searches = (count: number) =>
      Array.from({ length: count }, (_, at) =>
        aRun({
          run_id: `S${at}`,
          started: `2026-11-${String(10 + at).padStart(2, "0")}T10:00:00Z`,
          ended: `2026-11-${String(10 + at).padStart(2, "0")}T11:00:00Z`,
        }),
      );
    const answer = (fake: FakeService, count: number) => {
      fake
        .answer("GET /v1/system", SYSTEM)
        .answer(`GET /v1/projects/${PID}/runs`, [aRun(HUNDRED_SECONDS), ...searches(count)])
        .answer(`GET /v1/runs/${RID}/summary`, eightHours());
      for (let at = 0; at < count; at += 1) {
        fake.answer(`GET /v1/runs/S${at}/summary`, eightHours({ search: {} }));
      }
    };
    // Nine newer searches: the plain run is the tenth, and gives the pace.
    const first = renderScreen();
    answer(first.fake, 9);
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(await within(runs).findByText(/^About 1.67 min/)).toBeVisible();
    cleanup();
    // Ten newer searches: the plain run is the eleventh, and is not read.
    const second = renderScreen();
    answer(second.fake, 10);
    const again = await screen.findByRole("region", { name: "Runs" });
    await waitFor(() =>
      expect(second.fake.requested("GET", `/v1/runs/S9/summary`)).toHaveLength(1),
    );
    expect(within(again).getByText("Run once to see how long a run takes here.")).toBeVisible();
    expect(second.fake.requested("GET", `/v1/runs/${RID}/summary`)).toHaveLength(0);
  });

  it("does not say a run from before its summary recorded the length has another one", async () => {
    // Review r635b: such a run gave "The run length or warm-up has changed".
    const { fake } = renderScreen();
    fake
      .answer("GET /v1/system", SYSTEM)
      .answer(`GET /v1/projects/${PID}/runs`, [aRun(HUNDRED_SECONDS)])
      .answer(`GET /v1/runs/${RID}/summary`, { summary: lineSummary(), findings: [], issues: [] });
    const runs = await screen.findByRole("region", { name: "Runs" });
    await waitFor(() => expect(fake.requested("GET", `/v1/runs/${RID}/summary`)).toHaveLength(1));
    expect(within(runs).getByText("Run once to see how long a run takes here.")).toBeVisible();
  });

  it("gives no number at a time for an engine that runs them one after another", async () => {
    // Issue 748: known from the engine before any run, and from the last run once there is one.
    const count = "1 scenario × 30 repeat runs = 30 runs";
    const replicating = {
      started: "2026-11-08T10:00:08Z",
      ended: "2026-11-08T10:01:38Z",
      at_once: null,
    };
    const show = (modes: string[], runs: Run[]) => {
      const { fake } = renderScreen();
      fake
        .answer("GET /v1/engines", [{ ...SIMPY, parallel_modes: modes }])
        .answer("GET /v1/system", SYSTEM)
        .answer(`GET /v1/projects/${PID}/runs`, runs)
        .answer(`GET /v1/runs/${RID}/summary`, eightHours());
    };
    show([], []);
    expect(await screen.findByText("Run once to see how long a run takes here.")).toBeVisible();
    await waitFor(() => expect(screen.getByText(count)).toBeVisible());
    cleanup();
    show(["replications"], [aRun({ ...HUNDRED_SECONDS, replicating })]);
    expect(await screen.findByText(/^About 1.67 min/)).toBeVisible();
    expect(screen.getByText(count)).toBeVisible();
  });

  it("reads the pace again for another experiment", async () => {
    const model = coffeeShop();
    model.experiments?.push({ id: "long", length: "8 h", warmup: "0 s", replications: 30 });
    const { fake, user } = renderScreen(model);
    fake
      .answer("GET /v1/system", SYSTEM)
      .answer(`GET /v1/projects/${PID}/runs`, [aRun(HUNDRED_SECONDS)])
      .answer(`GET /v1/runs/${RID}/summary`, eightHours());
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(await within(runs).findByText(/^About 1.67 min/)).toBeVisible();
    // While the runs are read again, the last experiment's pace is not shown (review r635b).
    const release = fake.hold(`GET /v1/projects/${PID}/runs`);
    await user.click(screen.getByRole("button", { name: "long" }));
    const shown = screen.getByRole("region", { name: "Runs" });
    expect(within(shown).queryByText(/^About/)).toBeNull();
    // Nor is it said that there is none, before that is known (issue 636).
    expect(within(shown).queryByText(/^Run once/)).toBeNull();
    release();
    expect(
      await within(shown).findByText("Run once to see how long a run takes here."),
    ).toBeVisible();
    expect(fake.requested("GET", `/v1/projects/${PID}/runs`)).toHaveLength(2);
  });

  it("says a search's plan, what can change it, and its time", async () => {
    const model = coffeeShop();
    model.parameters = { tills: { value: 1, type: "integer", min: 1, max: 5 } };
    model.experiments = [
      {
        id: "base",
        length: "8 h",
        warmup: "0 s",
        replications: 30,
        search: { variables: ["tills"], indifference_zone: 1 },
      },
    ];
    const { fake } = renderScreen(model);
    fake
      .answer("GET /v1/system", SYSTEM)
      .answer(`GET /v1/projects/${PID}/runs`, [aRun(HUNDRED_SECONDS)])
      .answer(`GET /v1/runs/${RID}/summary`, eightHours());
    const runs = await screen.findByRole("region", { name: "Runs" });
    // 5 × 10, KN's 5 × 10, then 2 × 30: 160 runs at 100 × 4 ÷ 30 s each on 4 workers: 533.3 s.
    expect(await within(runs).findByText("Planned: 160 runs, up to 4 at a time")).toBeVisible();
    expect(
      within(runs).getByText(/^KN can run more, up to 1,000 repeat runs a setting; /),
    ).toBeVisible();
    expect(
      await within(runs).findByText(
        "About 8.89 min for the planned runs, at the pace of the last run.",
      ),
    ).toBeVisible();
  });

  it("says the runs asked for and asks for a first run before saying how long", async () => {
    const { fake } = renderScreen();
    fake.answer("GET /v1/system", SYSTEM).answer(`GET /v1/projects/${PID}/runs`, []);
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(
      await within(runs).findByText("1 scenario × 30 repeat runs = 30 runs, up to 4 at a time"),
    ).toBeVisible();
    expect(within(runs).getByText("Run once to see how long a run takes here.")).toBeVisible();
  });

  it("estimates from the last finished run, and points to a search past the limit", async () => {
    const { fake, service, toolbar, user } = renderScreen();
    // 30 runs on 4 workers in 100 s: 100 × 4 ÷ 30 s a run; 30 runs again take 100 s.
    fake
      .answer("GET /v1/system", SYSTEM)
      .answer(`GET /v1/projects/${PID}/runs`, [
        aRun({ started: "2026-11-08T10:00:00Z", ended: "2026-11-08T10:01:40Z" }),
      ])
      .answer(`GET /v1/runs/${RID}/summary`, eightHours());
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(
      await within(runs).findByText("About 1.67 min, at the pace of the last run."),
    ).toBeVisible();
    expect(within(runs).queryByText(/a search finds the best setting/)).toBeNull();

    // 300 repeat runs take 1,000 s, past the 600 s limit.
    await user.clear(screen.getByLabelText(/Repeat runs/));
    await user.type(screen.getByLabelText(/Repeat runs/), "300{Enter}");
    await settled(toolbar);
    expect(service.model.experiments?.[0]?.replications).toBe(300);
    expect(await within(runs).findByText(/About 16.7 min/)).toBeVisible();
    expect(
      within(runs).getByText(
        "That is more than the run time limit of 10 min: a search finds the best setting with fewer runs.",
      ),
    ).toBeVisible();
  });

  it("says nothing of the workers or the pace when the service cannot say", async () => {
    renderScreen();
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(await within(runs).findByText("1 scenario × 30 repeat runs = 30 runs")).toBeVisible();
    expect(within(runs).getByText("Run once to see how long a run takes here.")).toBeVisible();
  });
});

describe("an experiment that runs by steps (issue 584)", () => {
  const stepped = (domain: string, more: Partial<Model> = {}): Model => ({
    format_version: "0.18",
    domain,
    components: [],
    experiments: [{ id: "base", length: "48 h", time_step: "0.25 h", record_interval: "1 h" }],
    ...more,
  });

  it("sets the time step and clears the record interval, not the step", async () => {
    const { fake, service, toolbar, user } = renderScreen(stepped("agent"));
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.clear(box("Time step"));
    await user.type(box("Time step"), "0.5{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_experiment", id: "base", time_step: "0.5 h" }]);
    const sent = fake.requested("POST", EDITS).length;
    await user.clear(box("Time step"));
    await user.keyboard("{Enter}");
    expect(fake.requested("POST", EDITS)).toHaveLength(sent);
    expect(box("Time step")).toHaveValue("0.5");
    await user.clear(box("Record interval"));
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "remove_experiment_field", id: "base", field: "record_interval" },
    ]);
    expect(service.model.experiments).toEqual([{ id: "base", length: "48 h", time_step: "0.5 h" }]);
    // Chance is part of an agent model, so its runs are repeated; it cannot search.
    expect(box("Repeat runs")).toBeVisible();
    expect(box("Settling-in time")).toBeVisible();
    expect(screen.queryByRole("heading", { name: /^Search/ })).toBeNull();
  });

  it("offers no repeat runs or warm-up where every run is the same, and sets the time unit", async () => {
    const { fake, toolbar, user } = renderScreen(stepped("system_dynamics", { time_unit: "h" }));
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    expect(screen.queryByRole("textbox", { name: "Repeat runs" })).toBeNull();
    expect(screen.queryByRole("textbox", { name: "Settling-in time" })).toBeNull();
    expect(screen.getByText(/gives the same answer each time/)).toBeVisible();
    await user.selectOptions(picker("Time unit of the model"), "d");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([{ edit: "set_path", path: "/time_unit", value: "d" }]);
  });

  it("starts a new experiment with the length and step of the one shown", async () => {
    const { fake, toolbar, user } = renderScreen(stepped("system_dynamics", { time_unit: "h" }));
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    await user.type(screen.getByRole("textbox", { name: "New experiment id" }), "long{Enter}");
    await settled(toolbar);
    expect(lastEdits(fake)).toEqual([
      { edit: "set_experiment", id: "long", length: "48 h", time_step: "0.25 h" },
    ]);
  });

  it("names what the domain does not allow, and has no field for it (E186)", async () => {
    const more = { replications: 5, search: { objective: "wait" } };
    const model = stepped("system_dynamics", {
      experiments: [{ id: "base", length: "48 h", time_step: "1 h", ...more }],
    });
    const { service, toolbar } = renderScreen(model);
    service.validateIssues = () =>
      Object.keys(more).map((key) => ({
        severity: "error",
        code: "E100",
        component: null,
        path: `/experiments/0/${key}`,
        message: `'${key}' is not allowed.`,
        hint: "",
      }));
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    for (const key of Object.keys(more)) {
      expect(await screen.findByText(`'${key}' is not allowed.`)).toBeVisible();
    }
    expect(screen.queryByRole("textbox", { name: "Repeat runs" })).toBeNull();
    expect(screen.queryByRole("heading", { name: /^Search/ })).toBeNull();
    // Nor for a time unit that the file lacks.
    expect(screen.queryByRole("combobox", { name: "Time unit of the model" })).toBeNull();
  });

  it("shows no time step for a process model, nor a time unit that its file holds", async () => {
    const { toolbar } = renderScreen({ ...coffeeShop(), time_unit: "h" } as Model);
    await screen.findByRole("heading", { name: "base" });
    await settled(toolbar);
    expect(screen.queryByRole("textbox", { name: "Time step" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Time unit of the model" })).toBeNull();
  });
});
