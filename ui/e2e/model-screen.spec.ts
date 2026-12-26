/**
 * The drawing takes the Model screen (issue 1064; spec 3 "Canvas behaviour", Views;
 * docs/design/canvas-interactions.md "Panes over the drawing"): how much of the window it has,
 * that what lies over it is reached by the keyboard, that nothing in hand is left under a pane,
 * and that nothing is cut off at 200% text. The pointer is in `panes.spec.ts`.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { block, settled, showModel, typeNames } from "./palette";
import type { Service } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

interface How {
  template?: string;
  textSize?: number;
  motion?: "off" | "full";
}

async function open(
  page: Page,
  service: Service,
  { template = "coffee_shop", textSize = 100, motion = "off" }: How = {},
): Promise<string> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize, motion },
  });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template });
  const { id } = made.body as { id: string };
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((pid) => {
    window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
  }, id);
  await settled(page);
  await expect(page.locator(".canvas-flow")).toHaveAttribute("data-fitted", "true");
  return id;
}

async function edit(service: Service, pid: string, edits: unknown[]): Promise<void> {
  const path = `/v1/projects/${encodeURIComponent(pid)}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const answer = await service.api("POST", `${path}/edits`, { edits, base_revision: revision });
  expect(answer.status).toBe(200);
}

const PANES =
  ".palette, .side-sheet:not(.closed), .zoom-controls, .canvas-notices > *, .after-run, .problems:not(.problems-none), .react-flow__minimap";

/** What lies over `item`, and "outside" when part of it is not in the drawing. */
const over = (item: Locator) =>
  item.evaluate((element, panes) => {
    const box = element.getBoundingClientRect();
    const canvas = document.querySelector(".canvas-flow")?.getBoundingClientRect();
    if (canvas === undefined) return ["no canvas"];
    const isOutside =
      box.left < canvas.left - 1 ||
      box.right > canvas.right + 1 ||
      box.top < canvas.top - 1 ||
      box.bottom > canvas.bottom + 1;
    const names = [...document.querySelectorAll(panes)]
      .filter((pane) => {
        const other = pane.getBoundingClientRect();
        return (
          box.left < other.right - 1 &&
          box.right > other.left + 1 &&
          box.top < other.bottom - 1 &&
          box.bottom > other.top + 1
        );
      })
      .map((pane) => pane.className);
    return [...(isOutside ? ["outside"] : []), ...names];
  }, PANES);

for (const [width, height] of [
  [1280, 800],
  [1920, 1080],
] as const) {
  test(`the drawing has at least 85% of a ${width} × ${height} window`, async ({
    page,
    service,
  }) => {
    await page.setViewportSize({ width, height });
    // template group: one of each domain that is drawn as a graph.
    for (const template of ["coffee_shop", "drug_infusion", "epidemic_agents"]) {
      await open(page, service, { template });
      await expect(page.locator(".side-sheet")).toBeHidden();
      const box = await page.locator(".canvas-flow").boundingBox();
      if (box === null) throw new Error("no canvas");
      expect((box.width * box.height) / (width * height), template).toBeGreaterThanOrEqual(0.85);
      // Nothing that opens takes any of it.
      await page.locator(".react-flow__node").first().click();
      await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
      expect(await page.locator(".canvas-flow").boundingBox()).toEqual(box);
    }
  });
}

test("the panes are reached and left by the keyboard alone", async ({ page, service }) => {
  const pid = await open(page, service);
  const sheet = page.locator(".side-sheet");
  const title = page.locator(".title-button");
  await expect(title).toHaveAccessibleName(/Shop/);

  // The model: from the project's name, and Escape gives the focus back.
  await title.focus();
  await page.keyboard.press("Enter");
  await expect(sheet.locator(".model-about")).toBeVisible();
  await expect(title).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("F6");
  await sheet.getByRole("button", { name: "Close the side panel" }).focus();
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(title).toBeFocused();

  // The strip has every type by name; the arrows go through them and Enter adds one.
  const names = await typeNames(page);
  expect(names.slice(0, 2)).toEqual(["Source", "Sink"]);
  await page.getByRole("button", { name: "Source", exact: true }).focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("button", { name: "Sink", exact: true })).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("ArrowUp");
  await expect(page.locator(".palette-item").last()).toBeFocused();
  await page.getByRole("button", { name: "Sink", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(block(page, "sink_1")).toBeFocused();
  await expect(sheet.getByRole("textbox", { name: "Id" })).toHaveValue("sink_1");
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();

  // Its names, and back.
  await page.getByRole("button", { name: "Show names" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#palette-filter")).toBeVisible();
  await page.getByRole("button", { name: "Hide names" }).press("Enter");
  await expect(page.locator("#palette-filter")).toBeHidden();

  // The problems, once there are some, from the link beside Run.
  await edit(service, pid, [{ edit: "set_parameter", id: "tills", value: 0 }]);
  await expect(page.locator(".problem-row").first()).toBeVisible();
  await page.locator("#run-reason").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".problems")).toBeFocused();
});

test("an item in hand is never left under a pane, and the view goes back", async ({
  page,
  service,
}) => {
  await open(page, service, { template: "warehouse_pick_pack", motion: "full" });
  const view = page.locator(".react-flow__viewport");
  const still = async () => {
    await page.waitForFunction(() => document.getAnimations().length === 0);
    let last = "";
    await expect
      .poll(async () => {
        const now = (await view.getAttribute("style")) ?? "";
        const isStill = now === last;
        last = now;
        return isStill;
      })
      .toBe(true);
    return last;
  };
  const before = await still();
  // The block furthest to the right that can be pressed is where the side panel comes.
  const ids = await page.locator(".react-flow__node").evaluateAll((nodes) =>
    nodes
      .map((node) => ({ id: node.getAttribute("data-id"), box: node.getBoundingClientRect() }))
      .filter(({ box }) => box.right < window.innerWidth && box.right > window.innerWidth - 336)
      .map(({ id }) => id),
  );
  const [id = null] = ids;
  if (id === null) throw new Error("no block where the panel comes");
  await block(page, id).click({ position: { x: 20, y: 10 } });
  await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
  await still();
  expect(await over(block(page, id))).toEqual([]);
  await page.getByRole("button", { name: "Close the side panel" }).click();
  await expect(page.locator(".side-sheet")).toBeHidden();
  await expect.poll(() => view.getAttribute("style")).toBe(before);

  // By the keyboard, every block in turn, at a zoom where many lie outside.
  await page.locator(".zoom-level").click();
  await still();
  await page.locator(".react-flow__node").first().focus();
  for (let press = 0; press < 8; press += 1) {
    await page.keyboard.press("Tab");
    await still();
    const focused = page.locator(".react-flow__node:focus");
    if ((await focused.count()) === 0) continue; // A line between two blocks.
    expect(await over(focused), (await focused.getAttribute("data-id")) ?? "").toEqual([]);
  }
});

test("at 200% text nothing of the screen is cut off, and it meets WCAG 2.2 AA", async ({
  page,
  service,
}) => {
  const pid = await open(page, service, { textSize: 200 });
  await edit(service, pid, [{ edit: "set_parameter", id: "tills", value: 0 }]);
  await expect(page.locator(".problem-row").first()).toBeVisible();
  const whole = async () => {
    for (const pane of await page.locator(PANES).all())
      await expect(pane).toBeInViewport({ ratio: 0.99 });
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  };
  await whole();
  await showModel(page);
  await whole();
  await page.locator(".title-button").click();
  await expect(page.locator(".side-sheet")).toBeHidden();
  await page.getByRole("button", { name: "Show names" }).click();
  await expect(page.locator("#palette-filter")).toBeVisible();
  await whole();
});
