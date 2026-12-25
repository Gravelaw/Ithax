/**
 * The Canvas of an agent model, against a real service (issue 586): its populations with their
 * states and transitions (spec 3 "Canvas behaviour", Agent models).
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { test as base, expect } from "./fixtures";
import { REPOSITORY_ROOT, type Service, startService } from "./service";

const test = base.extend<{ service: Service }>({
  // biome-ignore lint/correctness/noEmptyPattern: Playwright's fixture signature
  service: async ({}, use) => {
    const service = await startService({ requestLog: true });
    try {
      await use(service);
    } finally {
      await service.stop();
    }
  },
});

interface Part {
  id: string;
  type: string;
  params: Record<string, unknown>;
  ui?: Record<string, unknown>;
}
interface Written {
  domain: string;
  components: Part[];
  [key: string]: unknown;
}
/** The template's model without its places, so that each test gives those it needs. */
const epidemic = (): Written => {
  const model: Written = JSON.parse(
    readFileSync(join(REPOSITORY_ROOT, "templates", "epidemic_agents", "model.json"), "utf8"),
  );
  return { ...model, components: model.components.map(({ ui: _, ...part }) => part) };
};

/** Makes a project of `model` and opens its Canvas. */
async function open(page: Page, service: Service, model: Written): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", {
    name: "Epidemic",
    domain: model.domain,
  });
  const { id } = made.body as { id: string };
  const put = await service.api("PUT", `/v1/projects/${id}/model`, model);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await page.goto(service.url);
  await page.getByRole("heading", { name: "Projects" }).waitFor();
  await page.evaluate((pid) => {
    window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
  }, id);
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator("[data-fitted=true]")).toBeVisible();
  return id;
}

const held = async (service: Service, id: string): Promise<Written> =>
  ((await service.api("GET", `/v1/projects/${id}/model`)).body as { model: Written }).model;
const partOf = async (service: Service, id: string, part: string) =>
  (await held(service, id)).components.find((one) => one.id === part);

const node = (page: Page, id: string) => page.locator(`.react-flow__node[data-id="${id}"]`);
const palette = (page: Page, name: string) =>
  page.locator(".palette").getByRole("button", { name, exact: true });
/** The middle of an item, moved by (dx, dy). */
async function middle(page: Page, id: string, dx = 0, dy = 0): Promise<[number, number]> {
  const box = await node(page, id).boundingBox();
  if (box === null) throw new Error(`${id} is not drawn`);
  return [box.x + box.width / 2 + dx, box.y + box.height / 2 + dy];
}
/** Gives the transition selected a parameter as its rate. */
async function setRate(page: Page, parameter: string) {
  const rate = page.locator(".side-panel .panel-field").filter({ hasText: /^Rate/ });
  await rate.getByRole("checkbox", { name: /^Use parameter/ }).click();
  await rate.getByRole("combobox", { name: "Parameter for Rate" }).selectOption(parameter);
  await saved(page);
}

const saved = (page: Page) => expect(page.locator(".save-state")).toHaveText("Saved");
const drag = async (page: Page, from: [number, number], to: [number, number]) => {
  await page.mouse.move(...from);
  await page.mouse.down();
  await page.mouse.move(...to, { steps: 5 });
  await page.mouse.up();
};
const at = (name: string) => `state:people:${name}`;

test("the epidemic template is drawn as it is written", async ({ page, service }) => {
  await open(page, service, epidemic());
  await expect(node(page, "people")).toContainText("1,000 agents");
  for (const [state, start] of [
    ["susceptible", "990 at the start"],
    ["infected", "10 at the start"],
    ["recovered", "0 at the start"],
  ] as const) {
    await expect(node(page, at(state))).toContainText(start);
    await expect(node(page, at(state))).toHaveAccessibleName(`${state}, state of people, ${start}`);
  }
  await expect(node(page, "infection")).toHaveAccessibleName(
    "infection, transition, from susceptible to infected, by contact with infected, $beta",
  );
  await expect(node(page, "recovery")).toContainText("$gamma");
  await expect(page.locator(".ag-arrow")).toHaveCount(2);
  await expect(page.locator(".ag-contact")).toHaveCount(1);
  await expect(page.locator(".ag-contact-words")).toHaveText("by contact with");
  await expect(page.locator(".palette-item")).toHaveText(["Population", "Transition", "State"]);
});

test("a component of a type the drawing has not is drawn, read and deleted", async ({
  page,
  service,
}) => {
  const model = epidemic();
  const odd = { id: "odd", type: "server", params: {} };
  const id = await open(page, service, { ...model, components: [...model.components, odd] });
  await expect(node(page, "odd")).toHaveAccessibleName(
    /^odd, server, a type this model cannot have/,
  );
  await page.locator(".problems").getByRole("button", { name: /odd/ }).first().click();
  await expect(node(page, "odd")).toHaveClass(/selected/);
  await page.locator(".side-panel").getByRole("button", { name: "Delete" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(node(page, "odd")).toHaveCount(0);
  await saved(page);
  expect((await held(service, id)).components).toEqual(model.components);
});

test("a state is moved under its own name, and joins no transition to itself", async ({
  page,
  service,
}) => {
  await open(page, service, epidemic());
  await palette(page, "Transition").click();
  await page.mouse.click(...(await middle(page, at("infected"))));
  await page.mouse.click(...(await middle(page, at("infected"))));
  await expect(
    page.getByText("A transition from a state to itself changes nothing."),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Undo", exact: true })).toBeDisabled();
  await drag(
    page,
    await middle(page, at("recovered"), 0, 16),
    await middle(page, at("recovered"), 0, 64),
  );
  await expect(page.getByRole("button", { name: "Undo: move recovered" })).toBeVisible();
});

test("the template is built by pointer, and runs", async ({ page, service }) => {
  const { components, ...rest } = epidemic();
  const id = await open(page, service, { ...rest, components: [] });
  const area = await page.locator(".canvas-flow").boundingBox();
  if (area === null) throw new Error("no canvas");
  const panel = page.locator(".side-panel");
  const type = async (name: RegExp | string, text: string) => {
    const field = panel.getByRole("textbox", { name });
    await field.fill(text);
    await field.press("Enter");
    await saved(page);
  };
  await palette(page, "Population").click();
  await page.mouse.click(area.x + 200, area.y + 200);
  await expect(node(page, "population_1")).toBeVisible();
  await type(/^Id$/, "people");
  await type(/^Count/, "1000");
  await type("width", "640");
  // One state by the population's own button, two with the tool.
  await node(page, "people").getByRole("button", { name: "Add state" }).click();
  await expect(node(page, at("state_1"))).toBeVisible();
  await type("Name", "susceptible");
  await expect(node(page, at("susceptible"))).toHaveClass(/selected/);
  await type("How many start here", "990");
  for (const [name, start, x] of [
    ["infected", "10", 320],
    ["recovered", "", 560],
  ] as const) {
    await palette(page, "State").click();
    await expect(page.locator(".palette [role=status]")).toContainText("inside a population");
    const corner = await node(page, "people").boundingBox();
    if (corner === null) throw new Error("no population");
    await page.mouse.click(corner.x + x, corner.y + corner.height / 2);
    await expect(node(page, at("state_1"))).toBeVisible();
    await saved(page);
    await type("Name", name);
    if (start !== "") await type("How many start here", start);
  }
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  // One transition by two clicks, one from the grip of its first state.
  await palette(page, "Transition").click();
  await page.mouse.click(...(await middle(page, at("susceptible"))));
  await expect(page.locator(".palette [role=status]")).toContainText("where the transition ends");
  await page.mouse.click(...(await middle(page, at("infected"))));
  await expect(node(page, "transition_1")).toBeVisible();
  await saved(page);
  await type(/^Id$/, "infection");
  await setRate(page, "beta");
  const grip = async (state: string): Promise<[number, number]> => {
    await node(page, at(state)).hover();
    const box = await node(page, at(state)).locator(".ag-grip").boundingBox();
    if (box === null) throw new Error("no grip");
    return [box.x + box.width / 2, box.y + box.height / 2];
  };
  await drag(page, await grip("infected"), await middle(page, at("recovered")));
  await expect(node(page, "transition_1")).toBeVisible();
  await saved(page);
  await type(/^Id$/, "recovery");
  await setRate(page, "gamma");
  // The contact, from the state its agents meet to the transition.
  await drag(page, await grip("infected"), await middle(page, "infection"));
  await expect(page.locator(".ag-contact")).toHaveCount(1);
  await saved(page);
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  const model = await held(service, id);
  const plain = (parts: Part[]) => parts.map(({ ui: _, ...part }) => part);
  expect(plain(model.components)).toEqual(components);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page).toHaveURL(/#\/(run|monitor|results)/);
});

test("a state is renamed and removed, each in one step", async ({ page, service }) => {
  const id = await open(page, service, epidemic());
  const before = await held(service, id);
  await node(page, at("infected")).click();
  await page.keyboard.press("F2");
  await expect(page.locator("#block-id")).toBeFocused();
  await page.locator("#block-id").fill("recovered");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert").filter({ hasText: "already has a state" })).toBeVisible();
  await page.locator("#block-id").fill("ill");
  await page.keyboard.press("Enter");
  await expect(node(page, at("ill"))).toBeVisible();
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  const { components } = await held(service, id);
  expect(components[0]?.params).toMatchObject({
    states: ["susceptible", "ill", "recovered"],
    initial: { susceptible: 990, ill: 10 },
  });
  expect(components[1]?.params).toMatchObject({ to: "ill", contact: "ill" });
  expect(components[2]?.params).toMatchObject({ from: "ill" });
  await page.getByRole("button", { name: /^Undo/ }).click();
  await expect(node(page, at("infected"))).toBeVisible();
  expect((await held(service, id)).components).toEqual(before.components);

  await node(page, at("recovered")).click();
  await page.keyboard.press("Delete");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Delete 1 state?");
  await expect(dialog).toContainText("This removes recovered, with 1 transition (recovery).");
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(node(page, "recovery")).toHaveCount(0);
  await saved(page);
  const left = (await held(service, id)).components;
  expect(left.map((part) => part.id)).toEqual(["people", "infection"]);
  expect(left[0]?.params.states).toEqual(["susceptible", "infected"]);
});

test("a transition stays inside its population", async ({ page, service }) => {
  const model = epidemic();
  const [people] = model.components;
  if (people === undefined) throw new Error("no population");
  model.components.push({ ...people, id: "animals" });
  const id = await open(page, service, model);
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  await palette(page, "Transition").click();
  await page.mouse.click(...(await middle(page, at("susceptible"))));
  await page.mouse.click(...(await middle(page, "state:animals:infected")));
  await expect(page.locator(".canvas-notices")).toContainText(
    "A transition joins two states of one population.",
  );
  await page.keyboard.press("Escape");
  expect((await held(service, id)).components).toHaveLength(4);
  // An end that is dragged goes to a state of the same population alone.
  await node(page, "recovery").click();
  const end = await page.locator(".ag-arrow-end[data-end=to]").boundingBox();
  if (end === null) throw new Error("no end");
  await drag(
    page,
    [end.x + end.width / 2, end.y + end.height / 2],
    await middle(page, at("susceptible")),
  );
  await expect
    .poll(async () => (await partOf(service, id, "recovery"))?.params.to)
    .toBe("susceptible");
});

test("a state and the population are moved and resized", async ({ page, service }) => {
  const id = await open(page, service, epidemic());
  await drag(
    page,
    await middle(page, at("recovered"), 0, 20),
    await middle(page, at("recovered"), 0, 100),
  );
  await saved(page);
  const placed = (await partOf(service, id, "people"))?.ui as {
    states: Record<string, { x: number; y: number }>;
  };
  expect(Object.keys(placed.states)).toEqual(["recovered"]);
  await node(page, "people").locator(".ag-name").click();
  await page.getByRole("textbox", { name: "width" }).fill("800");
  await page.keyboard.press("Enter");
  await saved(page);
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  const corner = await node(page, "people").locator(".ag-corner").boundingBox();
  if (corner === null) throw new Error("no corner");
  await drag(page, [corner.x + 12, corner.y + 12], [corner.x + 12, corner.y + 60]);
  await saved(page);
  const ui = (await partOf(service, id, "people"))?.ui as { width: number; height: number };
  expect(ui.width).toBe(800);
  expect(ui.height).toBeGreaterThan(200);
});

test("states and a transition are added from the keyboard", async ({ page, service }) => {
  const { components, ...rest } = epidemic();
  const id = await open(page, service, { ...rest, components: components.slice(0, 1) });
  await palette(page, "State").focus();
  await page.keyboard.press("Enter");
  await expect(node(page, at("state_1"))).toBeFocused();
  await page.keyboard.press("c");
  const dialog = page.getByRole("dialog", { name: "Add a transition" });
  await dialog.getByRole("combobox", { name: "To" }).selectOption("infected");
  await page.keyboard.press("Enter");
  await dialog.getByRole("button", { name: "Add" }).press("Enter");
  await expect(node(page, "transition_1")).toBeFocused();
  expect((await partOf(service, id, "transition_1"))?.params).toEqual({
    population: "people",
    from: "state_1",
    to: "infected",
  });
});

for (const scheme of ["light", "dark"] as const) {
  test(`the drawing meets WCAG 2.2 AA in the ${scheme} theme`, async ({ page, service }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await open(page, service, epidemic());
    const check = () =>
      new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
    expect((await check()).violations).toEqual([]);
    for (const id of ["people", at("infected"), "infection"]) {
      await node(page, id).locator(".ag-name").first().click();
      await expect(node(page, id)).toHaveClass(/selected/);
      expect((await check()).violations).toEqual([]);
    }
  });
}
