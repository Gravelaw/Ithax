/**
 * The drawing takes the Model screen (issue 1064; spec 3 "Canvas behaviour", Views;
 * docs/design/canvas-interactions.md "Panes over the drawing"): how much of the window it has,
 * that what lies over it is reached by the keyboard, that nothing in hand is left under a pane,
 * and that nothing is cut off at 200% text. The pointer is in `panes.spec.ts`.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { block, settled, showModel, typeNames } from "./palette";
import { REPOSITORY_ROOT, type Service } from "./service";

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
  ".palette, .side-sheet:not(.closed), .zoom-controls, .canvas-notices > *, .answer-card, .problems:not(.problems-none), .react-flow__minimap";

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

/** The part of the window that `drawing` has. */
const share = async (drawing: Locator, width: number, height: number) => {
  const box = await drawing.boundingBox();
  if (box === null) throw new Error("no drawing");
  return (box.width * box.height) / (width * height);
};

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

test("a plan and an outline have at least 85% of the window too", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  // template group: the plan; a chain has no template and is shown as an outline.
  const chain = JSON.parse(
    readFileSync(join(REPOSITORY_ROOT, "tests", "fixtures", "chain_training_shop.json"), "utf8"),
  );
  for (const [body, main] of [
    [{ name: "Plan", template: "product_mix" }, ".plan-main"],
    [{ name: "Chain", domain: "chain" }, ".outline-main"],
  ] as const) {
    const made = await service.api("POST", "/v1/projects", body);
    const { id } = made.body as { id: string };
    if (main === ".outline-main") {
      expect((await service.api("PUT", `/v1/projects/${id}/model`, chain)).status).toBe(200);
    }
    await page.evaluate((pid) => {
      window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
    }, id);
    await expect(page.locator(main)).toBeVisible();
    await settled(page);
    for (const [width, height] of [
      [1280, 800],
      [1920, 1080],
    ] as const) {
      await page.setViewportSize({ width, height });
      await expect
        .poll(() => share(page.locator(main), width, height), main)
        .toBeGreaterThanOrEqual(0.85);
    }
  }
});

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
  // A link once the check has ended: until then it is plain text, which takes no focus.
  await page.locator("button#run-reason").focus();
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

/** Whether an element is wholly under nothing and in the drawing. */
const isClear = async (item: Locator) => (await over(item)).length === 0;

/** Puts the coffee shop's blocks at these places across. */
const across = (service: Service, pid: string, places: Record<string, number>) =>
  edit(
    service,
    pid,
    Object.entries(places).map(([id, x]) => ({ edit: "set_ui", id, ui: { x, y: 0 } })),
  );

test("a deleted block hands the focus to one far outside the view", async ({ page, service }) => {
  const pid = await open(page, service);
  await across(service, pid, { arrivals: 0, till: 300, exit: 3000 });
  await settled(page);
  await page.reload();
  await expect(page.locator(".canvas-flow")).toHaveAttribute("data-fitted", "true");
  await expect(page.getByRole("button", { name: "1 outside the view" })).toBeVisible();
  await block(page, "till").click();
  await page.keyboard.press("Delete");
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(block(page, "exit")).toBeFocused();
  await expect.poll(() => isClear(block(page, "exit"))).toBe(true);
});

test("the panel of a block goes without showing the model first", async ({ page, service }) => {
  await open(page, service);
  const name = page.locator(".title-button");
  await name.evaluate((button) => {
    const seen: (string | null)[] = [];
    (window as unknown as { seen: unknown }).seen = seen;
    const look = () => seen.push(button.getAttribute("aria-expanded"));
    new MutationObserver(look).observe(button, { attributeFilter: ["aria-expanded"] });
  });
  for (let time = 0; time < 5; time += 1) {
    await block(page, "till").click();
    await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
    await page.locator(".react-flow__pane").click({ position: { x: 300, y: 30 } });
    await expect(page.locator(".side-sheet")).toHaveClass(/closed/);
  }
  expect(await page.evaluate(() => (window as unknown as { seen: unknown }).seen)).not.toContain(
    "true",
  );
});

test("the window may change its size while the panel is open", async ({ page, service }) => {
  await open(page, service, { template: "warehouse_pick_pack" });
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  await block(page, "to_packing").click({ position: { x: 20, y: 10 } });
  await expect.poll(() => isClear(block(page, "to_packing"))).toBe(true);
  await page.setViewportSize({ width: 1000, height: 640 });
  await expect.poll(() => isClear(block(page, "to_packing"))).toBe(true);
  await page.getByRole("button", { name: "Close the side panel" }).click();
  await expect(page.locator(".side-sheet")).toBeHidden();
  // The whole, as it was asked for, in the window there is now.
  for (const item of await page.locator(".react-flow__node").all())
    await expect.poll(() => isClear(item)).toBe(true);
  await expect(page.getByRole("button", { name: /outside the view$/ })).toHaveCount(0);
});

test("the item with the keyboard stays in sight as the panel closes, and as it moves", async ({
  page,
  service,
}) => {
  await open(page, service, { template: "warehouse_pick_pack", textSize: 200 });
  const unload = block(page, "unload");
  await unload.focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  await expect(unload).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
  await page.keyboard.press("Escape");
  await expect(page.locator(".side-sheet")).toBeHidden();
  await expect(unload).toBeFocused();
  await expect.poll(() => isClear(unload)).toBe(true);
});

test("a block moved under the panel is moved clear of it", async ({ page, service }) => {
  await open(page, service);
  await block(page, "exit").click();
  for (let press = 0; press < 6; press += 1) {
    await page.keyboard.press("Shift+ArrowRight");
    await settled(page);
  }
  await expect.poll(() => isClear(block(page, "exit"))).toBe(true);
});

test("a line that is chosen is not left under the panel", async ({ page, service }) => {
  await page.setViewportSize({ width: 1330, height: 800 });
  const pid = await open(page, service);
  await across(service, pid, { arrivals: 0, till: 800, exit: 1040 });
  await settled(page);
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  const line = page.locator(".react-flow__edge").last();
  await line.focus();
  await page.keyboard.press("Enter");
  const sheet = page.locator(".side-sheet");
  await expect(sheet).toBeInViewport({ ratio: 1 });
  await expect
    .poll(async () => {
      const [drawn, panel] = [await line.boundingBox(), await sheet.boundingBox()];
      if (drawn === null || panel === null) return Number.NEGATIVE_INFINITY;
      return panel.x - (drawn.x + drawn.width / 2);
    })
    .toBeGreaterThan(0);
});

test("a block let go on a line keeps the zoom, though its panel opens", async ({
  page,
  service,
}) => {
  await open(page, service);
  const from = await block(page, "arrivals").boundingBox();
  const to = await block(page, "till").boundingBox();
  if (from === null || to === null) throw new Error("not drawn");
  const pane = await page.locator(".react-flow__pane").boundingBox();
  if (pane === null) throw new Error("no canvas");
  await page
    .getByRole("button", { name: "Delay", exact: true })
    .dragTo(page.locator(".react-flow__pane"), {
      force: true,
      targetPosition: {
        x: (from.x + from.width + to.x) / 2 - pane.x,
        y: from.y + from.height / 2 - pane.y,
      },
    });
  await expect(block(page, "delay_1")).toBeFocused();
  await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
  await expect(page.locator(".zoom-level")).toHaveText("100%");
});

test("F6 goes on from the zoom controls as from the drawing", async ({ page, service }) => {
  const pid = await open(page, service);
  await edit(service, pid, [{ edit: "set_parameter", id: "tills", value: 0 }]);
  await expect(page.locator(".problem-row").first()).toBeVisible();
  await page.getByRole("button", { name: "Zoom in" }).focus();
  await page.keyboard.press("F6");
  await expect(page.locator(".problems")).toBeFocused();
});

test("a refit waits while a button is down, and for no release that never comes", async ({
  page,
  service,
}) => {
  await open(page, service, { template: "warehouse_pick_pack" });
  const view = () => page.locator(".react-flow__viewport").getAttribute("style");
  const before = await view();
  // A press whose release something outside the page takes, as a menu of the system does.
  await page
    .locator(".canvas-flow")
    .dispatchEvent("pointerdown", { pointerId: 1, button: 2, buttons: 2, pointerType: "mouse" });
  const size = page.locator(".canvas-flow");
  await page.setViewportSize({ width: 900, height: 800 });
  await expect.poll(async () => (await size.boundingBox())?.width ?? 0).toBeLessThan(900);
  await settled(page);
  expect(await view()).toBe(before);
  // The next move of the pointer has no button down.
  await page.mouse.move(400, 500);
  await expect.poll(view).not.toBe(before);
});

for (const textSize of [100, 200]) {
  test(`the run's options open over the drawing at ${textSize}% text`, async ({
    page,
    service,
  }, info) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await open(page, service, { template: "clinic_patient_flow", textSize });
    const button = page.getByRole("button", { name: "Run options" });
    const places = () =>
      page.locator(".canvas-tools button:not(#run-reason)").evaluateAll((all) =>
        all.map((each) => {
          const { left, top } = each.getBoundingClientRect();
          return [left, top];
        }),
      );
    const before = await places();
    await button.focus();
    await page.keyboard.press("Enter");
    const options = page.getByRole("group", { name: "Run options" });
    await expect(options).toBeInViewport({ ratio: 1 });
    await expect(options.getByRole("combobox", { name: "Experiment" })).toBeVisible();
    await options.getByRole("combobox", { name: "Fidelity" }).selectOption("sketch");
    await expect(page.getByText("Next run: Sketch")).toBeVisible();
    await expect(page.locator("#run-reason")).toHaveCount(0);
    // Nothing the user may press next has moved, where the bar has room for the words on its line.
    if (textSize === 100) expect(await places()).toEqual(before);
    // A press inside keeps it open: on a word, which focuses its field, and round the fields.
    await options.locator("label > span").first().click();
    await expect(options.getByRole("combobox", { name: "Experiment" })).toBeFocused();
    await options.click({ position: { x: 60, y: 8 } });
    await expect(options).toBeVisible();
    await page.screenshot({ path: info.outputPath("options.png") });
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(violations).toEqual([]);
    // Escape belongs to the options first; a press on the drawing closes them too.
    await page.keyboard.press("Escape");
    await expect(options).toBeHidden();
    await expect(button).toBeFocused();
    await button.click();
    await page.locator(".react-flow__pane").click({ position: { x: 500, y: 40 } });
    await expect(options).toBeHidden();
  });
}
