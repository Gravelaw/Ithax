/**
 * The Canvas of a system dynamics model, against a real service (issue 585): the
 * stock-and-flow diagram (spec 3 "Canvas behaviour", System dynamics models).
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { test as base, expect } from "./fixtures";
import { addParameter, isTemplate, openEmpty, setExperiment } from "./from-empty";
import { settled, typeNames } from "./palette";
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
const infusion = (): Written => {
  const model: Written = JSON.parse(
    readFileSync(join(REPOSITORY_ROOT, "templates", "drug_infusion", "model.json"), "utf8"),
  );
  return { ...model, components: model.components.map(({ ui: _, ...part }) => part) };
};

/** Makes a project of `model` and opens its Canvas. */
async function open(page: Page, service: Service, model: Written): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Tank", domain: model.domain });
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
const saved = (page: Page) => expect(page.locator(".save-state")).toHaveText("Saved");
const paths = (page: Page) => page.locator(".sf-pipe-walls");

test("the drug infusion template is drawn as it is written", async ({ page, service }) => {
  await open(page, service, infusion());
  for (const [id, text] of [
    ["bag", "starts at 1000"],
    ["body", "starts at 0"],
    ["eliminated", "starts at 0"],
    ["infusion", "$infusion_rate"],
    ["infusion", "uses infusion_rate"],
    ["elimination_flow", "$elimination * body"],
  ] as const) {
    await expect(node(page, id)).toContainText(text);
  }
  await expect(node(page, "infusion")).toHaveAccessibleName(
    "infusion, flow, from bag to body, $infusion_rate, uses infusion_rate",
  );
  await expect(paths(page)).toHaveCount(4);
  await expect(page.locator(".sf-pipe-head")).toHaveCount(2);
  // One link: the elimination's rate names the body.
  await expect(page.locator(".sf-link")).toHaveCount(1);
  expect(await typeNames(page)).toEqual(["Stock", "Flow", "Auxiliary"]);
});

test("the template is built by pointer, and runs", async ({ page, service }) => {
  const id = await openEmpty(page, service, infusion());
  await addParameter(page, { Id: "infusion_rate", Type: "number", Value: "10" });
  await addParameter(page, { Id: "elimination", Type: "number", Value: "0.2" });
  const area = await page.locator(".canvas-flow").boundingBox();
  if (area === null) throw new Error("no canvas");
  const at = (x: number, y: number): [number, number] => [area.x + x, area.y + y];
  const settings = page.locator(".side-panel");
  const type = async (name: RegExp | string, text: string) => {
    const field = settings.getByRole("textbox", { name });
    await field.fill(text);
    await field.press("Enter");
    await saved(page);
  };
  for (const [index, name] of ["bag", "body", "eliminated"].entries()) {
    await palette(page, "Stock").click();
    await page.mouse.click(...at(100 + index * 235, 160));
    await expect(node(page, "stock_1")).toBeVisible();
    await saved(page);
    await type("Id", name);
    await type(/^Initial/, index === 0 ? "1000" : "0");
  }
  // One flow by two clicks, one by a drag from its start to its end.
  await palette(page, "Flow").click();
  await expect(page.locator(".palette [role=status]")).toContainText("starts");
  await page.mouse.click(...(await middle(page, "bag")));
  await expect(page.locator(".palette [role=status]")).toContainText("where the flow ends");
  await page.mouse.click(...(await middle(page, "body")));
  await expect(node(page, "flow_1")).toBeVisible();
  await saved(page);
  await type("Id", "infusion");
  await type(/^Rate/, "$infusion_rate");
  await palette(page, "Flow").click();
  await page.mouse.move(...(await middle(page, "body")));
  await page.mouse.down();
  await page.mouse.move(...(await middle(page, "infusion")), { steps: 4 });
  await expect(page.locator(".ends-line line")).toBeVisible();
  await page.mouse.move(...(await middle(page, "eliminated")), { steps: 4 });
  await page.mouse.up();
  await expect(node(page, "flow_1")).toBeVisible();
  await saved(page);
  await type("Id", "elimination_flow");
  // The name of a stock is put in the rate by clicking it, and nothing is sent before Enter.
  const rate = settings.getByRole("textbox", { name: /^Rate/ });
  await rate.fill("$elimination * ");
  await node(page, "body").click();
  await expect(rate).toBeFocused();
  await expect(rate).toHaveValue("$elimination * body");
  await expect(node(page, "elimination_flow")).toHaveClass(/selected/);
  await rate.press("Enter");
  await saved(page);
  // After a finished value a click only selects (issue 1025).
  await expect(rate).toBeFocused();
  await node(page, "bag").click();
  await expect(node(page, "bag")).toHaveClass(/selected/);
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await setExperiment(page, [
    ["Time unit of the model", "h"],
    ["Unit of Run length", "h"],
    ["Run length", "48"],
    ["Unit of Time step", "h"],
    ["Time step", "0.015625"],
    ["Unit of Record interval", "h"],
    ["Record interval", "0.25"],
    ["Seed", "1"],
  ]);
  await isTemplate(page, service, id, infusion());
});

test("a model without places is drawn once, the same each time, and opening writes nothing", async ({
  page,
  service,
}) => {
  const sir: Written = JSON.parse(
    readFileSync(
      join(REPOSITORY_ROOT, "benchmarks", "spec_5", "sir_system_dynamics", "model.json"),
      "utf8",
    ),
  );
  expect(sir.components.some(({ ui }) => ui !== undefined)).toBe(false);
  const id = await open(page, service, sir);
  // Its first write is the test's own: a new project is revision 0.
  const unwritten = async () => {
    const { body } = await service.api("GET", `/v1/projects/${id}/model`);
    const { model, revision } = body as { model: Written; revision: number };
    expect(revision).toBe(1);
    expect(model.components).toEqual(sir.components);
  };
  const places = async () => {
    await expect(node(page, sir.components[0]?.id ?? "")).toBeVisible();
    await settled(page);
    return page
      .locator(".react-flow__node")
      .evaluateAll((all) =>
        all.map((one) => [
          one.getAttribute("data-id"),
          (one as HTMLElement).style.transform,
          one.innerHTML.length > 0,
        ]),
      );
  };
  const first = await places();
  await unwritten();
  const ids = first.map(([one]) => one);
  for (const part of sir.components) expect(ids.filter((one) => one === part.id)).toHaveLength(1);
  expect(new Set(first.map(([, place]) => place)).size).toBe(first.length);
  await page.reload();
  await expect(page.locator("[data-fitted=true]")).toBeVisible();
  expect(await places()).toEqual(first);
  await unwritten();
});

test("a flow's ends are moved, turned round and undone", async ({ page, service }) => {
  const id = await open(page, service, infusion());
  await node(page, "infusion").click();
  const end = page.locator('.sf-pipe-end[data-end="from"]');
  const box = await end.boundingBox();
  if (box === null) throw new Error("no end");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  const below = await middle(page, "bag", 60, 120);
  await page.mouse.move(...below, { steps: 5 });
  await page.mouse.up();
  await expect(node(page, "cloud:infusion:from")).toBeVisible();
  await saved(page);
  const flow = await partOf(service, id, "infusion");
  expect(flow?.params).toMatchObject({ from: null, to: "body" });
  expect(flow?.ui?.from_at).toEqual({ x: expect.any(Number), y: expect.any(Number) });

  await page.getByRole("button", { name: "Reverse" }).click();
  await expect(node(page, "cloud:infusion:to")).toBeVisible();
  await saved(page);
  const turned = await partOf(service, id, "infusion");
  expect(turned?.params).toMatchObject({ from: "body", to: null });
  expect(turned?.ui).toEqual({ to_at: flow?.ui?.from_at });

  // The cloud is dragged by itself, and its fields follow.
  await page.mouse.move(...(await middle(page, "cloud:infusion:to")));
  await page.mouse.down();
  await page.mouse.move(...(await middle(page, "cloud:infusion:to", 0, 60)), { steps: 5 });
  await page.mouse.up();
  await expect
    .poll(async () => (await partOf(service, id, "infusion"))?.ui?.to_at)
    .not.toEqual(turned?.ui?.to_at);
  await expect(page.getByRole("button", { name: "Undo: move the end of infusion" })).toBeVisible();

  for (let step = 0; step < 3; step += 1) {
    await saved(page);
    await page.getByRole("button", { name: "Undo" }).click();
  }
  await saved(page);
  await expect(page.locator(".sf-cloud")).toHaveCount(0);
  expect(await partOf(service, id, "infusion")).toEqual(
    infusion().components.find((part) => part.id === "infusion"),
  );
});

test("deleting a stock offers to detach its flows", async ({ page, service }) => {
  const id = await open(page, service, infusion());
  await node(page, "body").click();
  await page.keyboard.press("Delete");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("checkbox", { name: /Detach these flows/ })).toBeChecked();
  await expect(dialog).toContainText("infusion, elimination_flow");
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(node(page, "body")).toHaveCount(0);
  await saved(page);
  expect((await partOf(service, id, "infusion"))?.params.to).toBeNull();
  expect((await partOf(service, id, "elimination_flow"))?.params.from).toBeNull();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(node(page, "body")).toBeVisible();
  await saved(page);

  await node(page, "body").click();
  await page.keyboard.press("Delete");
  await dialog.getByRole("checkbox", { name: /Detach these flows/ }).uncheck();
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(page.locator(".sf-gap")).toHaveCount(2);
  await expect(page.locator(".problems")).toContainText("E124");
});

test("a flow is added from the keyboard", async ({ page, service }) => {
  const id = await open(page, service, infusion());
  await palette(page, "Flow").focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Add a flow" });
  await dialog.getByLabel("To").selectOption("bag");
  await dialog.getByRole("button", { name: "Add", exact: true }).press("Enter");
  await expect(node(page, "flow_1")).toBeFocused();
  await saved(page);
  expect((await partOf(service, id, "flow_1"))?.params).toEqual({ from: null, to: "bag" });
  await expect(page.locator(".problems")).toContainText("E122");
});

test("a component of a type the diagram has not is drawn, read and deleted", async ({
  page,
  service,
}) => {
  const model = infusion();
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
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
});

test("a click on a link opens the expression it comes from", async ({ page, service }) => {
  await open(page, service, infusion());
  const link = page.locator(".sf-link-target");
  const at = await link.evaluate((path: SVGPathElement) => {
    const matrix = path.getScreenCTM();
    const middle = path.getPointAtLength(path.getTotalLength() / 2);
    const point = new DOMPoint(middle.x, middle.y).matrixTransform(matrix ?? undefined);
    return [point.x, point.y] as const;
  });
  await page.mouse.click(...at);
  await expect(node(page, "elimination_flow")).toHaveClass(/selected/);
  const rate = page.locator(".side-panel").getByRole("textbox", { name: /^Rate/ });
  await expect(rate).toBeFocused();
  // Its own name is not put in it, and the field keeps the focus.
  const before = await rate.inputValue();
  await node(page, "elimination_flow").click();
  await expect(rate).toBeFocused();
  await expect(rate).toHaveValue(before);
});

test("an end let go of by Escape stays, and no flow runs from a stock to itself", async ({
  page,
  service,
}) => {
  const id = await open(page, service, infusion());
  const undo = page.getByRole("button", { name: "Undo", exact: true });
  await node(page, "infusion").click();
  const grip = async () => {
    const box = await page.locator('.sf-pipe-end[data-end="from"]').boundingBox();
    if (box === null) throw new Error("no end");
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
  };
  await grip();
  await page.mouse.move(...(await middle(page, "bag", 60, 120)), { steps: 5 });
  await expect(page.locator(".ends-line line")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".ends-line line")).toHaveCount(0);
  await page.mouse.up();
  await expect(node(page, "infusion")).toHaveClass(/selected/);
  const refused = page.getByText("A flow from a stock to itself changes nothing.");
  await grip();
  await page.mouse.move(...(await middle(page, "body")), { steps: 5 });
  await page.mouse.up();
  await expect(refused).toBeVisible();
  await expect(
    page.locator(".side-panel").getByRole("combobox", { name: /^To/ }).locator("option"),
  ).toHaveText(["Choose", "body", "eliminated", "Outside the model"]);
  // Back on its own stock: nothing to send.
  await grip();
  await page.mouse.move(...(await middle(page, "bag", 60, 120)), { steps: 5 });
  await page.mouse.move(...(await middle(page, "bag")), { steps: 5 });
  await page.mouse.up();
  await expect(undo).toBeDisabled();

  // With Flow chosen, a press on the end of the selected flow begins a new flow.
  await palette(page, "Flow").click();
  await grip();
  // Its other end is one that the side panel does not lie over.
  await page.mouse.move(...(await middle(page, "body")), { steps: 5 });
  await page.mouse.up();
  await expect(node(page, "flow_1")).toBeVisible();
  await saved(page);
  expect((await partOf(service, id, "infusion"))?.params.from).toBe("bag");
  // Two clicks on one stock keep the first end and ask for another.
  await palette(page, "Flow").click();
  await page.mouse.click(...(await middle(page, "bag")));
  await page.mouse.click(...(await middle(page, "bag")));
  await expect(page.locator(".palette [role=status]")).toContainText("where the flow ends");
  await page.mouse.click(...(await middle(page, "body")));
  await expect(node(page, "flow_2")).toBeVisible();
});

test("the dialog lets go of a stock another client removes", async ({ page, service }) => {
  const id = await open(page, service, infusion());
  await palette(page, "Flow").focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Add a flow" });
  await dialog.getByLabel("To").selectOption("eliminated");
  await expect(dialog.getByLabel("From").locator("option")).toHaveText([
    "Outside the model",
    "bag",
    "body",
  ]);
  const removed = await service.api("POST", `/v1/projects/${id}/model/edits`, {
    edits: [
      { edit: "set_setting", id: "elimination_flow", path: "/to", value: null },
      { edit: "remove_component", id: "eliminated" },
    ],
  });
  expect(removed.status, JSON.stringify(removed.body)).toBe(200);
  await expect(dialog.getByLabel("To")).toHaveValue("");
  await dialog.getByRole("button", { name: "Add", exact: true }).click();
  await expect(node(page, "flow_1")).toBeVisible();
  await saved(page);
  expect((await partOf(service, id, "flow_1"))?.params).toEqual({ from: null, to: null });
});

for (const theme of ["light", "dark"] as const) {
  test(`the diagram meets WCAG 2.2 AA in the ${theme} theme`, async ({ page, service }) => {
    await page.emulateMedia({ colorScheme: theme });
    await open(page, service, infusion());
    await node(page, "infusion").click();
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(violations).toEqual([]);
  });
}
