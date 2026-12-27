/**
 * The canvas's one fit (#753; docs/design/canvas-interactions.md "Zoom and pan"), in the running
 * interface: the opening view is the one Ctrl+0 gives, and no block of it lies under a notice,
 * the zoom controls or the minimap. The arithmetic is in `src/canvas/fit.test.ts`.
 */
import type { Page } from "@playwright/test";
import type { Template } from "../src/api/types";
import { expect, test } from "./fixtures";
import { isGraph } from "./gallery";
import { settled } from "./palette";
import type { Service } from "./service";

async function make(service: Service, template: string, textSize = 100): Promise<string> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize, motion: "off" },
  });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template });
  return encodeURIComponent((made.body as { id: string }).id);
}

async function open(page: Page, service: Service, pid: string): Promise<void> {
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/canvas/${id}`;
  }, pid);
  await settled(page);
  await expect(page.locator(".canvas-flow")).toHaveAttribute("data-fitted", "true");
}

async function edit(service: Service, pid: string, edits: unknown[]): Promise<void> {
  const path = `/v1/projects/${pid}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const answer = await service.api("POST", `${path}/edits`, { edits, base_revision: revision });
  expect(answer.status).toBe(200);
}

const view = (page: Page) => page.locator(".react-flow__viewport").getAttribute("style");

/** The blocks that are not wholly shown, and by what. */
const hidden = (page: Page) =>
  page.evaluate(() => {
    const flow = document.querySelector(".canvas-flow")?.getBoundingClientRect();
    if (flow === undefined) return ["no canvas"];
    const over = [
      ...document.querySelectorAll(
        ".palette, .canvas-notices > *, .zoom-controls, .problems:not(.problems-none), .react-flow__minimap",
      ),
    ].map((part) => ({ name: part.className, box: part.getBoundingClientRect() }));
    return [...document.querySelectorAll(".react-flow__node")].flatMap((block) => {
      const { top, bottom, left, right } = block.getBoundingClientRect();
      const id = block.getAttribute("data-id");
      const outside =
        top < flow.top || bottom > flow.bottom || left < flow.left || right > flow.right;
      return [
        ...(outside ? [`${id} is outside`] : []),
        ...over
          .filter(
            ({ box }) =>
              left < box.right && right > box.left && top < box.bottom && bottom > box.top,
          )
          .map(({ name }) => `${id} is under ${name}`),
      ];
    });
  });

/** Two columns of six blocks more: as tall as the canvas. */
const TALL = Array.from({ length: 12 }, (_, at) => ({
  edit: "add_component",
  id: `sink_${at + 1}`,
  type: "sink",
  params: {},
  ui: { x: 40 + (at % 2) * 224, y: 160 + Math.floor(at / 2) * 120 },
}));

for (const [name, width, height, textSize] of [
  ["1,280 × 800", 1280, 800, 100],
  ["1,024 × 640", 1024, 640, 100],
  ["1,280 × 800 at 200% text", 1280, 800, 200],
] as const) {
  test(`the opening view can be read, and Ctrl+0 gives every block clear: ${name}`, async ({
    page,
    service,
  }) => {
    await page.setViewportSize({ width, height });
    for (const template of ["coffee_shop", "warehouse_pick_pack"]) {
      await open(page, service, await make(service, template, textSize));
      const opened = await view(page);
      const outside = page.getByRole("button", { name: /outside the view$/ });
      const isWhole = (await outside.count()) === 0;
      if (isWhole) expect(await hidden(page)).toEqual([]);
      await page.locator(".canvas-flow").focus();
      await page.keyboard.press("Control+-");
      await expect.poll(() => view(page)).not.toBe(opened);
      await page.keyboard.press("Control+0");
      await expect.poll(() => hidden(page)).toEqual([]);
      // Where the whole model can be read, the two are one view. At 200% text no block of the first
      // view is cut off either, but its margins are less than a whole fit has.
      if (isWhole && textSize === 100) await expect.poll(() => view(page)).toBe(opened);
      await expect(outside).toHaveCount(0);
    }
  });
}

/** The templates that are drawn as a graph: all but the plans. */
async function drawnTemplates(service: Service): Promise<string[]> {
  const { body } = await service.api("GET", "/v1/templates");
  return (body as Template[]).filter(({ domain }) => isGraph(domain)).map(({ id }) => id);
}

/** The least size of the drawing's text on the screen, in pixels, and how many blocks are cut off. */
const read = (page: Page) =>
  page.evaluate(() => {
    const flow = document.querySelector(".canvas-flow")?.getBoundingClientRect();
    const view = document.querySelector<HTMLElement>(".react-flow__viewport");
    if (flow === undefined || view === null) return { least: 0, outside: -1 };
    const zoom = new DOMMatrix(getComputedStyle(view).transform).a;
    const words = [...view.querySelectorAll("*")].filter((part) =>
      [...part.childNodes].some((node) => node.nodeType === 3 && node.textContent?.trim() !== ""),
    );
    const least = Math.min(
      ...words.map((part) => Number.parseFloat(getComputedStyle(part).fontSize) * zoom),
    );
    const outside = [...view.querySelectorAll(".react-flow__node")].filter((node) => {
      const box = node.getBoundingClientRect();
      return (
        box.left < flow.left - 1 ||
        box.right > flow.right + 1 ||
        box.top < flow.top - 1 ||
        box.bottom > flow.bottom + 1
      );
    }).length;
    return { least, outside };
  });

for (const [width, height, textSize] of [
  [1280, 800, 100],
  [1920, 1080, 100],
  [1280, 800, 200],
] as const) {
  test(`every drawn template opens readable: ${width} × ${height}, ${textSize}% text`, async ({
    page,
    service,
  }) => {
    await page.setViewportSize({ width, height });
    for (const template of await drawnTemplates(service)) {
      const pid = await make(service, template, textSize);
      const { body } = await service.api("GET", `/v1/projects/${pid}/model`);
      const { components } = (body as { model: { components: unknown[] } }).model;
      await open(page, service, pid);
      const { least, outside } = await read(page);
      expect(least, template).toBeGreaterThanOrEqual(10.9);
      const button = page.getByRole("button", { name: /outside the view$/ });
      // Blocks wholly outside are not mounted, so it counts at least those that are cut off.
      const mounted = await page.locator(".react-flow__node").count();
      if (outside === 0 && mounted >= components.length) await expect(button).toHaveCount(0);
      else {
        const said = Number.parseInt(await button.innerText(), 10);
        expect(said, template).toBeGreaterThanOrEqual(outside);
        await button.click();
        await expect(button).toHaveCount(0);
        expect((await read(page)).outside).toBe(0);
      }
    }
  });
}

test("the view follows the window until the user moves it, and never the side panel", async ({
  page,
  service,
}) => {
  await open(page, service, await make(service, "warehouse_pick_pack"));
  const outside = page.getByRole("button", { name: /outside the view$/ });
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  await expect.poll(() => hidden(page)).toEqual([]);
  const opened = await view(page);
  // A window of another size: fitted again, whole as it was asked for.
  await page.setViewportSize({ width: 1100, height: 700 });
  await expect.poll(() => view(page)).not.toBe(opened);
  await expect.poll(() => hidden(page)).toEqual([]);
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect.poll(() => view(page)).toBe(opened);
  // The panel keeps the zoom, whatever it lies over.
  const zoom = page.locator(".zoom-level");
  const level = await zoom.innerText();
  await page.locator(".title-button").click();
  await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
  await expect(zoom).toHaveText(level);
  expect(await view(page)).toBe(opened);
  await page.locator(".title-button").click();
  // Moved by the user, it stays as it is.
  await page.locator(".canvas-flow").focus();
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => view(page)).not.toBe(opened);
  const chosen = await view(page);
  await page.setViewportSize({ width: 1100, height: 700 });
  await expect(outside).toBeVisible();
  expect(await view(page)).toBe(chosen);
});

test("a check slower than the opening view leaves no room for a list that does not come", async ({
  page,
  service,
}) => {
  const pid = await make(service, "warehouse_pick_pack", 200);
  await open(page, service, pid);
  const opened = await view(page);
  await page.route(/\/validate$/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.continue();
  });
  await open(page, service, pid);
  await expect.poll(() => view(page)).toBe(opened);
});

for (const [width, height, textSize] of [
  [1280, 800, 100],
  [1024, 640, 100],
  [1280, 800, 200],
] as const) {
  test(`blocks keep clear of a notice that comes: ${width} × ${height}, ${textSize}% text`, async ({
    page,
    service,
  }) => {
    await page.setViewportSize({ width, height });
    const large = textSize > 100;
    const pid = await make(service, large ? "warehouse_pick_pack" : "coffee_shop", textSize);
    if (!large) await edit(service, pid, TALL);
    await open(page, service, pid);
    await page.getByRole("button", { name: "Fit the model in view" }).click();
    await expect.poll(() => hidden(page)).toEqual([]);
    await edit(service, pid, [{ edit: "set_label", id: large ? "orders" : "till", label: "New" }]);
    await expect(page.locator(".canvas-notices")).toContainText("was changed by a script");
    await settled(page);
    await expect.poll(() => hidden(page)).toEqual([]);
  });
}

test("a notice does not move a view the user has chosen", async ({ page, service }) => {
  const pid = await make(service, "coffee_shop");
  await open(page, service, pid);
  const opened = await view(page);
  await page.locator(".canvas-flow").focus();
  // Up to where the notice will be.
  for (let press = 0; press < 8; press += 1) await page.keyboard.press("ArrowDown");
  await expect.poll(() => view(page)).not.toBe(opened);
  const chosen = await view(page);
  await edit(service, pid, [{ edit: "set_label", id: "till", label: "Till" }]);
  await expect(page.locator(".canvas-notices")).toContainText("was changed by a script");
  await settled(page);
  // A view that was the fitted one would be fitted again for this.
  expect((await hidden(page)).join()).toMatch(/ is under .*notice/);
  expect(await view(page)).toBe(chosen);
});

test("a branch's text keeps clear of its routes' names", async ({ page, service }) => {
  const pid = await make(service, "coffee_shop");
  const branch = (id: string, routes: string[], y: number) => ({
    edit: "add_component",
    id,
    type: "branch",
    params: { rule: "shortest_queue", routes },
    ui: { x: 40, y },
  });
  await edit(service, pid, [
    branch("split", ["left", "middle", "right"], 160),
    branch("reception", ["checkup", "dressing"], 320),
    branch("sorting_desk", ["a_very_long_route_name", "b"], 480),
  ]);
  await open(page, service, pid);
  const over = await page.locator(".block-routes").evaluateAll((branches) =>
    branches.flatMap((block) => {
      const right = Math.max(
        ...[...block.querySelectorAll(".block-title, .block-type")].map((text) => {
          const range = document.createRange();
          range.selectNodeContents(text);
          return range.getBoundingClientRect().right;
        }),
      );
      return [...block.querySelectorAll(".port-label")]
        .filter((name) => name.getBoundingClientRect().left < right)
        .map((name) => name.textContent);
    }),
  );
  expect(over).toEqual([]);
});
