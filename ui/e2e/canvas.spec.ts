/**
 * The Canvas against a real service (AKS-136).
 *
 * The first test is AKS-121's gate brought forward: the coffee shop's components,
 * connections and parameter built by pointer alone (dragging from the palette, dragging
 * port to port, choosing in pickers and typing values into fields; no keyboard shortcut)
 * give a model whose `components`, `connections` and `parameters` equal
 * `examples/coffee_shop.json` except `ui`. The others: the events socket reloads the model
 * on another client's write; undo and redo; the keyboard way; WCAG 2.2 AA in both themes.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { block, drop, settled, showModel } from "./palette";
import type { Service } from "./service";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

interface Model {
  parameters: Record<string, unknown>;
  components: { id: string; ui?: unknown; [key: string]: unknown }[];
  connections: unknown[];
  [key: string]: unknown;
}

const example = JSON.parse(
  readFileSync(join(REPOSITORY, "examples", "coffee_shop.json"), "utf8"),
) as Model;

async function openCanvas(
  page: Page,
  service: Service,
  name: string,
  settings: Record<string, unknown> = {},
): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true, ...settings } });
  const made = await service.api("POST", "/v1/projects", { name });
  const pid = (made.body as { id: string }).id;
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText(name).click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  // A new project has no blocks: W204 and the blank canvas's guide (#95).
  await expect(page.locator(".problems [role=status]")).toHaveText("1 warning");
  await expect(page.getByRole("note", { name: "An empty model" })).toBeVisible();
  return pid;
}

async function model(service: Service, pid: string): Promise<Model> {
  return ((await service.api("GET", `/v1/projects/${pid}/model`)).body as { model: Model }).model;
}

/** Leaves a field by clicking the side panel's heading, which commits it. */
async function commit(page: Page): Promise<void> {
  await page.locator(".side-panel h2").first().click();
}

async function rename(page: Page, from: string, to: string): Promise<void> {
  await block(page, from).click();
  await page.getByRole("textbox", { name: "Id" }).fill(to);
  await commit(page);
  await expect(block(page, to)).toBeVisible();
  await settled(page);
}

async function connect(page: Page, from: string, to: string): Promise<void> {
  const source = block(page, from).locator(".react-flow__handle.port.source");
  const target = block(page, to).locator(".react-flow__handle.port.target");
  await source.hover();
  await page.mouse.down();
  await target.hover();
  await page.mouse.up();
  await settled(page);
}

/** Sets the distribution ``setting`` (its group, such as "Service"): a server also has a
 * ``patience`` distribution since #353, so each control is looked up within its group. */
async function distribution(page: Page, setting: string, mean: string): Promise<void> {
  const group = page.getByRole("group", { name: setting });
  await group.getByLabel("Distribution", { exact: true }).selectOption("exponential");
  await settled(page);
  await group.getByLabel("Unit of Mean").selectOption("min");
  await group.getByRole("textbox", { name: "Mean", exact: true }).fill(mean);
  await commit(page);
  await settled(page);
}

test("a coffee shop built by pointer equals the example except ui", async ({
  page,
  service,
  sent,
}) => {
  const pid = await openCanvas(page, service, "Coffee shop");

  await drop(page, "source", 190, 160, "source_1");
  await drop(page, "server", 455, 160, "server_1");
  await drop(page, "sink", 720, 160, "sink_1");
  // A new block holds only what the model needs: no settings until the user sets them.
  expect((await model(service, pid)).components.map((item) => item.params)).toEqual([{}, {}, {}]);

  await rename(page, "source_1", "arrivals");
  await distribution(page, "Interarrival", "2");

  // The parameter, from the side panel, which the project's name opens on the model.
  await page.locator(".react-flow__pane").click({ position: { x: 300, y: 30 } });
  await showModel(page);
  await page.getByText("Add a parameter", { exact: true }).click();
  const form = page.getByRole("form", { name: "Add parameter" });
  await form.getByRole("textbox", { name: "Id" }).fill("tills");
  await form.getByRole("combobox", { name: "Type" }).selectOption("integer");
  await form.getByRole("textbox", { name: "Value" }).fill("1");
  await form.getByRole("textbox", { name: "Min (optional)" }).fill("1");
  await form.getByRole("textbox", { name: "Max (optional)" }).fill("5");
  await form.getByRole("button", { name: "Add parameter" }).click();
  await settled(page);

  await rename(page, "server_1", "till");
  await page.getByRole("checkbox", { name: "Use parameter for Capacity" }).check();
  await page.getByRole("combobox", { name: "Parameter for Capacity" }).selectOption("tills");
  await settled(page);
  await distribution(page, "Service", "1.5");

  await rename(page, "sink_1", "exit");

  await connect(page, "arrivals", "till");
  await connect(page, "till", "exit");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await expect(page.getByRole("button", { name: "Run", exact: true })).not.toHaveAttribute(
    "aria-disabled",
    "true",
  );

  const saved = await model(service, pid);
  expect(saved.components.map(({ ui: _ui, ...rest }) => rest)).toEqual(example.components);
  expect(saved.connections).toEqual(example.connections);
  expect(saved.parameters).toEqual(example.parameters);

  // Every request went to a documented /v1 route (spec 3; AKS-121 checks the whole log).
  const routes = new Set(
    sent.map(
      (request) =>
        `${request.method} ${request.path
          .replace(/\/projects\/[0-9a-f-]{36}(?=\/|$)/, "/projects/{pid}")
          .replace(/\/schema\/components\/[a-z_]+$/, "/schema/components/{type}")}`,
    ),
  );
  expect(routes).toEqual(
    new Set([
      "GET /v1/settings",
      "GET /v1/projects",
      // Opening a project from Recent projects notes the time (#97).
      "PATCH /v1/projects/{pid}",
      "GET /v1/templates",
      "GET /v1/schema",
      "GET /v1/schema/components/{type}",
      "GET /v1/projects/{pid}/model",
      // The last answer beside the model (issue 845).
      "GET /v1/projects/{pid}/runs",
      // How many runs go at a time, for the run count beside it (issue 636).
      "GET /v1/system",
      "GET /v1/engines",
      "POST /v1/projects/{pid}/model/edits",
      "POST /v1/projects/{pid}/validate",
    ]),
  );
});

test("new blocks ask calmly for what they need, and Run leads to it (#600)", async ({
  page,
  service,
}) => {
  const pid = await openCanvas(page, service, "First blocks");
  await drop(page, "source", 190, 160, "source_1");
  await drop(page, "server", 455, 160, "server_1");
  await drop(page, "sink", 720, 160, "sink_1");
  await settled(page);
  const wrong = page.locator(".block-error, .badge-error, .problem-row.error, .field-issue.error");
  await expect(block(page, "source_1").locator(".badge")).toHaveText("To fill in");
  await expect(block(page, "server_1").locator(".badge")).toHaveText("To fill in");
  await expect(block(page, "sink_1").locator(".badge")).toHaveCount(0);
  await expect(page.locator(".problems [role=status]")).toHaveText("3 to fill in");
  await expect(wrong).toHaveCount(0);
  // The model and the service say what they always did.
  expect((await model(service, pid)).components.map((item) => item.params)).toEqual([{}, {}, {}]);
  const { issues } = (await service.api("POST", `/v1/projects/${pid}/validate`)).body as {
    issues: { code: string; component: string }[];
  };
  expect(issues.map(({ code, component }) => `${code} ${component}`)).toEqual([
    "E122 source_1",
    "E122 server_1",
    "E122 server_1",
  ]);
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(violations).toEqual([]);

  // The reason leads to the first of them, which is still no error.
  await page.getByRole("button", { name: "3 settings to fill in before you can run." }).click();
  const source = page
    .getByRole("group", { name: /^Interarrival/ })
    .getByRole("combobox", { name: "Distribution" });
  await expect(source).toBeFocused();
  await expect(source).toHaveAccessibleDescription("To fill in");
  await expect(wrong).toHaveCount(0);

  // A wrong value is an error at once, before any press of Run.
  await block(page, "server_1").click();
  const capacity = page.getByRole("textbox", { name: "Capacity", exact: true });
  await expect(capacity).not.toHaveAttribute("aria-invalid", "true");
  await capacity.fill("abc");
  await capacity.press("Enter");
  await settled(page);
  await expect(capacity).toHaveAttribute("aria-invalid", "true");
  await expect(block(page, "server_1").locator(".badge-error")).toBeVisible();
  await capacity.fill("1");
  await capacity.press("Enter");
  await settled(page);
  await expect(wrong).toHaveCount(0);

  // Pressing Run starts nothing; what is left looks like an error until it is filled in.
  // It is aria-disabled, so Playwright would wait for it.
  await page.getByRole("button", { name: "Run", exact: true }).click({ force: true });
  await expect(source).toBeFocused();
  await expect(source).toHaveAttribute("aria-invalid", "true");
  await expect(block(page, "source_1").locator(".block-error")).toBeVisible();
  expect((await service.api("GET", `/v1/projects/${pid}/runs`)).body).toEqual([]);
  const tried = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(tried.violations).toEqual([]);
  await distribution(page, "Interarrival", "2");
  await expect(block(page, "source_1").locator(".badge")).toHaveCount(0);
  await expect(block(page, "server_1").locator(".block-error")).toBeVisible();

  // A number out of its range, once the service can read the whole block.
  await block(page, "server_1").click();
  await distribution(page, "Service", "1.5");
  await capacity.fill("0");
  await capacity.press("Enter");
  await settled(page);
  await expect(capacity).toHaveAttribute("aria-invalid", "true");
  await page.getByRole("button", { name: "Undo: set capacity of server_1" }).click();
  await settled(page);
  await page.getByRole("button", { name: /^Undo: set .*service/ }).click();
  await settled(page);

  // A load of the screen forgets the press.
  await page.reload();
  await expect(block(page, "server_1").locator(".badge")).toHaveText("To fill in");
  await expect(wrong).toHaveCount(0);

  // From Study too, the reason leads to the setting.
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Study" })
    .click();
  await expect(page.getByRole("heading", { name: "base", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "1 setting to fill in before you can run." }).click();
  const times = page.getByRole("group", { name: "Service", exact: true });
  await expect(times.getByRole("textbox", { name: "Mean", exact: true })).toBeFocused();
});

test("a renamed branch route can be connected by pointer, and its line is drawn", async ({
  page,
  service,
}) => {
  const pid = await openCanvas(page, service, "Routes");
  await drop(page, "branch", 160, 160, "branch_1");
  await drop(page, "sink", 520, 160, "sink_1");
  await block(page, "branch_1").click();
  const routes = page.getByRole("textbox", { name: "Routes" });
  await routes.fill("left, right");
  await routes.press("Enter");
  await settled(page);
  await expect(block(page, "branch_1").locator(".port.source")).toHaveCount(2);
  // The routes change after React Flow has measured the ports: "right" becomes "other".
  await routes.fill("left, other");
  await routes.press("Enter");
  await settled(page);
  const other = block(page, "branch_1").locator(
    '.react-flow__handle.source[data-handleid="other"]',
  );
  await expect(other).toBeVisible();
  const from = await other.boundingBox();
  const to = await block(page, "sink_1").locator(".react-flow__handle.port.target").boundingBox();
  if (from === null || to === null) throw new Error("no ports");
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 10 });
  await page.mouse.up();
  await settled(page);
  expect((await model(service, pid)).connections).toEqual([
    { from: "branch_1.other", to: "sink_1.in" },
  ]);
  await expect(page.locator(".react-flow__edge")).toHaveCount(1);
  await expect(page.locator(".react-flow__edge path.react-flow__edge-path")).toHaveAttribute(
    "d",
    /\d/,
  );
});

test("another client's write reloads the canvas; undo and redo write whole models", async ({
  page,
  service,
}) => {
  const pid = await openCanvas(page, service, "Shop");
  await drop(page, "server", 300, 160, "server_1");
  await expect(page.getByRole("button", { name: "Undo: add server_1" })).toBeEnabled();
  await page.getByRole("button", { name: "Undo: add server_1" }).click();
  await expect(block(page, "server_1")).toHaveCount(0);
  await settled(page);
  await page.getByRole("button", { name: "Redo: add server_1" }).click();
  await expect(block(page, "server_1")).toBeVisible();
  await settled(page);

  // A script's write arrives through the events socket; the canvas reloads and clears undo.
  const current = await service.api("GET", `/v1/projects/${pid}/model`);
  await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    edits: [{ edit: "set_label", id: "server_1", label: "Barista" }],
    base_revision: (current.body as { revision: number }).revision,
  });
  await expect(block(page, "server_1")).toContainText("Barista");
  await expect(page.getByRole("button", { name: "Undo" })).toBeDisabled();
});

test("an undo after the file was edited outside asks about the edit (#811)", async ({
  page,
  service,
}) => {
  const pid = await openCanvas(page, service, "Shop");
  await drop(page, "server", 300, 160, "server_1");
  await settled(page);
  const projects = (await service.api("GET", "/v1/projects")).body as {
    id: string;
    path: string;
  }[];
  const file = join(projects.find((item) => item.id === pid)?.path ?? "", "model.json");
  const model = JSON.parse(readFileSync(file, "utf-8"));
  model.components[0].label = "By hand";
  writeFileSync(file, JSON.stringify(model, null, 4));

  await page.getByRole("button", { name: "Undo: add server_1" }).click();
  await expect(block(page, "server_1")).toContainText("By hand");
  await expect(page.getByText(/changed by another program/)).toBeVisible();
  expect(JSON.parse(readFileSync(file, "utf-8")).components[0].label).toBe("By hand");
});

test("the keys act on the block with the focus, which looks unlike the selected one", async ({
  page,
  service,
}) => {
  const pid = await openCanvas(page, service, "Focus");
  for (const type of ["Source", "Server", "Sink"]) {
    await page.getByRole("button", { name: type, exact: true }).focus();
    await page.keyboard.press("Enter");
    await expect(block(page, `${type.toLowerCase()}_1`)).toBeFocused();
    await settled(page);
  }
  const places = async () =>
    Object.fromEntries(
      (await model(service, pid)).components.map((item) => [item.id, item.ui as { x: number }]),
    );
  const selected = page.locator(".react-flow__node.selected");
  const line = (id: string, inner: string) =>
    block(page, id)
      .locator(inner)
      .evaluate((element) => getComputedStyle(element).outlineStyle);

  // The source is selected; Tab, not the pointer, takes the focus to the server.
  await block(page, "source_1").focus();
  await page.keyboard.press("Enter");
  await expect(selected).toHaveAttribute("data-id", "source_1");
  while (!(await block(page, "server_1").evaluate((node) => node === document.activeElement))) {
    await page.keyboard.press("Tab");
  }
  await expect(selected).toHaveAttribute("data-id", "source_1");
  expect(await line("source_1", ".block")).toBe("solid");
  expect(await line("server_1", "xpath=self::*")).toBe("dashed");

  // An arrow moves the server, which it selects, and leaves the source where it was.
  const before = await places();
  await page.keyboard.press("ArrowDown");
  await expect(selected).toHaveAttribute("data-id", "server_1");
  await expect.poll(places).toEqual({
    ...before,
    server_1: { ...before.server_1, y: (before.server_1 as { x: number; y: number }).y + 8 },
  });
  await settled(page);

  // Delete asks about the sink once the focus is there.
  await block(page, "sink_1").focus();
  await page.keyboard.press("Delete");
  const confirm = page.getByRole("dialog", { name: "Delete 1 block?" });
  await expect(confirm).toContainText("sink_1");
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await expect(selected).toHaveAttribute("data-id", "sink_1");
});

test("a second Delete, and one after Ctrl+A, take what is selected and nothing else", async ({
  page,
  service,
}) => {
  const pid = await openCanvas(page, service, "Deletes", { ask_before_deleting: false });
  for (const type of ["Source", "Server", "Server", "Sink"]) {
    await page.getByRole("button", { name: type, exact: true }).focus();
    await page.keyboard.press("Enter");
    await settled(page);
  }
  const left = async () => (await model(service, pid)).components.map((item) => item.id);
  const selected = page.locator(".react-flow__node.selected");
  await expect(block(page, "sink_1")).toBeFocused();

  // The source is selected and the focus moved to the server: the source is not selected again.
  await block(page, "source_1").click();
  while (!(await block(page, "server_1").evaluate((node) => node === document.activeElement))) {
    await page.keyboard.press("Tab");
  }
  await page.keyboard.press("Delete");
  await expect.poll(left).toEqual(["source_1", "server_2", "sink_1"]);
  await expect(block(page, "server_2")).toBeFocused();
  await expect(selected).toHaveCount(0);

  // The canvas gave the next block the focus: nobody chose it.
  await settled(page);
  await page.keyboard.press("Delete");
  await page.keyboard.press("Delete");
  await settled(page);
  expect(await left()).toEqual(["source_1", "server_2", "sink_1"]);

  await page.keyboard.press("Tab");
  await page.keyboard.press("ControlOrMeta+a");
  await expect(selected).toHaveCount(3);
  await page.keyboard.press("Delete");
  await expect.poll(left).toEqual([]);
});

test("the canvas works from the keyboard", async ({ page, service }) => {
  const pid = await openCanvas(page, service, "Keys");
  await page.getByRole("button", { name: "Source", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(block(page, "source_1")).toBeFocused();
  await settled(page);
  await page.getByRole("button", { name: "Sink", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(block(page, "sink_1")).toBeFocused();
  await settled(page);

  // Connect with C on the selected source.
  await block(page, "source_1").focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("c");
  const dialog = page.getByRole("dialog", { name: "Connect source_1" });
  await dialog.getByRole("combobox", { name: "Goes to" }).selectOption("sink_1.in");
  await dialog.getByRole("button", { name: "Connect" }).click();
  await settled(page);
  expect((await model(service, pid)).connections).toEqual([
    { from: "source_1.out", to: "sink_1.in" },
  ]);

  // Arrow keys move the selection; a burst is one undo step.
  await block(page, "source_1").focus();
  const before = (await model(service, pid)).components[0]?.ui as { x: number; y: number };
  // One write at a time: each press waits for the last one to be saved, as a person's do
  // on a local service; a press during a write is not taken.
  const steps: [string, number, number][] = [
    ["ArrowRight", 8, 0],
    ["ArrowRight", 16, 0],
    ["Shift+ArrowDown", 16, 40],
  ];
  for (const [key, dx, dy] of steps) {
    await page.keyboard.press(key);
    await expect
      .poll(async () => (await model(service, pid)).components[0]?.ui)
      .toEqual({ x: before.x + dx, y: before.y + dy });
    await expect(page.locator(".save-state")).toHaveText("Saved");
  }
  await settled(page);
  await expect(page.getByRole("button", { name: "Undo: move source_1" })).toBeEnabled();

  // Delete asks first; focus starts on Cancel.
  await page.keyboard.press("Delete");
  const confirm = page.getByRole("dialog", { name: "Delete 1 block?" });
  await expect(confirm.getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(confirm.getByRole("button", { name: "Delete" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(block(page, "source_1")).toHaveCount(0);
  await settled(page);
  expect((await model(service, pid)).connections).toEqual([]);
  await page.keyboard.press("Control+z");
  await expect(block(page, "source_1")).toBeVisible();
  await settled(page);
  expect((await model(service, pid)).connections).toEqual([
    { from: "source_1.out", to: "sink_1.in" },
  ]);
});

test("a block cannot be dragged while a write awaits its answer", async ({ page, service }) => {
  const pid = await openCanvas(page, service, "Busy");
  await drop(page, "sink", 200, 160, "sink_1");
  await drop(page, "source", 420, 160, "source_1");
  const before = (await model(service, pid)).components[0]?.ui;
  // The service's answer to the next write waits until the test lets it through.
  let release: () => void = () => undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/model/edits", async (route) => {
    await held;
    await route.continue();
  });
  await block(page, "source_1").click();
  await page.getByRole("textbox", { name: "Label (optional)" }).fill("Door");
  await commit(page);
  await expect(page.locator(".save-state")).toHaveText("Saving…");
  const box = await block(page, "sink_1").boundingBox();
  const other = await block(page, "source_1").boundingBox();
  if (box === null || other === null) throw new Error("the blocks are not drawn");
  const apart = async () => {
    const [a, b] = [
      await block(page, "sink_1").boundingBox(),
      await block(page, "source_1").boundingBox(),
    ];
    return a && b ? { x: Math.round(b.x - a.x), y: Math.round(b.y - a.y) } : null;
  };
  const start = await apart();
  await page.mouse.move(box.x + 40, box.y + 30);
  await page.mouse.down();
  await page.mouse.move(box.x + 140, box.y + 130, { steps: 8 });
  // The block does not follow the pointer (the view may pan; the blocks stay as they were).
  expect(await apart()).toEqual(start);
  await page.mouse.up();
  release();
  await settled(page);
  await page.unroute("**/model/edits");
  const after = await model(service, pid);
  expect(after.components[0]?.ui).toEqual(before);
  expect(after.components[1]).toMatchObject({ label: "Door" });
});

for (const scheme of ["light", "dark"] as const) {
  test(`the canvas meets WCAG 2.2 AA in the ${scheme} theme`, async ({ page, service }) => {
    await page.emulateMedia({ colorScheme: scheme });
    const pid = await openCanvas(page, service, "Coffee");
    const current = await service.api("GET", `/v1/projects/${pid}/model`);
    await service.api(
      "PUT",
      `/v1/projects/${pid}/model?base_revision=${(current.body as { revision: number }).revision}`,
      {
        ...example,
        components: [
          ...example.components.map((item, index) => ({ ...item, ui: { x: index * 240, y: 0 } })),
          { id: "server_2", type: "server", params: {}, ui: { x: 240, y: 160 } },
          { id: "staff", type: "resource_pool", params: { capacity: 2 }, ui: { x: 0, y: 160 } },
        ],
      },
    );
    await expect(block(page, "server_2")).toBeVisible();
    await settled(page);
    await expect(page.locator(".problem-row").first()).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
    // The model written above is another client's: its marks and notice were checked with
    // the rest; accepting them and dismissing the notice gives the canvas its full height.
    await page.getByRole("button", { name: /to review$/ }).click();
    await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
    await page.getByRole("button", { name: "Accept all" }).click();
    await page.locator(".notice-outside").getByRole("button", { name: "Dismiss" }).click();
    await block(page, "till").click();
    await expect(page.getByRole("textbox", { name: "Id" })).toHaveValue("till");
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
    await block(page, "server_2").click();
    await page.keyboard.press("Delete");
    await expect(page.getByRole("dialog")).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  });
}

test("a script's write is named, marked, and rejected or accepted (AKS-137)", async ({
  page,
  service,
  sent,
}) => {
  const pid = await openCanvas(page, service, "Shop");
  await drop(page, "server", 300, 160, "server_1");
  await expect(page.getByRole("button", { name: "Undo: add server_1" })).toBeEnabled();

  // A script (no X-Client header) changes the model while the canvas is open.
  const current = await service.api("GET", `/v1/projects/${pid}/model`);
  await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    edits: [
      { edit: "set_setting", id: "server_1", path: "/capacity", value: 3 },
      { edit: "add_component", id: "queue_1", type: "queue", params: {}, ui: { x: 40, y: 320 } },
    ],
    base_revision: (current.body as { revision: number }).revision,
  });
  await expect(
    page.getByText(
      "The model was changed by a script (script). The canvas has been reloaded; undo history was cleared.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Undo", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "2 changes to review" })).toBeVisible();
  await expect(block(page, "server_1")).toContainText("Changed");
  await expect(block(page, "queue_1")).toContainText("Added");
  await settled(page);
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // Reject: a whole-model write with base_revision, and an undo step.
  await page.getByRole("button", { name: "2 changes to review" }).click();
  const panel = page.locator(".side-panel");
  await panel.getByRole("button", { name: "Reject the change to block server_1" }).click();
  await settled(page);
  expect(
    sent.some(
      (request) => request.method === "PUT" && request.path === `/v1/projects/${pid}/model`,
    ),
  ).toBe(true);
  const after = await model(service, pid);
  expect(after.components.find((item) => item.id === "server_1")?.params).toEqual({});
  expect(after.components.some((item) => item.id === "queue_1")).toBe(true);
  await expect(
    page.getByRole("button", { name: "Undo: reject the change to block server_1" }),
  ).toBeEnabled();
  await expect(page.getByRole("button", { name: "1 change to review" })).toBeVisible();

  // Accept clears the mark and writes nothing.
  const writes = sent.filter((request) => request.method !== "GET").length;
  await panel.getByRole("button", { name: "Accept the change to block queue_1" }).click();
  await expect(page.getByRole("button", { name: /changes? to review/ })).toHaveCount(0);
  await expect(block(page, "queue_1")).not.toContainText("Added");
  expect(sent.filter((request) => request.method !== "GET").length).toBe(writes);
});

/** A component's row in the outline, which shows a system dynamics model (issue 581). */
test("a rename made elsewhere is one change, rejected and accepted as a whole (issue 654)", async ({
  page,
  service,
  sent,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", {
    name: "Infusion",
    template: "drug_infusion",
  });
  const pid = (made.body as { id: string }).id;
  const before = await model(service, pid);
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Infusion").click();
  await expect(block(page, "body")).toBeVisible();
  await settled(page);

  // A script renames a stock that two flows name, one of them also in its rate's expression (a
  // flow is counted once).
  const rename = async () => {
    await service.api("POST", `/v1/projects/${pid}/model/edits`, {
      edits: [{ edit: "rename_component", id: "body", new_id: "blood" }],
    });
    await expect(block(page, "blood")).toContainText("Changed");
    await expect(block(page, "body")).toHaveCount(0);
    await page.getByRole("button", { name: "1 change to review" }).click();
    await expect(page.locator(".review-list").getByRole("listitem")).toContainText([
      "Renamed: item body → blood (2 references)",
    ]);
    await settled(page);
  };
  const change = "the change to item body → blood";

  // Reject takes the whole rename back, the expression's name with it.
  await rename();
  const renamed = await model(service, pid);
  expect(JSON.stringify(renamed)).toContain('"$elimination * blood"');
  await page.getByRole("button", { name: `Reject ${change}` }).click();
  await expect(block(page, "body")).toBeVisible();
  await settled(page);
  expect(await model(service, pid)).toEqual(before);
  await expect(page.getByRole("button", { name: /changes? to review/ })).toHaveCount(0);

  // Accept keeps it, and writes nothing.
  await rename();
  const writes = sent.filter((request) => request.method !== "GET").length;
  await page.getByRole("button", { name: `Accept ${change}` }).click();
  await expect(page.getByRole("button", { name: /changes? to review/ })).toHaveCount(0);
  await expect(block(page, "blood")).not.toContainText("Changed");
  expect(sent.filter((request) => request.method !== "GET").length).toBe(writes);
  expect(await model(service, pid)).toEqual(renamed);
});
