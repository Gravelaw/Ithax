/**
 * The Canvas's rules (spec 3 "Canvas behaviour"; `docs/design/canvas-interactions.md`),
 * one or more tests each, against the fake service of `test/fakeModel.ts`. The pointer
 * drags of React Flow (moving a block, dragging port to port) are checked end to end in
 * `e2e/canvas.spec.ts`, since jsdom lays nothing out.
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Issue, Model, Project, Run, Settings } from "../api/types";
import { LOST_CONTACT } from "../components/ServiceProblem";
import { SettingsProvider } from "../settings/SettingsContext";
import { drawn, fitted, node, settled } from "../test/canvas";
import { coffeeShop, emptyModel, ModelService, PID } from "../test/fakeModel";
import { FakeService, issue, SETTINGS } from "../test/fakes";
import { aRun, lineSummary } from "../test/runs";
import { CanvasScreen, runBlocked, WAIT } from "./CanvasScreen";
import { SPREAD } from "./notations/process/places";
import { NO_ROWS } from "./rows";
import type { SessionState } from "./session";
import { EMPTY_MODEL } from "./Toolbar";

const PROJECT: Project = {
  id: PID,
  name: "Shop",
  created: "2026-11-08T10:00:00Z",
  layout_version: 1,
  model_revision: 3,
  path: "/p1",
  available: true,
  opened: null,
  template: null,
  lesson_step: null,
  edited: null,
  problem: null,
};
const EDITS = `/v1/projects/${PID}/model/edits`;
const MODEL = `/v1/projects/${PID}/model`;

interface Options {
  model?: Model;
  settings?: Settings;
  validate?: (model: Model) => Issue[];
}

function renderCanvas(options: Options = {}) {
  const settings = options.settings ?? SETTINGS;
  const fake = new FakeService();
  const service = new ModelService(fake, {
    model: options.model ?? coffeeShop(),
    revision: 3,
    ...(options.validate ? { validate: options.validate } : {}),
  });
  fake.on("PUT /v1/settings", (body) => ({
    status: 200,
    body: { settings: { ...settings, ...(body as object) }, issues: [] },
  }));
  const go = vi.fn();
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  render(
    <SettingsProvider client={client} initial={settings} root={document.documentElement}>
      <CanvasScreen client={client} project={PROJECT} toolbar={toolbar} onGo={go} />
    </SettingsProvider>,
  );
  return { fake, service, go, toolbar, user: userEvent.setup() };
}

function sentEdits(fake: FakeService): unknown[] {
  return fake
    .requested("POST", EDITS)
    .map((request) => (request.body as { edits: unknown[] }).edits);
}

/** Clicks a block (React Flow selects on click; its drag needs a mousedown jsdom cannot give). */
async function select(_user: ReturnType<typeof userEvent.setup>, id: string) {
  fireEvent.click(await drawn(id));
  await waitFor(() => expect(screen.getByRole("textbox", { name: "Id" })).toHaveValue(id));
}

describe("the Canvas draws the model and nothing else", () => {
  it("draws a block per component, a line per connection and a reference line per pool or target", async () => {
    const model = coffeeShop();
    model.components?.push(
      { id: "staff", type: "resource_pool", params: { capacity: 2 }, ui: { x: 0, y: 160 } },
      { id: "pick", type: "server", params: { pool: "staff" }, ui: { x: 240, y: 160 } },
      { id: "shifts", type: "schedule", params: { target: "pick" }, ui: { x: 480, y: 160 } },
      { id: "breaks", type: "failure", params: { target: "till" }, ui: { x: 480, y: 320 } },
    );
    renderCanvas({ model });
    expect(await drawn("arrivals")).toHaveAttribute("aria-label", "arrivals, Source, every 2 min");
    expect(node("till")).toHaveAttribute("aria-label", "till, Server, capacity = tills");
    expect(node("arrivals").querySelector(".block")).toHaveClass("block-flow");
    expect(node("till").querySelector(".block")).toHaveClass("block-work");
    expect(node("staff").querySelector(".block")).toHaveClass("block-resource");
    expect(node("staff")).toHaveTextContent("2");
    expect(document.querySelectorAll(".react-flow__edge-smoothstep")).toHaveLength(2);
    await waitFor(() => expect(screen.getByText("staffs")).toBeInTheDocument());
    expect(screen.getByText("sets hours")).toBeInTheDocument();
    expect(screen.getByText("breaks down")).toBeInTheDocument();
    for (const name of ["staff staffs pick", "shifts sets hours pick", "breaks breaks down till"]) {
      expect(screen.getByRole("img", { name })).toBeInTheDocument();
    }
    expect(node("till")).toBeInTheDocument();
  });
});

describe("adding a block", () => {
  it("adds with Enter on a palette type: the next id, params {}, and selects it", async () => {
    const model = coffeeShop();
    model.components?.push({ id: "server_2", type: "server", params: {}, ui: { x: 0, y: 200 } });
    const { fake, toolbar, user } = renderCanvas({ model });
    await drawn("till");
    await settled(toolbar);
    screen.getByRole("button", { name: "Server" }).focus();
    await user.keyboard("{Enter}");
    await drawn("server_3");
    const [edits] = sentEdits(fake) as { id: string; params: unknown; ui: unknown }[][];
    expect(edits).toEqual([
      expect.objectContaining({
        edit: "add_component",
        id: "server_3",
        type: "server",
        params: {},
      }),
    ]);
    expect(edits?.[0]?.ui).toEqual({ x: expect.any(Number), y: expect.any(Number) });
    expect(await screen.findByRole("textbox", { name: "Id" })).toHaveValue("server_3");
    await waitFor(() => expect(node("server_3")).toHaveFocus());
  });

  const MOUSE = { pointerId: 1, isPrimary: true };
  /** Runs `line`, a connection, flat across the screen, `below` px under (300, 200). */
  function runs(line: Element | null, below: number) {
    const path = line?.querySelector(".react-flow__edge-path") as SVGPathElement;
    const view = document.querySelector<HTMLElement>(".react-flow__viewport")?.style.transform;
    const [x = 0, y = 0, zoom = 1] = (view?.match(/-?[\d.]+/g) ?? []).map(Number);
    path.getTotalLength = () => 400 / zoom;
    path.getPointAtLength = (along) =>
      ({ x: (100 - x) / zoom + along, y: (200 + below - y) / zoom }) as DOMPoint;
  }
  /** Presses `type` in the palette and carries it to (300, 200), over `target`. */
  function carry(type: string, target: Element | null) {
    vi.spyOn(document, "elementFromPoint").mockReturnValue(target);
    const item = screen.getByRole("button", { name: type });
    fireEvent.pointerDown(item, { ...MOUSE, button: 0, clientX: 20, clientY: 20 });
    fireEvent.pointerMove(item, { ...MOUSE, buttons: 1, clientX: 300, clientY: 200 });
    return item;
  }
  const canvas = () => screen.getByRole("region", { name: "Canvas" });
  const landing = () => document.querySelector(".item-landing");

  it("shows where a carried type will land, and adds it there when it is let go", async () => {
    const { fake, toolbar } = renderCanvas({ model: emptyModel() });
    await settled(toolbar);
    const item = carry("Sink", document.body);
    // Over anything but the canvas its name follows the pointer.
    expect(landing()).toBeNull();
    expect(document.querySelector(".palette-ghost")).toHaveTextContent("Sink");
    expect(item).toHaveClass("carried");
    carry("Sink", canvas());
    const at = landing() as HTMLElement;
    expect(at).toHaveTextContent("Sink");
    expect(document.querySelector(".palette-ghost")).toBeNull();
    // The place in the model, which the drawing spreads.
    const shown = {
      x: Math.round((Number.parseFloat(at.style.left) / SPREAD.x) * 100) / 100,
      y: Math.round((Number.parseFloat(at.style.top) / SPREAD.y) * 100) / 100,
    };
    expect([shown.x % 8, shown.y % 8].map(Math.abs)).toEqual([0, 0]);
    fireEvent.pointerUp(item, { ...MOUSE, clientX: 300, clientY: 200 });
    // The click that ends a drag does not start placing.
    fireEvent.click(item, { detail: 1 });
    expect(item).toHaveAttribute("aria-pressed", "false");
    await drawn("sink_1");
    expect(landing()).toBeNull();
    expect(sentEdits(fake)).toEqual([
      [{ edit: "add_component", id: "sink_1", type: "sink", params: {}, ui: shown }],
    ]);
  });

  it("puts a carried type back on Escape, on a lost pointer and outside the canvas", async () => {
    const { fake, toolbar, user } = renderCanvas({ model: emptyModel() });
    await settled(toolbar);
    let item = carry("Sink", canvas());
    await user.keyboard("{Escape}");
    expect(landing()).toBeNull();
    fireEvent.pointerUp(item, { ...MOUSE, clientX: 300, clientY: 200 });
    item = carry("Sink", canvas());
    fireEvent.pointerCancel(item, MOUSE);
    expect(landing()).toBeNull();
    item = carry("Sink", document.body);
    fireEvent.pointerUp(item, { ...MOUSE, clientX: 300, clientY: 200 });
    expect(document.querySelector(".palette-ghost")).toBeNull();
    expect(sentEdits(fake)).toEqual([]);
    // The keyboard still chooses the type to place.
    item.focus();
    await user.keyboard(" ");
    expect(item).toHaveAttribute("aria-pressed", "true");
  });

  it("joins the line a type with one input and one output is let go on, in one step", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    const before = structuredClone(service.model);
    const line = document.querySelector('[aria-label="Connection from arrivals.out to till.in"]');
    expect(line).not.toBeNull();
    runs(line, 5);
    // A sink has no output to go on by: it lands beside the line and joins nothing.
    const sink = carry("Sink", line);
    expect(landing()).toHaveTextContent(/^Sink$/);
    fireEvent.pointerCancel(sink, MOUSE);
    const item = carry("Queue", line);
    expect(landing()).toHaveTextContent("QueueJoins this line");
    expect(document.querySelector(".react-flow__edge.joined")).toBe(line);
    fireEvent.pointerUp(item, { ...MOUSE, clientX: 300, clientY: 200 });
    await drawn("queue_1");
    expect(sentEdits(fake)).toEqual([
      [
        expect.objectContaining({ edit: "add_component", id: "queue_1", type: "queue" }),
        { edit: "connect", from: "arrivals.out", to: "queue_1.in" },
        { edit: "connect", from: "queue_1.out", to: "till.in" },
        // The blocks after it make room.
        { edit: "set_ui", id: "till", ui: { x: 448, y: 0 } },
        { edit: "set_ui", id: "exit", ui: { x: 672, y: 0 } },
      ],
    ]);
    expect(screen.getByText("queue_1 now sits between arrivals.out and till.in.")).toBeVisible();
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Undo: add queue_1" }));
    await settled(toolbar);
    expect(service.model).toEqual(before);
  });

  it("looks again at what lies under a pointer that keeps still", async () => {
    const { fake, service, toolbar } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    const line = document.querySelector('[aria-label="Connection from arrivals.out to till.in"]');
    runs(line, 0);
    carry("Queue", canvas());
    expect(landing()).toHaveTextContent("QueueJoins this line");
    // Another program removes the line.
    service.outsideWrite((model) => {
      model.connections = model.connections?.filter((item) => item.to !== "till.in");
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await waitFor(() => expect(landing()).toHaveTextContent(/^Queue$/));
    // Another line is drawn there.
    const other = document.querySelector('[aria-label="Connection from till.out to exit.in"]');
    runs(other, 0);
    service.outsideWrite((model) => {
      (model.components?.[0] as { label?: string }).label = "In";
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await waitFor(() => expect(landing()).toHaveTextContent("QueueJoins this line"));
  });

  it("carries a type for the pointer that pressed it, while its button is down", async () => {
    const { fake, toolbar } = renderCanvas({ model: emptyModel() });
    await settled(toolbar);
    const item = carry("Sink", canvas());
    const finger = { pointerId: 2, clientX: 500, clientY: 300 };
    const at = landing()?.getAttribute("style");
    fireEvent.pointerMove(item, { ...finger, buttons: 1 });
    expect(landing()?.getAttribute("style")).toBe(at);
    fireEvent.pointerUp(item, finger);
    expect(landing()).not.toBeNull();
    // Its release was not heard of: the next move ends it, and no later release adds a block.
    fireEvent.pointerMove(item, { ...MOUSE, buttons: 0, clientX: 310, clientY: 200 });
    expect(landing()).toBeNull();
    fireEvent.pointerUp(item, { ...MOUSE, button: 2, clientX: 310, clientY: 200 });
    expect(sentEdits(fake)).toEqual([]);
  });

  it("carries on when a finger taps another type, which places nothing", async () => {
    const { fake, toolbar } = renderCanvas({ model: emptyModel() });
    await settled(toolbar);
    const item = carry("Sink", canvas());
    const other = screen.getByRole("button", { name: "Delay" });
    const finger = { pointerId: 2, isPrimary: true, pointerType: "touch", button: 0 };
    fireEvent.pointerDown(other, { ...finger, buttons: 1 });
    fireEvent.pointerUp(other, finger);
    fireEvent.click(other, { detail: 1 });
    expect(other).toHaveAttribute("aria-pressed", "false");
    expect(landing()).toHaveTextContent("Sink");
    fireEvent.pointerUp(item, { ...MOUSE, clientX: 300, clientY: 200 });
    fireEvent.click(item, { detail: 1 });
    expect(item).toHaveAttribute("aria-pressed", "false");
    await drawn("sink_1");
    expect(sentEdits(fake)).toHaveLength(1);
  });

  it("joins a line by clicking a type, then the line", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    const line = document.querySelector(
      '[aria-label="Connection from till.out to exit.in"]',
    ) as Element;
    vi.spyOn(document, "elementFromPoint").mockReturnValue(line);
    runs(line, 0);
    await user.click(screen.getByRole("button", { name: "Delay" }));
    fireEvent.click(line, { clientX: 300, clientY: 200 });
    await drawn("delay_1");
    expect(sentEdits(fake)[0]).toContainEqual({
      edit: "connect",
      from: "delay_1.out",
      to: "exit.in",
    });
  });

  it("adds by clicking a type then the canvas; Escape stops placing", async () => {
    const { fake, toolbar, user } = renderCanvas({ model: emptyModel() });
    await settled(toolbar);
    const delay = screen.getByRole("button", { name: "Delay" });
    await user.click(delay);
    expect(delay).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Click the canvas to place delay. Escape cancels.")).toBeVisible();
    await user.keyboard("{Escape}");
    expect(delay).toHaveAttribute("aria-pressed", "false");
    await user.click(delay);
    const pane = document.querySelector(".react-flow__pane") as HTMLElement;
    fireEvent.click(pane, { clientX: 200, clientY: 100 });
    await drawn("delay_1");
    expect(sentEdits(fake)).toHaveLength(1);
    expect(delay).toHaveAttribute("aria-pressed", "false");
  });

  it("filters the palette and lists only the installed process types, by group", async () => {
    const { toolbar, user } = renderCanvas();
    await settled(toolbar);
    const palette = screen.getByRole("complementary", { name: "Blocks" });
    // The strip has an icon for each, with its name (issue 1064).
    expect(within(palette).getByRole("button", { name: "Schedule" })).toHaveTextContent("");
    await user.click(within(palette).getByRole("button", { name: "Show names" }));
    expect(
      within(palette)
        .getAllByRole("heading", { level: 3 })
        .map((item) => item.textContent),
    ).toEqual(["Flow", "Work", "Resources"]);
    await user.type(screen.getByRole("searchbox", { name: "Filter blocks" }), "sch");
    expect(
      within(palette)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["Schedule"]);
  });
});

describe("connecting", () => {
  it("connects from the side panel's picker, and says when it replaces a connection", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "arrivals");
    await user.selectOptions(screen.getByRole("combobox", { name: "out goes to" }), "exit.in");
    expect(
      await screen.findByText("arrivals.out now goes to exit.in (was till.in)."),
    ).toBeVisible();
    expect(sentEdits(fake)).toEqual([[{ edit: "connect", from: "arrivals.out", to: "exit.in" }]]);
    await settled(toolbar);
    await user.selectOptions(screen.getByRole("combobox", { name: "out goes to" }), "");
    await waitFor(() =>
      expect(sentEdits(fake)[1]).toEqual([{ edit: "disconnect", from: "arrivals.out" }]),
    );
  });

  it("connects with C and the Connect dialog", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "till");
    fireEvent.keyDown(node("till"), { key: "c" });
    const dialog = await screen.findByRole("dialog", { name: "Connect till" });
    expect(within(dialog).getByRole("combobox", { name: "Goes to" })).toHaveValue("exit.in");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Goes to" }), "till.in");
    await user.click(within(dialog).getByRole("button", { name: "Connect" }));
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "connect", from: "till.out", to: "till.in" }]]);
  });
});

describe("deleting", () => {
  it("asks first, names what goes, and turns the question off when asked to", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "till");
    fireEvent.keyDown(node("till"), { key: "Delete" });
    const dialog = await screen.findByRole("dialog", { name: "Delete 1 block?" });
    expect(dialog).toHaveTextContent(
      "This removes till and 2 connections. You can undo it with Ctrl+Z.",
    );
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.click(within(dialog).getByRole("checkbox", { name: "Don't ask me again" }));
    await user.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Deleted till and 2 connections. Undo (Ctrl+Z).")).toBeVisible();
    expect(sentEdits(fake)).toEqual([[{ edit: "remove_component", id: "till" }]]);
    const saved = fake.requested("PUT", "/v1/settings")[0]?.body as Settings;
    expect(saved.interface).toEqual({ ...SETTINGS.interface, ask_before_deleting: false });
    await settled(toolbar);
    expect(document.querySelector('.react-flow__node[data-id="till"]')).toBeNull();
  });

  it("cancels with Escape and sends nothing", async () => {
    const { fake, user } = renderCanvas();
    await select(user, "exit");
    await user.click(screen.getByRole("button", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete 1 block?" });
    await user.keyboard("{Escape}");
    expect(dialog).not.toBeInTheDocument();
    expect(sentEdits(fake)).toEqual([]);
  });

  it("does not ask when Settings says so", async () => {
    const settings = {
      ...SETTINGS,
      interface: { ...SETTINGS.interface, ask_before_deleting: false },
    };
    const { fake, user } = renderCanvas({ settings });
    await select(user, "exit");
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(sentEdits(fake)).toEqual([[{ edit: "remove_component", id: "exit" }]]),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("removes a selected connection with Disconnect or Delete, without asking", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    const line = (name: string) =>
      document.querySelector(`[aria-label="Connection from ${name}"]`) as HTMLElement;
    fireEvent.click(line("till.out to exit.in"));
    expect(await screen.findByRole("heading", { name: "Connection" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Disconnect" }));
    await waitFor(() =>
      expect(sentEdits(fake)).toEqual([[{ edit: "disconnect", from: "till.out" }]]),
    );
    await settled(toolbar);
    fireEvent.click(line("arrivals.out to till.in"));
    fireEvent.keyDown(line("arrivals.out to till.in"), { key: "Backspace" });
    await waitFor(() => expect(sentEdits(fake)).toHaveLength(2));
    expect(sentEdits(fake)[1]).toEqual([{ edit: "disconnect", from: "arrivals.out" }]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("deletes a selection of several items in one batch", async () => {
    const settings = {
      ...SETTINGS,
      interface: { ...SETTINGS.interface, ask_before_deleting: false },
    };
    const { fake, toolbar } = renderCanvas({ settings });
    await drawn("till");
    await settled(toolbar);
    fireEvent.keyDown(node("till"), { key: "a", ctrlKey: true });
    expect(await screen.findByRole("heading", { name: "3 items selected" })).toBeVisible();
    fireEvent.keyDown(node("till"), { key: "Delete" });
    await waitFor(() =>
      expect(sentEdits(fake)).toEqual([
        [
          { edit: "remove_component", id: "arrivals" },
          { edit: "remove_component", id: "till" },
          { edit: "remove_component", id: "exit" },
        ],
      ]),
    );
    expect(
      await screen.findByText("Deleted arrivals, till, exit and 2 connections. Undo (Ctrl+Z)."),
    ).toBeVisible();
  });

  it("Escape clears the selection", async () => {
    const { user } = renderCanvas();
    await select(user, "till");
    fireEvent.keyDown(node("till"), { key: "Escape" });
    expect(await screen.findByRole("heading", { name: "Parameters" })).toBeVisible();
  });
});

describe("undo and redo", () => {
  it("write whole models with base_revision, named by their step", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    const undo = within(toolbar).getByRole("button", { name: "Undo" });
    expect(undo).toBeDisabled();
    const before = structuredClone(service.model);
    await select(user, "till");
    const label = screen.getByRole("textbox", { name: "Label (optional)" });
    await user.type(label, "Counter{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "set_label", id: "till", label: "Counter" }]]);
    await user.click(within(toolbar).getByRole("button", { name: "Undo: label till" }));
    await settled(toolbar);
    const put = fake.requested("PUT", MODEL)[0];
    expect(put?.search).toBe("?base_revision=4");
    expect(put?.body).toEqual(before);
    expect(node("till")).not.toHaveTextContent("Counter");
    fireEvent.keyDown(document.body, { key: "y", ctrlKey: true });
    await waitFor(() => expect(fake.requested("PUT", MODEL)).toHaveLength(2));
    await settled(toolbar);
    expect(node("till")).toHaveTextContent("Counter");
    fireEvent.keyDown(document.body, { key: "z", ctrlKey: true });
    await waitFor(() => expect(fake.requested("PUT", MODEL)).toHaveLength(3));
  });

  it("are cleared by another client's write, which reloads the model", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "till");
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "A{Enter}");
    await settled(toolbar);
    expect(within(toolbar).getByRole("button", { name: "Undo: label till" })).toBeEnabled();
    service.outsideWrite((model) => {
      model.components?.push({ id: "queue_1", type: "queue", params: {}, ui: { x: 0, y: 200 } });
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await drawn("queue_1");
    expect(within(toolbar).getByRole("button", { name: "Undo" })).toBeDisabled();
  });
});

describe("renaming and labels", () => {
  it("renames with rename_component, and shows the service's refusal under the field", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "till");
    const id = screen.getByRole("textbox", { name: "Id" });
    await user.clear(id);
    await user.type(id, "exit{Enter}");
    const refusal = await screen.findByText("A component 'exit' already exists.");
    expect(refusal.closest("[role=alert]")).toHaveTextContent("E180");
    expect(id).toHaveValue("exit");
    await user.clear(id);
    await user.type(id, "counter{Enter}");
    await drawn("counter");
    await settled(toolbar);
    expect(sentEdits(fake)[1]).toEqual([
      { edit: "rename_component", id: "till", new_id: "counter" },
    ]);
    expect(screen.getByRole("textbox", { name: "Id" })).toHaveValue("counter");
  });

  it("F2 goes to the Id field; an empty label removes the label", async () => {
    const model = coffeeShop();
    (model.components?.[1] as { label?: string }).label = "Till";
    const { fake, toolbar, user } = renderCanvas({ model });
    await select(user, "till");
    expect(node("till")).toHaveTextContent("Till");
    fireEvent.keyDown(node("till"), { key: "F2" });
    // Through `reveal`, which focuses once the panel can take it (review of pull request 192).
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Id" })).toHaveFocus());
    await user.clear(screen.getByRole("textbox", { name: "Label (optional)" }));
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "set_label", id: "till", label: null }]]);
  });
});

describe("moving", () => {
  it("writes both axes for a block the model has no place for, from where it is drawn", async () => {
    const model = coffeeShop();
    for (const item of model.components ?? []) delete item.ui;
    const { fake, toolbar, user } = renderCanvas({ model });
    await select(user, "till");
    expect(screen.getByRole("textbox", { name: "x" })).toHaveValue("280");
    expect(screen.getByRole("textbox", { name: "y" })).toHaveValue("40");
    const x = screen.getByRole("textbox", { name: "x" });
    await user.clear(x);
    await user.type(x, "512{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "set_ui", id: "till", ui: { x: 512, y: 40 } }]]);
  });

  it("moves with the Position fields", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "exit");
    const x = screen.getByRole("textbox", { name: "x" });
    await user.clear(x);
    await user.type(x, "512{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "set_ui", id: "exit", ui: { x: 512, y: 0 } }]]);
  });

  it("sends each arrow press at once, a burst being one undo step; Shift moves 40 px", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "exit");
    const press = async (key: string, shiftKey = false) => {
      fireEvent.keyDown(node("exit"), { key, shiftKey });
      await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved"));
    };
    await press("ArrowRight");
    await press("ArrowRight");
    await press("ArrowUp", true);
    await waitFor(() => expect(sentEdits(fake)).toHaveLength(3));
    expect(sentEdits(fake)).toEqual([
      [{ edit: "set_ui", id: "exit", ui: { x: 488, y: 0 } }],
      [{ edit: "set_ui", id: "exit", ui: { x: 496, y: 0 } }],
      [{ edit: "set_ui", id: "exit", ui: { x: 496, y: -40 } }],
    ]);
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Undo: move exit" }));
    await settled(toolbar);
    expect(service.component("exit")?.ui).toEqual({ x: 480, y: 0 });
    expect(within(toolbar).getByRole("button", { name: "Undo" })).toBeDisabled();
  });
});

describe("how many runs Run starts (issue 636)", () => {
  it("says it as the Experiment screen does, in the panel and on the button", async () => {
    const model = coffeeShop();
    model.experiments = [{ id: "base", length: "8 h", replications: 12 }];
    renderCanvas({ model });
    const runs = within(await screen.findByRole("region", { name: "Runs" }));
    expect(runs.getByText(/^1 scenario × 12 repeat runs = 12 runs/)).toBeVisible();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Run" })).toHaveAttribute(
        "title",
        "1 scenario × 12 repeat runs = 12 runs",
      ),
    );
  });
});

describe("the runs of a search and the pace (issue 636)", () => {
  it("names a search's planned runs on Run", async () => {
    const model = coffeeShop();
    model.experiments = [
      { id: "base", length: "8 h", replications: 12, search: { budget: 20, replications: 10 } },
    ];
    renderCanvas({ model });
    const run = await screen.findByRole("button", { name: "Run" });
    await waitFor(() => expect(run.title).toMatch(/^Planned: \d+ runs$/));
  });

  it("tells how long the runs take once a run is done, with no other screen between", async () => {
    const model = coffeeShop();
    model.experiments = [{ id: "base", length: "8 h", replications: 12 }];
    const { fake } = renderCanvas({ model });
    fake.answer("GET /v1/projects/p1/runs", []);
    const runs = within(await screen.findByRole("region", { name: "Runs" }));
    expect(await runs.findByText(/^Run once to see/)).toBeVisible();
    // Opening the Canvas reads the pace once.
    expect(fake.requested("GET", "/v1/engines")).toHaveLength(1);
    // Of two runs at once, the one created first ends last, at a length the pace can be read from.
    const newest = aRun({ run_id: "newest", ended: "2026-11-08T10:15:03.000Z" });
    const done = aRun();
    const summaryOf = (length: number) => ({
      summary: { ...lineSummary(), length, warmup: 0 },
      findings: [],
      issues: [],
    });
    fake.answer("GET /v1/runs/newest/summary", summaryOf(3600));
    fake.answer(`GET /v1/runs/${done.run_id}/summary`, summaryOf(28800));
    const end = (run: Run, listed: Run[]) =>
      act(async () => {
        fake.answer("GET /v1/projects/p1/runs", listed);
        // The screen and the feed of runs each have a socket.
        for (const socket of fake.sockets) {
          socket.emit({ type: "run", run_id: run.run_id, state: "done" });
        }
      });
    await end(newest, [newest]);
    expect(await runs.findByText(/^The run length or warm-up has changed/)).toBeVisible();
    await end(done, [done, newest]);
    expect(await runs.findByText(/at the pace of the last run\.$/)).toBeVisible();

    // Clearing a selection shows it at once and asks nothing.
    const asked = fake.requested("GET", "/v1/engines").length;
    fireEvent.click(node("till"));
    expect(screen.queryByRole("region", { name: "Runs" })).toBeNull();
    fireEvent.click(document.querySelector(".react-flow__pane") as HTMLElement);
    const again = within(screen.getByRole("region", { name: "Runs" }));
    expect(again.getByText(/at the pace of the last run\.$/)).toBeVisible();
    expect(fake.requested("GET", "/v1/engines")).toHaveLength(asked);
  });
});

describe("validation and Run", () => {
  const problems = (model: Model): Issue[] =>
    model.components?.some((item) => item.id === "server_1")
      ? [
          {
            code: "E122",
            severity: "error",
            component: "server_1",
            path: "/components/3/params/capacity",
            message: "Component 'server_1' is missing the required setting 'capacity'.",
            hint: "Add 'capacity' to the 'params' of 'server_1'.",
          },
          {
            code: "W200",
            severity: "warning",
            component: "server_1",
            path: "/components/3",
            message: "'server_1' cannot be reached from any source.",
            hint: null,
          },
        ]
      : [];

  it("marks blocks, lists the service's issues, and a list entry selects its block", async () => {
    const { fake, toolbar, user } = renderCanvas({ validate: problems });
    await drawn("till");
    await settled(toolbar);
    expect(screen.getByText("No problems")).toBeVisible();
    const run = within(toolbar).getByRole("button", { name: "Run" });
    expect(run).toHaveAttribute("aria-disabled", "false");
    screen.getByRole("button", { name: "Server" }).focus();
    await user.keyboard("{Enter}");
    await drawn("server_1");
    await waitFor(() => expect(screen.getByText("1 to fill in, 1 warning")).toBeVisible());
    await waitFor(() =>
      expect(node("server_1")).toHaveAttribute(
        "aria-label",
        "server_1, Server, 1 setting to fill in, 1 warning",
      ),
    );
    // Asked for calmly, in words and not by colour alone (issue 600).
    expect(node("server_1").querySelector(".block")).not.toHaveClass("block-error");
    expect(node("server_1").querySelector(".badge")).toHaveTextContent("To fill in");
    expect(run).toHaveAttribute("aria-disabled", "true");
    expect(run).toHaveAttribute("data-blocked", "unset");
    const reason = within(toolbar).getByRole("button", {
      name: "1 setting to fill in before you can run.",
    });
    await user.click(reason);
    const capacity = await screen.findByRole("textbox", { name: "Capacity" });
    await waitFor(() => expect(capacity).toHaveFocus());
    expect(capacity).toBeRequired();
    expect(capacity).toBeValid();
    expect(capacity).toHaveAccessibleDescription(/To fill in/);
    // Run is tried: the same, with the look of an error, until it is filled in.
    await user.click(run);
    expect(fake.requested("POST", `/v1/projects/${PID}/runs`)).toHaveLength(0);
    await waitFor(() => expect(capacity).toBeInvalid());
    expect(node("server_1").querySelector(".block")).toHaveClass("block-error");
    // Errors first, in the interface's words; the code and the service's message are under
    // "Details", for a report (issues 91, 596).
    const rows = within(screen.getByRole("region", { name: "Problems" })).getAllByRole("button", {
      name: /To fill in|Warning/,
    });
    expect(rows[0]).toHaveTextContent(/^To fill in server_1Give capacity of server_1 a value\.$/);
    const details = rows[0]?.nextElementSibling;
    expect(details).toHaveTextContent(/^DetailsE122 at \/components\/3\/params\/capacity/);
    expect(details).toHaveTextContent("Add 'capacity' to the 'params' of 'server_1'.");
    expect(rows[1]).toHaveTextContent(/^Warning server_1/);
    expect(rows[1]).toHaveTextContent(/No item can reach server_1/);
    await user.click(rows[0] as HTMLElement);
    expect(await screen.findByRole("textbox", { name: "Id" })).toHaveValue("server_1");
    // Once beside its field, and not again at the top of the panel (issue 596).
    const panel = screen.getByRole("complementary", { name: /settings$/ });
    expect(within(panel).getAllByText("To fill in")).toHaveLength(1);
    expect(panel).not.toHaveTextContent("Give capacity");
    await user.click(run);
    expect(sentEdits(fake)).toHaveLength(1);
  });

  it("waits half a second after the last edit before validating", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    const validations = () => fake.requested("POST", `/v1/projects/${PID}/validate`).length;
    expect(validations()).toBe(1);
    await select(user, "till");
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "A{Enter}");
    await waitFor(() => expect(sentEdits(fake)).toHaveLength(1));
    expect(within(toolbar).getByText("Checking…")).toBeVisible();
    expect(validations()).toBe(1);
    await waitFor(() => expect(validations()).toBe(2), { timeout: 2000 });
  });

  it("starts a run once saved and checked with no errors, by the button or Ctrl+Enter", async () => {
    const { fake, go, toolbar, user } = renderCanvas();
    let next = 0;
    fake.on(`POST /v1/projects/${PID}/runs`, () => ({
      status: 202,
      body: { run_id: `20261108T10000${next++}-AAAAAA` },
    }));
    await drawn("till");
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Run" }));
    await waitFor(() =>
      expect(go).toHaveBeenCalledWith({
        screen: "monitor",
        projectId: PID,
        runId: "20261108T100000-AAAAAA",
      }),
    );
    expect(fake.requested("POST", `/v1/projects/${PID}/runs`)[0]?.body).toEqual({
      experiment_id: "base",
    });
    fireEvent.keyDown(document.body, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(go).toHaveBeenCalledTimes(2));
    await user.click(within(toolbar).getByRole("button", { name: "Run options" }));
    expect(within(toolbar).getByRole("combobox", { name: "Experiment" })).toHaveValue("base");
  });

  it("chooses the run's fidelity beside Run (issue 416)", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Run options" }));
    const fidelity = within(toolbar).getByRole("combobox", { name: "Fidelity" });
    expect(fidelity).toHaveValue("standard");
    expect(
      within(fidelity)
        .getAllByRole("option")
        .map((item) => item.textContent),
    ).toEqual(["Standard", "Sketch (preview)"]);
    await user.selectOptions(fidelity, "sketch");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_path", path: "/run/fidelity", value: "sketch" },
    ]);
    expect(service.model.run).toEqual({ target: "local", fidelity: "sketch" });
    await user.selectOptions(fidelity, "standard");
    await settled(toolbar);
    expect(service.model.run).toEqual({ target: "local", fidelity: "standard" });
  });

  it("writes the run object whole when the model has none (issue 416)", async () => {
    const model = coffeeShop();
    delete model.run;
    const { fake, toolbar, user } = renderCanvas({ model });
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Run options" }));
    const fidelity = within(toolbar).getByRole("combobox", { name: "Fidelity" });
    expect(fidelity).toHaveValue("standard");
    await user.selectOptions(fidelity, "sketch");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_path", path: "/run", value: { target: "local", fidelity: "sketch" } },
    ]);
  });

  it("starts nothing else while the start awaits its answer, and shows a refusal", async () => {
    const { fake, go, toolbar, user } = renderCanvas();
    fake.answer(
      `POST /v1/projects/${PID}/runs`,
      {
        error: { code: "E122", message: "The model has errors." },
        issues: [
          {
            code: "E122",
            severity: "error",
            component: "till",
            path: "/components/1/params/service",
            message: "Component 'till' is missing the required setting 'service'.",
            hint: null,
          },
        ],
      },
      422,
    );
    await drawn("till");
    await settled(toolbar);
    const release = fake.holdWrites();
    const run = within(toolbar).getByRole("button", { name: "Run" });
    await user.click(run);
    await waitFor(() => expect(fake.held).toBe(1));
    expect(within(toolbar).getByText("Starting the run…")).toBeVisible();
    expect(run).toHaveAttribute("aria-disabled", "true");
    await user.click(run);
    fireEvent.keyDown(document.body, { key: "Enter", ctrlKey: true });
    release();
    expect(await screen.findByText("Give service of till a value.")).toBeVisible();
    expect(fake.requested("POST", `/v1/projects/${PID}/runs`)).toHaveLength(1);
    expect(sentEdits(fake)).toHaveLength(0);
    expect(go).not.toHaveBeenCalled();
  });

  it("opens the Experiment screen for an experiment's issue", async () => {
    const { go, toolbar, user } = renderCanvas({
      validate: () => [
        {
          code: "E170",
          severity: "error",
          component: null,
          path: "/experiments/0/replications",
          message: "replications below 2",
          hint: null,
        },
      ],
    });
    await drawn("till");
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: /replications below 2/ }));
    expect(go).toHaveBeenCalledWith({ screen: "experiment", projectId: PID });
  });
});

describe("a write that fails", () => {
  it("makes the canvas read-only and is sent again every 2 seconds", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "till");
    service.unreachable = true;
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "A{Enter}");
    await waitFor(() =>
      expect(within(toolbar).getByRole("status")).toHaveTextContent(
        "Not saved: the service is not answering. Retrying.",
      ),
    );
    expect(screen.getByRole("button", { name: "Sink" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Id" })).toHaveAttribute("readonly");
    expect(within(toolbar).getByRole("button", { name: "Run" })).toHaveAttribute(
      "data-blocked",
      "busy",
    );
    service.unreachable = false;
    await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved"), {
      timeout: 4000,
    });
    expect(fake.requested("POST", EDITS).length).toBeGreaterThanOrEqual(2);
    expect(service.component("till")?.label).toBe("A");
  });
});

describe("the properties panel", () => {
  it("is built from GET /v1/schema/components/{type}", async () => {
    const { fake, user } = renderCanvas();
    await select(user, "till");
    expect(fake.requested("GET", "/v1/schema/components/server")).toHaveLength(1);
    expect(await screen.findByText("Capacity")).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Queue capacity (optional)" })).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "Discipline (optional)" })).toHaveValue("");
    expect(screen.getByRole("option", { name: "Default (fifo)" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Pool (optional)" })).toHaveValue("");
    await select(user, "exit");
    expect(await screen.findByRole("textbox", { name: "Time target (optional)" })).toHaveValue("");
  });

  it("edits a distribution: its type, then each field as a number and a time unit", async () => {
    const model = coffeeShop();
    model.components?.push({ id: "server_1", type: "server", params: {}, ui: { x: 0, y: 200 } });
    const { fake, toolbar, user } = renderCanvas({ model });
    await select(user, "server_1");
    const service = screen.getByRole("group", { name: "Service" });
    await user.selectOptions(
      within(service).getByRole("combobox", { name: "Distribution" }),
      "uniform",
    );
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([
      [{ edit: "set_setting", id: "server_1", path: "/service", value: { dist: "uniform" } }],
    ]);
    const fields = screen.getByRole("group", { name: "Service" });
    await user.selectOptions(within(fields).getByRole("combobox", { name: "Unit of Min" }), "min");
    expect(sentEdits(fake)).toHaveLength(1);
    await user.type(within(fields).getByRole("textbox", { name: "Min" }), "1{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)[1]).toEqual([
      { edit: "set_setting", id: "server_1", path: "/service/min", value: "1 min" },
    ]);
    // A unit chosen for a saved value rewrites it; another type keeps the shared fields.
    await user.selectOptions(
      within(screen.getByRole("group", { name: "Service" })).getByRole("combobox", {
        name: "Unit of Min",
      }),
      "h",
    );
    await settled(toolbar);
    expect(sentEdits(fake)[2]).toEqual([
      { edit: "set_setting", id: "server_1", path: "/service/min", value: "1 h" },
    ]);
    await user.selectOptions(
      within(screen.getByRole("group", { name: "Service" })).getByRole("combobox", {
        name: "Distribution",
      }),
      "triangular",
    );
    await settled(toolbar);
    expect(sentEdits(fake)[3]).toEqual([
      {
        edit: "set_setting",
        id: "server_1",
        path: "/service",
        value: { dist: "triangular", min: "1 h" },
      },
    ]);
  });

  it("edits an attribute's distribution as plain numbers (issue 358)", async () => {
    const model = coffeeShop();
    model.components?.push({
      id: "tagged",
      type: "source",
      params: {
        interarrival: { dist: "exponential", mean: "1 min" },
        attributes: { kind: { dist: "constant" } },
      },
      ui: { x: 0, y: 200 },
    });
    const { fake, toolbar, user } = renderCanvas({ model });
    await select(user, "tagged");
    const kind = screen.getByRole("group", { name: "kind" });
    expect(within(kind).queryByRole("combobox", { name: "Unit of Value" })).toBeNull();
    await user.type(within(kind).getByRole("textbox", { name: "Value" }), "2{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "tagged", path: "/attributes/kind/value", value: 2 },
    ]);
    // A new attribute starts as a constant plain 1, not a count or a time.
    await user.type(screen.getByRole("textbox", { name: "Add to attributes" }), "size{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      {
        edit: "set_setting",
        id: "tagged",
        path: "/attributes/size",
        value: { dist: "constant", value: 1 },
      },
    ]);
  });

  it("names an attribute and a part by the key as written (issue 264)", async () => {
    // The fourth finding of this class in pull request 521; userKeys.test.ts holds the rest.
    const model = coffeeShop();
    model.components?.push(
      {
        id: "tagged",
        type: "source",
        params: {
          interarrival: { dist: "exponential", mean: "1 min" },
          attributes: { service_time: { dist: "constant", value: 1 } },
        },
        ui: { x: 0, y: 200 },
      },
      { id: "kit", type: "assemble", params: { parts: { part_a: 2 } }, ui: { x: 0, y: 400 } },
    );
    const { user } = renderCanvas({ model });
    await select(user, "tagged");
    expect(screen.getByRole("group", { name: "service_time" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: /Service time/ })).toBeNull();
    await select(user, "kit");
    expect(screen.getByRole("checkbox", { name: "Use parameter for part_a" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "part_a" })).toBeInTheDocument();
  });

  it("sends numbers as numbers and other text as typed, and binds a parameter", async () => {
    const model = coffeeShop();
    model.components?.push({ id: "server_1", type: "server", params: {}, ui: { x: 0, y: 200 } });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "server_1");
    await user.type(screen.getByRole("textbox", { name: "Capacity" }), "2{Enter}");
    await settled(toolbar);
    await user.clear(screen.getByRole("textbox", { name: "Capacity" }));
    await user.type(screen.getByRole("textbox", { name: "Capacity" }), "two{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([
      [{ edit: "set_setting", id: "server_1", path: "/capacity", value: 2 }],
      [{ edit: "set_setting", id: "server_1", path: "/capacity", value: "two" }],
    ]);
    await user.click(screen.getByRole("checkbox", { name: "Use parameter for Capacity" }));
    const unused = "Not in use yet: choose one, or the number stays.";
    expect(screen.getByText(unused)).toBeVisible();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Parameter for Capacity" }),
      "tills",
    );
    await settled(toolbar);
    expect(screen.queryByText(unused)).toBeNull();
    expect(service.component("server_1")?.params.capacity).toEqual({ $param: "tills" });
    expect(screen.getByText("= tills")).toBeVisible();
    // Unticking writes the parameter's value in its place.
    await user.click(screen.getByRole("checkbox", { name: "Use parameter for Capacity" }));
    await settled(toolbar);
    expect(service.component("server_1")?.params.capacity).toBe(1);
    // Its Undo step names the setting in words (issue 264).
    expect(
      within(toolbar).getByRole("button", { name: "Undo: set capacity of server_1" }),
    ).toBeVisible();
  });

  it("clears an optional setting with remove_setting, and Undo puts it back (issue 262)", async () => {
    const model = coffeeShop();
    model.components?.push({
      id: "server_1",
      type: "server",
      params: { queue_capacity: 4, discipline: "lifo" },
      ui: { x: 0, y: 200 },
    });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "server_1");
    await user.clear(screen.getByRole("textbox", { name: "Queue capacity (optional)" }));
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(fake.requested("PUT", MODEL)).toHaveLength(0);
    expect(fake.requested("POST", EDITS).at(-1)?.body).toMatchObject({
      edits: [{ edit: "remove_setting", id: "server_1", path: "/queue_capacity" }],
    });
    expect(service.component("server_1")?.params).toEqual({ discipline: "lifo" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Discipline (optional)" }), "");
    await settled(toolbar);
    expect(service.component("server_1")?.params).toEqual({});
    const undo = within(toolbar).getByRole("button", {
      name: /^Undo: clear discipline of server_1/,
    });
    await user.click(undo);
    await settled(toolbar);
    expect(service.component("server_1")?.params).toEqual({ discipline: "lifo" });
  });

  it("orders a branch's routes where its rule reads the order, and only there", async () => {
    const model = coffeeShop();
    const params = { rule: "attribute", attribute: "kind", routes: ["left", "middle", "right"] };
    model.components?.push({ id: "split", type: "branch", params, ui: { x: 0, y: 200 } });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "split");
    await settled(toolbar);
    const order = () => within(screen.getByRole("group", { name: "Order of the routes" }));
    expect(order().getByText(/and the last route when it matches none/)).toBeVisible();
    await user.click(order().getByRole("button", { name: "Move left down" }));
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([
      [
        {
          edit: "set_setting",
          id: "split",
          path: "/routes",
          value: ["middle", "left", "right"],
        },
      ],
    ]);
    expect(order().getByRole("button", { name: "Move left down" })).toHaveFocus();
    await user.selectOptions(screen.getByRole("combobox", { name: "Rule" }), "shortest_queue");
    await settled(toolbar);
    expect(order().getByText(/takes the first of these routes/)).toBeVisible();
    // Another program changes the routes while one is dragged: the drag is over.
    const handle = () =>
      order().getByText("middle").closest("li")?.querySelector(".row-handle") as HTMLElement;
    const row = () => order().getByText("middle").closest("li");
    const mouse = { pointerId: 1, isPrimary: true };
    fireEvent.pointerDown(handle(), { ...mouse, button: 0 });
    expect(row()).toHaveAttribute("data-held");
    service.outsideWrite((model) => {
      const split = model.components?.find((item) => item.id === "split");
      if (split) split.params.routes = ["first", "middle", "left", "right"];
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await waitFor(() => expect(order().getByText("first")).toBeVisible());
    expect(document.querySelector("[data-held]")).toBeNull();
    await settled(toolbar);
    const sent = sentEdits(fake).length;
    fireEvent.pointerMove(handle(), { ...mouse, buttons: 1, clientY: 500 });
    fireEvent.pointerUp(handle(), { ...mouse, clientY: 500 });
    expect(sentEdits(fake)).toHaveLength(sent);
    // By probability each route has its share, whatever its place.
    await user.selectOptions(screen.getByRole("combobox", { name: "Rule" }), "probability");
    await settled(toolbar);
    expect(screen.queryByRole("group", { name: "Order of the routes" })).toBeNull();
  });

  // Many user events through three property panels: near the default 5 s on a loaded
  // machine, so it timed out on CI (PR #50) and locally while the Python gate ran.
  it("ticks the blocks that open at the same hours (issue 823)", { timeout: 20_000 }, async () => {
    const model = coffeeShop();
    model.components?.push(
      { id: "staff", type: "resource_pool", params: { capacity: 2 }, ui: { x: 240, y: 200 } },
      { id: "day", type: "opening_hours", params: { targets: ["gone"] }, ui: { x: 480, y: 200 } },
    );
    const { service, toolbar, user } = renderCanvas({ model });
    await select(user, "day");
    const targets = () => within(screen.getByRole("group", { name: "Targets" }));
    const held = () => service.component("day")?.params.targets;
    // The blocks that can close, and the name in the file that is no block, to take out.
    expect(targets().getAllByRole("checkbox")).toHaveLength(4);
    expect(targets().queryByRole("checkbox", { name: "exit" })).toBeNull();
    await user.click(targets().getByRole("checkbox", { name: "arrivals" }));
    await settled(toolbar);
    expect(held()).toEqual(["gone", "arrivals"]);
    await user.click(targets().getByRole("checkbox", { name: "till" }));
    await settled(toolbar);
    await user.click(targets().getByRole("checkbox", { name: "gone" }));
    await settled(toolbar);
    expect(held()).toEqual(["arrivals", "till"]);
    expect(targets().getAllByRole("checkbox")).toHaveLength(3);
    expect(node("day")).toHaveTextContent("Opening hours · 2 blocks");
    await user.click(screen.getByRole("button", { name: "Add an opening" }));
    await settled(toolbar);
    const first = within(screen.getByRole("group", { name: "Opening 1" }));
    await user.type(first.getByRole("textbox", { name: "Start" }), "8:30{Enter}");
    await settled(toolbar);
    expect(service.component("day")?.params.hours).toEqual([{ start: "510 min" }]);
  });

  it("edits a branch's routes and weights, a pool reference and a schedule's shifts", {
    timeout: 20_000,
  }, async () => {
    const model = coffeeShop();
    model.components?.push(
      { id: "split", type: "branch", params: { rule: "probability" }, ui: { x: 0, y: 200 } },
      { id: "staff", type: "resource_pool", params: { capacity: 2 }, ui: { x: 240, y: 200 } },
      { id: "shifts", type: "schedule", params: {}, ui: { x: 480, y: 200 } },
    );
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "split");
    // Weights are keyed by the routes; matches (#358) belong to the attribute rule and are
    // not shown under the probability rule (issue 427).
    for (const hint of screen.getAllByText("One entry for each of Routes; none yet.")) {
      expect(hint).toBeVisible();
    }
    expect(screen.queryByRole("group", { name: /^Matches/ })).toBeNull();
    expect(screen.queryByRole("textbox", { name: /^Attribute/ })).toBeNull();
    await user.type(screen.getByRole("textbox", { name: "Routes" }), "left, right{Enter}");
    await settled(toolbar);
    expect(service.component("split")?.params.routes).toEqual(["left", "right"]);
    const weights = () => within(screen.getByRole("group", { name: /^Weights/ }));
    await user.type(weights().getByRole("textbox", { name: "left" }), "3{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "split", path: "/weights", value: { left: 3 } },
    ]);
    await user.type(weights().getByRole("textbox", { name: "right" }), "1{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "split", path: "/weights/right", value: 1 },
    ]);
    // Each route is an output port.
    await waitFor(() => expect(node("split").querySelectorAll(".port.source")).toHaveLength(2));

    await select(user, "till");
    expect(
      within(screen.getByRole("combobox", { name: "Pool (optional)" }))
        .getAllByRole("option")
        .map((item) => item.textContent),
    ).toEqual(["None", "staff"]);
    await user.selectOptions(screen.getByRole("combobox", { name: "Pool (optional)" }), "staff");
    await settled(toolbar);
    expect(service.component("till")?.params.pool).toBe("staff");
    await waitFor(() => expect(screen.getByText("staffs")).toBeInTheDocument());

    await select(user, "shifts");
    await user.click(screen.getByRole("button", { name: "Add a shift" }));
    await settled(toolbar);
    expect(service.component("shifts")?.params.shifts).toEqual([{}]);
    await user.click(screen.getByRole("button", { name: "Add a shift" }));
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "shifts", path: "/shifts/-", value: {} },
    ]);
    expect(
      within(toolbar).getByRole("button", { name: "Undo: add to shifts of shifts" }),
    ).toBeVisible();
    const first = screen.getByRole("group", { name: "Shift 1" });
    // Not the words of a vehicle's start and end.
    expect(within(first).getByText(/^end\b/i)).not.toHaveTextContent("elsewhere");
    await user.type(within(first).getByRole("textbox", { name: "Capacity" }), "2{Enter}");
    await settled(toolbar);
    expect(service.component("shifts")?.params.shifts).toEqual([{ capacity: 2 }, {}]);
    await user.click(screen.getByRole("button", { name: "Remove shift 2" }));
    await settled(toolbar);
    expect(service.component("shifts")?.params.shifts).toEqual([{ capacity: 2 }]);
    // Its times are times of day (issue 823).
    const start = () => within(first).getByRole("textbox", { name: "Start" });
    expect(start()).toHaveAttribute("placeholder", "8:00");
    await user.type(start(), "6{Enter}");
    await settled(toolbar);
    expect(service.component("shifts")?.params.shifts).toEqual([{ capacity: 2, start: "6 h" }]);
    expect(start()).toHaveValue("6:00");
    // One that repeats after no whole days goes by the time from its own start.
    await user.type(screen.getByRole("textbox", { name: /^Period/ }), "8{Enter}");
    await settled(toolbar);
    expect(start()).toHaveValue("6");
    expect(within(first).getByRole("combobox", { name: /^Unit of Start/ })).toHaveValue("h");
  });
  it("ticks a failure's per-unit box, and unticks it to clear it", async () => {
    const model = coffeeShop();
    model.components?.push({
      id: "wear",
      type: "failure",
      params: { target: "till" },
      ui: { x: 0, y: 200 },
    });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "wear");
    await user.click(screen.getByRole("checkbox", { name: "Per unit" }));
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "wear", path: "/per_unit", value: true },
    ]);
    await user.click(screen.getByRole("checkbox", { name: "Per unit" }));
    await settled(toolbar);
    expect(service.component("wear")?.params.per_unit).toBeUndefined();
  });

  it("asks what a failure does to the crew and when it stops the block (issue 809)", async () => {
    const model = coffeeShop();
    model.components?.push({
      id: "wear",
      type: "failure",
      params: { target: "till" },
      ui: { x: 0, y: 200 },
    });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "wear");
    const crew = screen.getByRole("combobox", { name: "Crew when units fail (optional)" });
    expect(within(crew).getByRole("option", { name: "Default (moves to working units)" })).toBe(
      within(crew).getAllByRole("option")[0],
    );
    await user.selectOptions(crew, "stays with its own units");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "wear", path: "/crew", value: "stays" },
    ]);
    await user.type(
      screen.getByRole("textbox", { name: "Stop when this many units have failed (optional)" }),
      "3{Enter}",
    );
    await settled(toolbar);
    expect(service.component("wear")?.params).toMatchObject({ crew: "stays", stop_at_failed: 3 });
  });

  it("names an assemble's parts, which become its input ports", { timeout: 20_000 }, async () => {
    const model = coffeeShop();
    model.components?.push({ id: "kit", type: "assemble", params: {}, ui: { x: 0, y: 200 } });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "kit");
    await user.type(screen.getByRole("textbox", { name: "Add to parts" }), "wheel{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "kit", path: "/parts", value: { wheel: 1 } },
    ]);
    await user.clear(screen.getByRole("textbox", { name: "wheel" }));
    await user.type(screen.getByRole("textbox", { name: "wheel" }), "2{Enter}");
    await settled(toolbar);
    expect(service.component("kit")?.params.parts).toEqual({ wheel: 2 });
    await waitFor(() => expect(node("kit").querySelectorAll(".port.target")).toHaveLength(1));
  });

  it("gives each item type its number, its time and its set-ups (issue 1164)", {
    timeout: 20_000,
  }, async () => {
    const { fake, service, toolbar, user } = renderCanvas({ model: coffeeShop() });
    await select(user, "till");
    const types = screen.getByRole("group", { name: "Item types (optional)" });
    await user.type(within(types).getByRole("textbox", { name: "Attribute" }), "product{Enter}");
    await settled(toolbar);
    for (const name of ["bread", "cake"]) {
      const add = within(types).getByRole("textbox", { name: "Add to types" });
      await user.type(add, `${name}{Enter}`);
      await settled(toolbar);
    }
    expect(service.component("till")?.params.types).toEqual({
      attribute: "product",
      each: { bread: { equals: 1 }, cake: { equals: 2 } },
    });
    const cake = within(types).getByRole("group", { name: "cake" });
    expect(within(cake).getByRole("textbox", { name: "When the attribute is" })).toHaveValue("2");
    const menu = within(cake).getByRole("combobox", { name: "Add a set-up time of cake after" });
    expect(within(menu).queryByRole("option", { name: "cake" })).toBeNull();
    await user.selectOptions(menu, "bread");
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      {
        edit: "set_setting",
        id: "till",
        path: "/types/each/cake/setup_after",
        value: { bread: { dist: "constant", value: "1 min" } },
      },
    ]);
    expect(within(cake).getByRole("group", { name: "bread" })).toBeVisible();
    expect(within(cake).queryByRole("combobox", { name: /^Add a set-up/ })).toBeNull();
  });

  it("opens on the settings, and lists above them only what no field shows (issue 596)", async () => {
    const model = coffeeShop();
    model.components?.push({ id: "shelf", type: "store", params: {}, ui: { x: 0, y: 200 } });
    const at = (model.components?.length ?? 0) - 1;
    const validate = () => [
      issue("E122", "Missing.", `/components/${at}/params/order_quantity`),
      issue("E131", "The 'out' port of 'shelf' is not connected.", `/components/${at}`),
    ];
    const { user } = renderCanvas({ model, validate });
    await screen.findAllByText(/^1 error, 1 to fill in/);
    await select(user, "shelf");
    const panel = screen.getByRole("complementary", { name: /settings$/ });
    const quantity = await within(panel).findByRole("textbox", {
      name: "Order quantity (or Order up to: one is needed)",
    });
    expect(
      within(panel).getByRole("textbox", {
        name: "Order up to (or Reorder point with Order quantity: one is needed)",
      }),
    ).toBeVisible();
    const headings = within(panel)
      .getAllByRole("heading", { level: 3 })
      .map((heading) => heading.textContent);
    expect(headings).toEqual(["Settings", "Connections", "Name and place"]);
    const listed = panel.querySelector(".issues");
    expect(listed).toHaveTextContent(/^shelf leads nowhere/);
    expect(listed).not.toHaveTextContent("orders");
    expect(quantity.closest(".panel-field")).toHaveTextContent(/To fill in/);
  });

  // Review of PR #373: an object with fixed fields (`arrival_rate`) has a field per key.
  it("edits a source's arrival rate, its period and its pieces, field by field", {
    timeout: 20_000,
  }, async () => {
    const model = coffeeShop();
    model.components?.push({ id: "rush", type: "source", params: {}, ui: { x: 0, y: 200 } });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await select(user, "rush");
    const group = screen.getByRole("group", {
      name: "Arrival rate (or Interarrival: one is needed)",
    });
    // Issue 424: one piece is "Piece 1"; the period's default, with no period set, in the
    // largest unit it reaches.
    expect(within(group).getByText("Default: 1 d")).toBeVisible();
    await user.click(within(group).getByRole("button", { name: "Add a piece" }));
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_setting", id: "rush", path: "/arrival_rate", value: { pieces: [{}] } },
    ]);
    const piece = within(group).getByRole("group", { name: "Piece 1" });
    // A rate has a unit menu, per hour first, as a time has.
    const unit = within(piece).getByRole("combobox", { name: "Unit of Rate" });
    expect(unit).toHaveValue("1/h");
    expect(
      within(unit)
        .getAllByRole("option")
        .map((item) => item.textContent),
    ).toEqual(["per hour", "per minute", "per second", "per day"]);
    await user.type(within(piece).getByRole("textbox", { name: "Rate" }), "75{Enter}");
    await settled(toolbar);
    expect(service.component("rush")?.params.arrival_rate).toEqual({
      pieces: [{ rate: "75 1/h" }],
    });
    // A rate takes no parameter (judge decision on #359): its parameter controls are hidden.
    const ticks = within(piece)
      .getAllByRole("checkbox", { name: /^Use parameter for/ })
      .map((item) => item.getAttribute("aria-label"));
    expect(ticks).toHaveLength(2); // start and end only
    expect(within(piece).getByRole("button", { name: "Remove piece 1" })).toBeVisible();
    expect(ticks.some((label) => /rate/i.test(label ?? ""))).toBe(false);
    // The whole table can be removed, so the source can take an interarrival time again.
    await user.click(within(group).getByRole("button", { name: "Remove arrival rate" }));
    await settled(toolbar);
    expect(service.component("rush")?.params.arrival_rate).toBeUndefined();
  });
});

describe("the Parameters section", () => {
  it("creates, edits, clears and removes parameters without a scenario", async () => {
    const { fake, service, toolbar, user } = renderCanvas({ model: emptyModel() });
    await settled(toolbar);
    const form = screen.getByRole("form", { name: "Add parameter" });
    await user.type(within(form).getByRole("textbox", { name: "Id" }), "rate");
    await user.selectOptions(within(form).getByRole("combobox", { name: "Type" }), "quantity");
    await user.type(within(form).getByRole("textbox", { name: "Value" }), "2 min");
    await user.type(within(form).getByRole("textbox", { name: "Max (optional)" }), "5 min");
    await user.click(within(form).getByRole("button", { name: "Add parameter" }));
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([
      [{ edit: "set_parameter", id: "rate", type: "quantity", value: "2 min", max: "5 min" }],
    ]);
    const row = screen.getByRole("group", { name: "rate" });
    await user.clear(within(row).getByRole("textbox", { name: "Value" }));
    await user.type(within(row).getByRole("textbox", { name: "Value" }), "3 min{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)[1]).toEqual([{ edit: "set_parameter", id: "rate", value: "3 min" }]);
    await user.selectOptions(
      within(screen.getByRole("group", { name: "rate" })).getByRole("combobox", { name: "Type" }),
      "number",
    );
    await settled(toolbar);
    expect(sentEdits(fake)[2]).toEqual([{ edit: "set_parameter", id: "rate", type: "number" }]);
    await user.clear(
      within(screen.getByRole("group", { name: "rate" })).getByRole("textbox", {
        name: "Max (optional)",
      }),
    );
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(service.model.parameters?.rate).toEqual({ value: "3 min", type: "number" });
    // Cleared with an edit (issue 262), not by writing the whole model.
    expect(sentEdits(fake)[3]).toEqual([
      { edit: "remove_parameter_field", id: "rate", field: "max" },
    ]);
    expect(fake.requested("PUT", MODEL)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Remove rate" }));
    await settled(toolbar);
    expect(service.model.parameters).toEqual({});
    expect(service.model.experiments?.[0]?.scenarios).toBeUndefined();
  });

  it("gives a quantity a unit and clears it, one edit each (issue 584)", async () => {
    const { fake, service, toolbar, user } = renderCanvas({
      model: { ...coffeeShop(), parameters: { baristas: { type: "integer", value: 2 } } },
    });
    await drawn("till");
    await settled(toolbar);
    const row = (id: string) => within(screen.getByRole("group", { name: id }));
    // Only a quantity takes a unit.
    expect(row("baristas").queryByRole("textbox", { name: "Unit (optional)" })).toBeNull();
    const form = within(screen.getByRole("form", { name: "Add parameter" }));
    expect(form.queryByRole("textbox", { name: "Unit (optional)" })).toBeNull();
    await user.type(form.getByRole("textbox", { name: "Id" }), "beta");
    await user.selectOptions(form.getByRole("combobox", { name: "Type" }), "quantity");
    await user.type(form.getByRole("textbox", { name: "Value" }), "0.5 1/d");
    await user.type(form.getByRole("textbox", { name: "Unit (optional)" }), "1/d");
    await user.click(form.getByRole("button", { name: "Add parameter" }));
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([
      [{ edit: "set_parameter", id: "beta", type: "quantity", value: "0.5 1/d", unit: "1/d" }],
    ]);
    const unit = () => row("beta").getByRole("textbox", { name: "Unit (optional)" });
    await user.clear(unit());
    await user.type(unit(), "1/h{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)[1]).toEqual([{ edit: "set_parameter", id: "beta", unit: "1/h" }]);
    await user.clear(unit());
    await user.keyboard("{Enter}");
    await settled(toolbar);
    expect(sentEdits(fake)[2]).toEqual([
      { edit: "remove_parameter_field", id: "beta", field: "unit" },
    ]);
    expect(service.model.parameters?.beta).toEqual({ type: "quantity", value: "0.5 1/d" });
  });

  it("shows the service's refusal when a used parameter is removed", async () => {
    const { toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Remove tills" }));
    expect(await screen.findByText("Parameter 'tills' is still used.")).toBeVisible();
  });
});

describe("other screens and states", () => {
  it("lists every block in a table whose Select buttons select it", async () => {
    const { user } = renderCanvas();
    await drawn("till");
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(4);
    await user.click(within(table).getByRole("button", { name: "Select till" }));
    expect(await screen.findByRole("textbox", { name: "Id" })).toHaveValue("till");
  });

  it("says when the service refuses the model, or the project's events stop", async () => {
    const { fake, toolbar } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    act(() => fake.sockets[0]?.serverClose(1011, "gone"));
    expect(await screen.findByText(LOST_CONTACT)).toBeVisible();
  });

  it("says when its opening view is settled, so a test acts on the view it will keep (#649)", async () => {
    const frames: FrameRequestCallback[] = [];
    const held = vi
      .spyOn(window, "requestAnimationFrame")
      .mockImplementation((callback) => frames.push(callback));
    renderCanvas();
    // The blocks are drawn, and the view has not moved: React Flow makes no fit of its own (#753).
    await waitFor(() => node("till"));
    const area = screen.getByRole("region", { name: "Canvas" });
    const view = area.querySelector<HTMLElement>(".react-flow__viewport") as HTMLElement;
    expect(view.style.transform).toBe("translate(0px) scale(1)");
    expect(area).toHaveAttribute("data-fitted", "false");
    held.mockRestore();
    act(() => {
      for (const callback of frames.splice(0)) callback(0);
    });
    await fitted();
    expect(view.style.transform).toBe("translate(106.5px, 252px) scale(1)");
  });

  it("zooms with its buttons and keys, between 20% and 200%", async () => {
    const { toolbar, user } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    // The keys go to the canvas region, not to a block: zooming in can take a block out of
    // view, and React Flow then stops drawing it (onlyRenderVisibleElements).
    const area = screen.getByRole("region", { name: "Canvas" });
    await user.click(screen.getByRole("button", { name: /Set to 100%/ }));
    await waitFor(() => expect(screen.getByRole("button", { name: /^Zoom 100%/ })).toBeVisible());
    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    await waitFor(() => expect(screen.getByRole("button", { name: /^Zoom 120%/ })).toBeVisible());
    for (let press = 0; press < 20; press += 1)
      fireEvent.keyDown(area, { key: "-", ctrlKey: true });
    await waitFor(() => expect(screen.getByRole("button", { name: /^Zoom 20%/ })).toBeVisible());
    for (let press = 0; press < 20; press += 1)
      fireEvent.keyDown(area, { key: "=", ctrlKey: true });
    await waitFor(() => expect(screen.getByRole("button", { name: /^Zoom 200%/ })).toBeVisible());
    fireEvent.keyDown(area, { key: "1", ctrlKey: true });
    await waitFor(() => expect(screen.getByRole("button", { name: /^Zoom 100%/ })).toBeVisible());
  });
});

describe("the blank canvas (#95; owner decision #188, option A)", () => {
  it("guides the first block and holds Run back with its reason", async () => {
    const model = { ...coffeeShop(), components: [], connections: [] };
    const { toolbar } = renderCanvas({
      model,
      validate: () => [
        {
          code: "W204",
          severity: "warning",
          component: null,
          path: "/components",
          message:
            "The model has no blocks: 'components' is empty, so a run has nothing to simulate.",
          hint: null,
        },
      ],
    });
    await settled(toolbar);
    expect(await screen.findByRole("note", { name: "An empty model" })).toHaveTextContent(
      /Drag a block from the palette/,
    );
    const run = within(toolbar).getByRole("button", { name: "Run" });
    expect(run).toHaveAttribute("aria-disabled", "true");
    expect(within(toolbar).getByText(EMPTY_MODEL)).toBeVisible();
  });
});

describe("why Run waits", () => {
  const base: SessionState = {
    status: "ready",
    types: null,
    loadProblem: null,
    model: emptyModel(),
    rowKeys: NO_ROWS,
    revision: 1,
    issues: [],
    checking: false,
    saving: false,
    failing: false,
    refusal: null,
    unsaved: [],
    undoLabel: null,
    redoLabel: null,
    reloads: 0,
    baseline: null,
    outside: null,
    reviewNotice: null,
    writers: {},
    hearing: { revision: 0, renames: [], heard: {} },
    told: [],
    eventsClosed: null,
    busy: false,
    starting: false,
    renamed: {},
    dataChanges: 0,
    runChanges: 0,
  };
  const error: Issue = {
    code: "E122",
    severity: "error",
    component: "a",
    path: "/components/0",
    message: "m",
    hint: null,
  };

  it("waits for a block when the service says the model has none (#95; #188, option A)", () => {
    const empty: Issue = {
      code: "W204",
      severity: "warning",
      component: null,
      path: "/components",
      message: "The model has no blocks: 'components' is empty, so a run has nothing to simulate.",
      hint: null,
    };
    expect(runBlocked({ ...base, issues: [empty] })).toEqual({
      reason: EMPTY_MODEL,
      pointer: "empty",
    });
    // An error is named first.
    expect(runBlocked({ ...base, issues: [error, empty] })?.pointer).toBe("errors");
  });

  it("waits for a first item in a domain that the service does not warn for (issue 585)", () => {
    const model = { domain: "system_dynamics", components: [] };
    expect(runBlocked({ ...base, model })).toEqual({
      reason: "Add a stock to run the model.",
      pointer: "empty",
    });
    const components = [{ id: "bag", type: "stock", params: {} }];
    expect(runBlocked({ ...base, model: { ...model, components } })).toBeNull();
  });

  it("names the first reason, with the pointer to show", () => {
    expect(runBlocked(base)).toBeNull();
    expect(runBlocked({ ...base, issues: [{ ...error, severity: "warning" }] })).toBeNull();
    expect(runBlocked({ ...base, issues: [error, error] })).toEqual({
      reason: "2 errors. Fix them to run.",
      pointer: "errors",
    });
    // One issue stands for those a long list leaves out (#702).
    expect(runBlocked({ ...base, issues: [{ ...error, code: "E199", path: "" }] })).toEqual({
      reason: "At least 1 error. Fix them to run.",
      pointer: "errors",
    });
    expect(runBlocked({ ...base, issues: [error], checking: true })).toEqual({
      reason: "Checking…",
      pointer: "busy",
    });
    expect(runBlocked({ ...base, checking: true, saving: true })).toEqual({
      reason: "Saving…",
      pointer: "busy",
    });
    expect(runBlocked({ ...base, busy: true, starting: true })).toEqual({
      reason: "Starting the run…",
      pointer: "busy",
    });
    expect(runBlocked({ ...base, saving: true, failing: true })?.reason).toBe(
      "Not saved: the service is not answering. Retrying.",
    );
  });

  it("has no save button: every edit is saved", async () => {
    const { toolbar } = renderCanvas();
    await drawn("till");
    await settled(toolbar);
    expect(screen.queryByRole("button", { name: /^Save/ })).toBeNull();
  });
});

describe("while a write awaits its answer (review of PR #45)", () => {
  const busyStatus = (toolbar: HTMLElement) =>
    waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saving…"));

  it("takes no other change: controls say so, keys are ignored, and nothing is sent", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "exit");
    const open = fake.holdWrites();
    fireEvent.keyDown(node("exit"), { key: "ArrowRight" });
    await busyStatus(toolbar);
    expect(screen.getByRole("region", { name: "Canvas" }).closest("[aria-busy]")).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(screen.getByRole("button", { name: "Sink" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "Delete" })).toHaveAttribute("aria-disabled", "true");
    expect(within(toolbar).getByRole("button", { name: "Undo" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    fireEvent.keyDown(node("exit"), { key: "ArrowRight" });
    fireEvent.keyDown(node("exit"), { key: "Delete" });
    fireEvent.keyDown(document.body, { key: "z", ctrlKey: true });
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText(WAIT)).toBeVisible();
    open();
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "set_ui", id: "exit", ui: { x: 488, y: 0 } }]]);
    expect(fake.requested("PUT", MODEL)).toEqual([]);
  });

  it("sends a keyboard move made just before the canvas closes", async () => {
    const { fake, service, user } = renderCanvas();
    await select(user, "exit");
    fireEvent.keyDown(node("exit"), { key: "ArrowDown" });
    cleanup();
    await waitFor(() => expect(service.component("exit")?.ui).toEqual({ x: 480, y: 8 }));
    expect(sentEdits(fake)).toHaveLength(1);
  });

  it("saves a unit picked while a write awaits its answer after it", async () => {
    const { fake, service, toolbar, user } = renderCanvas({
      model: {
        ...coffeeShop(),
        components: [
          ...(coffeeShop().components ?? []),
          {
            id: "server_1",
            type: "server",
            params: { service: { dist: "exponential", mean: "1 s" } },
            ui: { x: 0, y: 200 },
          },
        ],
      },
    });
    await select(user, "server_1");
    const open = fake.holdWrites();
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "S{Enter}");
    await busyStatus(toolbar);
    const unit = screen.getByRole("combobox", { name: "Unit of Mean" });
    await user.selectOptions(unit, "min");
    expect(unit).toHaveValue("min");
    expect(sentEdits(fake)).toHaveLength(1);
    open();
    await waitFor(() => expect(sentEdits(fake)).toHaveLength(2));
    await settled(toolbar);
    expect(service.component("server_1")?.params.service).toEqual({
      dist: "exponential",
      mean: "1 min",
    });
    expect(screen.getByRole("combobox", { name: "Unit of Mean" })).toHaveValue("min");
  });

  it("refuses to remove a row while a row is being removed, so no index shifts under it", async () => {
    const { fake, service, toolbar, user } = renderCanvas({
      model: {
        ...coffeeShop(),
        components: [
          ...(coffeeShop().components ?? []),
          {
            id: "shifts",
            type: "schedule",
            params: { shifts: [{ capacity: 1 }, { capacity: 2 }] },
            ui: { x: 0, y: 200 },
          },
        ],
      },
    });
    await select(user, "shifts");
    const open = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove shift 1" }));
    await busyStatus(toolbar);
    await user.click(screen.getByRole("button", { name: "Remove shift 1" }));
    expect(await screen.findByText(WAIT)).toBeVisible();
    open();
    await settled(toolbar);
    expect(sentEdits(fake)).toHaveLength(1);
    expect(service.component("shifts")?.params.shifts).toEqual([{ capacity: 2 }]);
  });

  it("does not let a block be dragged, nor ports connected", async () => {
    const { fake, toolbar, user } = renderCanvas();
    await select(user, "exit");
    expect(node("exit")).toHaveClass("draggable");
    const open = fake.holdWrites();
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "Door{Enter}");
    await busyStatus(toolbar);
    expect(node("exit")).not.toHaveClass("draggable");
    expect(node("till")).not.toHaveClass("draggable");
    expect(node("till").querySelector(".port.source")).not.toHaveClass("connectable");
    open();
    await settled(toolbar);
    expect(node("exit")).toHaveClass("draggable");
    expect(node("till").querySelector(".port.source")).toHaveClass("connectable");
  });

  it("keeps a commit and saves it after the write under way", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "exit");
    const open = fake.holdWrites();
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "Door{Enter}");
    await busyStatus(toolbar);
    const x = screen.getByRole("textbox", { name: "x" });
    await user.clear(x);
    await user.type(x, "512{Enter}");
    expect(x).toHaveValue("512");
    expect(sentEdits(fake)).toEqual([[{ edit: "set_label", id: "exit", label: "Door" }]]);
    open();
    await waitFor(() => expect(sentEdits(fake)).toHaveLength(2));
    await settled(toolbar);
    expect(screen.queryByText(/Not saved/)).toBeNull();
    expect(screen.getByRole("textbox", { name: "x" })).toHaveValue("512");
    expect(service.component("exit")?.ui).toEqual({ x: 512, y: 0 });
  });

  it("saves a value in its own row when a row before it is removed meanwhile", async () => {
    const { fake, service, toolbar, user } = renderCanvas({
      model: {
        ...coffeeShop(),
        components: [
          ...(coffeeShop().components ?? []),
          {
            id: "shifts",
            type: "schedule",
            params: { shifts: [{ capacity: 1 }, { capacity: 2 }, { capacity: 3 }] },
            ui: { x: 0, y: 200 },
          },
        ],
      },
    });
    await select(user, "shifts");
    const open = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove shift 1" }));
    await busyStatus(toolbar);
    const second = within(screen.getByRole("group", { name: "Shift 2" })).getByRole("textbox", {
      name: "Capacity",
    });
    await user.clear(second);
    await user.type(second, "9{Enter}");
    open();
    await waitFor(() => expect(sentEdits(fake)).toHaveLength(2));
    await settled(toolbar);
    expect(screen.queryByText(/Not saved/)).toBeNull();
    expect(service.component("shifts")?.params.shifts).toEqual([{ capacity: 9 }, { capacity: 3 }]);
    const shown = [1, 2].map((row) =>
      within(screen.getByRole("group", { name: `Shift ${row}` })).getByRole("textbox", {
        name: "Capacity",
      }),
    );
    expect(shown.map((box) => (box as HTMLInputElement).value)).toEqual(["9", "3"]);
  });

  it("shows the saved value in a box whose draft was not committed when the model changes", async () => {
    const { fake, service, user } = renderCanvas();
    await select(user, "exit");
    const y = screen.getByRole("textbox", { name: "y" });
    await user.clear(y);
    await user.type(y, "77");
    // Another client's change arrives: the model shown changes, and so does the box.
    service.outsideWrite((model) => {
      (model.components?.[0] as { label?: string }).label = "In";
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await waitFor(() => expect(node("arrivals")).toHaveTextContent("In"));
    expect(screen.getByRole("textbox", { name: "y" })).toHaveValue("0");
    expect(sentEdits(fake)).toEqual([]);
  });

  it("refuses a rename of a block renamed by the write in flight; no id is reused under it", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "till");
    const open = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Undo" }));
    const id = screen.getByRole("textbox", { name: "Id" });
    await user.clear(id);
    await user.type(id, "a{Enter}");
    await busyStatus(toolbar);
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Discipline (optional)" }),
      "lifo",
    );
    expect(await screen.findByText(WAIT)).toBeVisible();
    open();
    await settled(toolbar);
    expect(sentEdits(fake)).toEqual([[{ edit: "rename_component", id: "till", new_id: "a" }]]);
    expect(service.component("a")?.params.discipline).toBeUndefined();
  });
});

describe("reviewing an outside change (AKS-137)", () => {
  const panel = () => screen.getByRole("complementary", { name: "Block settings" });

  async function outsideWrite(
    fake: FakeService,
    service: ModelService,
    client: string | null = "script",
  ) {
    service.outsideWrite((model) => {
      const till = model.components?.find((item) => item.id === "till");
      if (till) till.params.capacity = 2;
      model.components?.push({ id: "queue_1", type: "queue", params: {}, ui: { x: 0, y: 200 } });
      model.components = model.components?.filter((item) => item.id !== "exit");
      model.connections = model.connections?.filter((item) => item.to !== "exit.in");
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client }));
    await drawn("queue_1");
  }

  it("names the client, clears undo and marks what was added, changed and removed", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "till");
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "A{Enter}");
    await settled(toolbar);
    await outsideWrite(fake, service);
    expect(
      screen.getByText(
        "The model was changed by a script (script). The canvas has been reloaded; undo history was cleared.",
      ),
    ).toBeVisible();
    expect(within(toolbar).getByRole("button", { name: "Undo" })).toBeDisabled();
    expect(within(toolbar).getByRole("button", { name: "4 changes to review" })).toBeVisible();
    expect(node("till").querySelector(".block")).toHaveClass("block-mark-changed");
    expect(node("till")).toHaveTextContent("Changed");
    expect(node("till")).toHaveAttribute(
      "aria-label",
      expect.stringContaining("changed by another client, to review"),
    );
    expect(node("queue_1").querySelector(".block")).toHaveClass("block-mark-added");
    expect(node("ghost:exit")).toHaveTextContent("Removed");
    expect(document.querySelector(".react-flow__edge.review-removed")).not.toBeNull();
    // The list, with nothing selected: one row per change.
    await user.click(within(toolbar).getByRole("button", { name: "4 changes to review" }));
    const list = within(panel()).getByRole("region", { name: "4 changes to review" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((item) => item.firstChild?.textContent),
    ).toEqual([
      "Changed: block till (capacity: tills → 2)",
      "Added: block queue_1",
      "Removed: block exit",
      "Removed: connection till.out",
    ]);
    await waitFor(() => expect(document.getElementById("review-heading")).toHaveFocus());
  });

  it("lists a rename made elsewhere as one change, marked on the renamed block (issue 263)", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    service.outsideWrite((model) => {
      const till = model.components?.find((item) => item.id === "till");
      if (till) till.id = "counter";
      for (const connection of model.connections ?? []) {
        connection.from = connection.from.replace(/^till\./, "counter.");
        connection.to = connection.to.replace(/^till\./, "counter.");
      }
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await drawn("counter");
    expect(node("counter").querySelector(".block")).toHaveClass("block-mark-changed");
    await user.click(within(toolbar).getByRole("button", { name: "1 change to review" }));
    const list = within(panel()).getByRole("region", { name: "1 change to review" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((item) => item.firstChild?.textContent),
    ).toEqual(["Renamed: block till → counter (2 references)"]);
    await user.click(
      within(list).getByRole("button", { name: "Reject the change to block till → counter" }),
    );
    await settled(toolbar);
    expect(service.model).toEqual(coffeeShop());
    // Taken back by the service's own rename, not a whole-model write (issue 498).
    expect(fake.requested("POST", `${MODEL}/edits`).at(-1)?.body).toMatchObject({
      edits: [{ edit: "rename_component", id: "counter", new_id: "till" }],
    });
  });

  it("accepts a rename made elsewhere as one change, writing nothing (review of PR #505)", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    service.outsideWrite((model) => {
      const till = model.components?.find((item) => item.id === "till");
      if (till) till.id = "counter";
      for (const connection of model.connections ?? []) {
        connection.from = connection.from.replace(/^till\./, "counter.");
        connection.to = connection.to.replace(/^till\./, "counter.");
      }
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await drawn("counter");
    await user.click(within(toolbar).getByRole("button", { name: "1 change to review" }));
    const list = within(panel()).getByRole("region", { name: "1 change to review" });
    const writes = fake.requests.filter((request) => request.method !== "GET").length;
    await user.click(
      within(list).getByRole("button", { name: "Accept the change to block till → counter" }),
    );
    await waitFor(() =>
      expect(node("counter").querySelector(".block")).not.toHaveClass("block-mark-changed"),
    );
    expect(within(toolbar).queryByRole("button", { name: /change to review/ })).toBeNull();
    const after = fake.requests.filter((request) => request.method !== "GET");
    expect(after.slice(writes).filter((request) => !request.path.endsWith("/validate"))).toEqual(
      [],
    );
  });

  it("takes a rename in when the user's own change builds on it, and says so (judge's decision)", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    service.outsideWrite((model) => {
      const till = model.components?.find((item) => item.id === "till");
      if (till) till.id = "counter";
      for (const connection of model.connections ?? []) {
        connection.from = connection.from.replace(/^till\./, "counter.");
        connection.to = connection.to.replace(/^till\./, "counter.");
      }
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await drawn("counter");
    await select(user, "counter");
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "Front{Enter}");
    await settled(toolbar);
    const text =
      "Your change builds on the renamed block, so the rename till → counter was accepted. To take it back, rename the block.";
    expect(await screen.findByText(text)).toBeVisible();
    expect(node("counter").querySelector(".block")).not.toHaveClass("block-mark-changed");
    expect(within(toolbar).queryByRole("button", { name: /change to review/ })).toBeNull();
    const notice = screen.getByText(text).closest("p") as HTMLElement;
    await user.click(within(notice).getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(text)).toBeNull();
  });

  it("rejects one change with a whole-model write and base_revision, an undo step", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    await outsideWrite(fake, service);
    await settled(toolbar);
    await user.click(
      within(panel()).getByRole("button", { name: "Reject the change to block till" }),
    );
    await settled(toolbar);
    expect(fake.requested("PUT", MODEL).at(-1)?.search).toBe("?base_revision=4");
    expect(service.component("till")?.params.capacity).toEqual({ $param: "tills" });
    expect(service.component("queue_1")).toBeDefined();
    expect(node("till").querySelector(".block")).not.toHaveClass("block-mark");
    expect(within(toolbar).getByRole("button", { name: "3 changes to review" })).toBeVisible();
    expect(
      within(toolbar).getByRole("button", { name: "Undo: reject the change to block till" }),
    ).toBeEnabled();
    // Reject puts a removed block back, with its connection when that is rejected too.
    await user.click(
      within(panel()).getByRole("button", { name: "Reject the change to block exit" }),
    );
    await settled(toolbar);
    await user.click(
      within(panel()).getByRole("button", { name: "Reject the change to connection till.out" }),
    );
    await settled(toolbar);
    await drawn("exit");
    expect(service.model.connections).toEqual(coffeeShop().connections);
  });

  it("accepts without writing, one change or all, and Reject all restores every change", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    await outsideWrite(fake, service);
    await settled(toolbar);
    const writes = fake.requests.filter((request) => request.method !== "GET").length;
    await user.click(
      within(panel()).getByRole("button", { name: "Accept the change to block queue_1" }),
    );
    expect(within(toolbar).getByRole("button", { name: "3 changes to review" })).toBeVisible();
    expect(node("queue_1").querySelector(".block")).not.toHaveClass("block-mark");
    await user.click(within(panel()).getByRole("button", { name: "Reject all" }));
    await settled(toolbar);
    expect(fake.requests.filter((request) => request.method !== "GET").length).toBeGreaterThan(
      writes,
    );
    const back = coffeeShop();
    back.components?.push({ id: "queue_1", type: "queue", params: {}, ui: { x: 0, y: 200 } });
    expect(service.model).toEqual(back);
    expect(within(toolbar).queryByRole("button", { name: /changes? to review/ })).toBeNull();

    await outsideWrite(fake, service, "mcp");
    expect(screen.getByText(/changed by an assistant \(mcp\)/)).toBeVisible();
    await user.click(within(panel()).getByRole("button", { name: "Accept all" }));
    expect(within(toolbar).queryByRole("button", { name: /changes? to review/ })).toBeNull();
    expect(document.querySelector(".react-flow__node-ghost")).toBeNull();
  });

  it("shows a changed block's fields, old beside new, when it is selected", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    await outsideWrite(fake, service);
    await select(user, "till");
    const review = within(panel()).getByRole("region", { name: /by another client/ });
    expect(review).toHaveTextContent("capacity: tills → 2");
    // The field's path stays in reach, as its tooltip (spec 3; issue 264).
    expect(within(review).getByText("capacity")).toHaveAttribute("title", "/params/capacity");
    await user.click(
      within(review).getByRole("button", { name: "Accept the change to block till" }),
    );
    expect(within(panel()).queryByRole("region", { name: /by another client/ })).toBeNull();
  });

  it("refuses Accept and Reject while a write awaits its answer, and says so", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await settled(toolbar);
    await outsideWrite(fake, service);
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.click(
      within(panel()).getByRole("button", { name: "Reject the change to block till" }),
    );
    const accept = within(panel()).getByRole("button", {
      name: "Accept the change to block queue_1",
    });
    await waitFor(() => expect(accept).toHaveAttribute("aria-disabled", "true"));
    await user.click(accept);
    expect(screen.getByText(WAIT)).toBeVisible();
    expect(within(toolbar).getByRole("button", { name: "4 changes to review" })).toBeVisible();
    release();
    await settled(toolbar);
    expect(fake.requested("PUT", MODEL)).toHaveLength(1);
    expect(within(toolbar).getByRole("button", { name: "3 changes to review" })).toBeVisible();
  });

  it("says a change was not saved when it raced another client's (409 E181)", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "till");
    await settled(toolbar);
    service.outsideWrite((model) => {
      model.meta = { name: "Cafe" };
    });
    await user.type(screen.getByRole("textbox", { name: "Label (optional)" }), "A{Enter}");
    expect(
      await screen.findByText(
        "Your last change was not saved because the model had just been changed by another program. Please make it again.",
      ),
    ).toBeVisible();
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "ui" }));
    expect(screen.getByText(/had just been changed in another window \(ui\)/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(/had just been changed/)).toBeNull();
    expect(within(toolbar).getByRole("button", { name: "1 change to review" })).toBeVisible();
  });

  it("marks, rejects and accepts parameters named like Object.prototype's members (review of PR #46)", async () => {
    const model = coffeeShop();
    model.components?.push({ id: "odd", type: "constructor", params: {}, ui: { x: 0, y: 200 } });
    const { fake, service, toolbar, user } = renderCanvas({ model });
    await settled(toolbar);
    expect(node("odd")).toHaveAttribute("aria-label", "odd, Constructor");
    service.outsideWrite((written) => {
      written.parameters = JSON.parse(
        `{"tills": {"value": 1, "type": "integer", "min": 1, "max": 5},
          "constructor": {"value": 1, "type": "integer"}, "__proto__": {"value": 2, "type": "integer"},
          "toString": {"value": 3, "type": "integer"}, "hasOwnProperty": {"value": 4, "type": "integer"}}`,
      );
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    const list = await within(panel()).findByRole("region", { name: "4 changes to review" });
    expect(within(list).getByText("Added: parameter __proto__")).toBeVisible();
    await user.click(
      within(list).getByRole("button", { name: "Reject the change to parameter constructor" }),
    );
    await settled(toolbar);
    expect(Object.hasOwn(service.model.parameters ?? {}, "constructor")).toBe(false);
    expect(Object.hasOwn(service.model.parameters ?? {}, "__proto__")).toBe(true);
    await user.click(
      within(panel()).getByRole("button", { name: "Reject the change to parameter __proto__" }),
    );
    await settled(toolbar);
    expect(Object.keys(service.model.parameters ?? {})).toEqual([
      "tills",
      "toString",
      "hasOwnProperty",
    ]);
    await user.click(within(panel()).getByRole("button", { name: "Accept all" }));
    expect(within(toolbar).queryByRole("button", { name: /changes? to review/ })).toBeNull();
  });
});

describe("Try a change (AKS-120)", () => {
  it("makes the field a parameter and adds the option beside the current model, in one write", async () => {
    const { fake, service, toolbar, user } = renderCanvas();
    await select(user, "till");
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Try a change to Mean" }));
    const form = screen.getByRole("form", { name: "Try a change to Mean" });
    const tried = within(form).getByRole("textbox", { name: "What value do you want to try?" });
    expect(tried).toHaveValue("1.5 min");
    await user.clear(tried);
    await user.type(tried, "1.2 min");
    await user.type(
      within(form).getByRole("textbox", { name: "Name for the option" }),
      "Faster coffee machine",
    );
    await user.click(within(form).getByRole("button", { name: "Add the option" }));
    await settled(toolbar);
    expect(sentEdits(fake).at(-1)).toEqual([
      { edit: "set_parameter", id: "till_service_mean", value: "1.5 min", type: "quantity" },
      {
        edit: "set_setting",
        id: "till",
        path: "/service/mean",
        value: { $param: "till_service_mean" },
      },
      { edit: "set_scenario", experiment_id: "base", id: "baseline", set: {} },
      {
        edit: "set_scenario",
        experiment_id: "base",
        id: "faster_coffee_machine",
        set: { till_service_mean: "1.2 min" },
      },
    ]);
    expect(service.model.experiments?.[0]?.scenarios).toHaveLength(2);
    // The form went with the model it was filled against; the field now uses the parameter.
    expect(screen.queryByRole("form", { name: "Try a change to Mean" })).toBeNull();
    expect(screen.getByText("= till_service_mean")).toBeVisible();
    expect(screen.getByText(/Added an option to experiment base/)).toBeVisible();
    expect(
      within(toolbar).getByRole("button", {
        name: "Undo: try a change to mean of service of till",
      }),
    ).toBeEnabled();
  });

  it("raises a block and the shift that holds it back together, and says so (issue 1035)", async () => {
    const model = coffeeShop();
    model.components?.push({
      id: "rota",
      type: "schedule",
      params: { target: "till", shifts: [{ start: "6 h", end: "14 h", capacity: 1 }] },
    });
    const shared = structuredClone(model);
    const { fake, toolbar, user } = renderCanvas({ model });
    await select(user, "till");
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Try a change to Capacity" }));
    const form = screen.getByRole("form", { name: "Try a change to Capacity" });
    expect(within(form).getByRole("status")).toBeEmptyDOMElement();
    const tried = within(form).getByRole("textbox", { name: "What value do you want to try?" });
    await user.clear(tried);
    await user.type(tried, "2");
    expect(within(form).getByRole("status")).toHaveTextContent(
      "The option raises capacity of shift 1 of rota to 2 too: the units at work are the smaller of the two.",
    );
    await user.click(within(form).getByRole("button", { name: "Add the option" }));
    await settled(toolbar);
    expect((sentEdits(fake).at(-1) as unknown[]).at(-1)).toMatchObject({
      set: { tills: 2, rota_shifts_0_capacity: 2 },
    });
    expect(screen.getByText(/which raises capacity of shift 1 of rota too\./)).toBeVisible();

    // A parameter that another block uses too is named: the option changes that block as well.
    cleanup();
    shared.parameters = { ...shared.parameters, staff: { value: 1, type: "integer" } };
    for (const item of shared.components ?? []) {
      if (item.id === "rota")
        item.params = { ...item.params, shifts: [{ capacity: { $param: "staff" } }] };
    }
    shared.components?.push({
      id: "grill",
      type: "server",
      params: { capacity: { $param: "staff" } },
    });
    const second = renderCanvas({ model: shared });
    await select(second.user, "till");
    await settled(second.toolbar);
    await second.user.click(screen.getByRole("button", { name: "Try a change to Capacity" }));
    const again = screen.getByRole("textbox", { name: "What value do you want to try?" });
    await second.user.clear(again);
    await second.user.type(again, "2");
    expect(
      screen.getByText(/That changes capacity of grill as well, which uses the same parameter\./),
    ).toBeVisible();
  });

  it("is refused while a write awaits its answer, and says what to do without an experiment", async () => {
    const model = coffeeShop();
    const { fake, toolbar, user } = renderCanvas({ model });
    await select(user, "till");
    await settled(toolbar);
    await user.click(screen.getByRole("button", { name: "Try a change to Mean" }));
    const release = fake.holdWrites();
    await user.click(screen.getByRole("checkbox", { name: "Use parameter for Capacity" }));
    await user.click(screen.getByRole("button", { name: "Add the option" }));
    expect(screen.getByText(WAIT)).toBeVisible();
    release();
    await settled(toolbar);
    const noExperiment = coffeeShop();
    noExperiment.experiments = [];
    cleanup();
    const second = renderCanvas({ model: noExperiment });
    await select(second.user, "till");
    await settled(second.toolbar);
    await second.user.click(screen.getByRole("button", { name: "Try a change to Mean" }));
    expect(screen.getByText("The model has no experiment to add the option to.")).toBeVisible();
    await second.user.click(screen.getByRole("button", { name: "Add the option" }));
    expect(screen.getByText(/Add an experiment on the Study screen first/)).toBeVisible();
    expect(second.fake.requested("POST", `/v1/projects/${PID}/model/edits`)).toHaveLength(0);
  });
});
