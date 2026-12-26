/**
 * Motion in the running page (#712; the choreography table of
 * docs/research/spec-3-motion-and-transitions.md). Every other end-to-end test runs with the
 * system asking for less motion; here it does not, except where the test says so.
 *
 * The page records each transition as it starts, so nothing here depends on catching one
 * half-way: `moved` lists what moved since it was last read.
 */
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

test.use({ contextOptions: { reducedMotion: "no-preference" } });

type Recorded = Window & { moves: string[] };
const TINTS = /color$/;

async function open(
  page: Page,
  service: Service,
  motion: string,
  { broken = true } = {},
): Promise<string> {
  await page.addInitScript(() => {
    const record: string[] = [];
    (window as unknown as { moves: string[] }).moves = record;
    window.addEventListener(
      "transitionrun",
      (event) => {
        const element = event.target as Element;
        record.push(`${element.classList[0] ?? element.tagName} ${event.propertyName}`);
      },
      { capture: true },
    );
  });
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true, motion } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  // One problem, so that the problems list can be opened and closed.
  const pid = (made.body as { id: string }).id;
  const path = `/v1/projects/${encodeURIComponent(pid)}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  if (broken)
    await service.api("POST", `${path}/edits`, {
      edits: [{ edit: "set_parameter", id: "tills", value: 0 }],
      base_revision: revision,
    });
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  return pid;
}

/** What moved since the last call, once everything is at rest; the tints only when asked. */
async function moved(page: Page, tints = false): Promise<string[]> {
  await page.waitForFunction(() => document.getAnimations().length === 0);
  const all = await page.evaluate(() => (window as unknown as Recorded).moves.splice(0));
  return [...new Set(all.filter((move) => tints || !TINTS.test(move)))].sort();
}

/** One round of the interface with the pointer: each step's name and what moved in it. */
async function round(page: Page, tints = false): Promise<Record<string, string[]>> {
  const steps: Record<string, string[]> = {};
  const step = async (name: string, act: () => Promise<void>) => {
    await act();
    steps[name] = await moved(page, tints);
  };
  const till = page.locator('.react-flow__node[data-id="till"]');
  await moved(page);
  await step("dialog opens", async () => {
    await page.getByRole("button", { name: "New empty project" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
  });
  await step("dialog closes", async () => {
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.locator(".scrim")).toHaveCount(0);
  });
  await step("screen change", async () => {
    await page.locator(".project").first().click();
    await expect(page.locator(".save-state")).toHaveText("Saved");
    await expect(till).toBeVisible();
  });
  await step("new selection", async () => {
    await till.click();
    await expect(page.locator("#block-id")).toHaveValue("till");
  });
  await step("problems", async () => {
    const toggle = page.getByRole("button", { name: /the problems list$/ });
    await toggle.click();
    await toggle.click();
    await expect(page.locator(".problem-rows")).toBeAttached();
  });
  return steps;
}

test("Full: each moment moves what the table names, and nothing else", async ({
  page,
  service,
}) => {
  await open(page, service, "full");
  // Nothing moves before the pointer is used: the page was only loaded.
  expect(await moved(page)).toEqual([]);
  const steps = await round(page);
  const press = (moves: string[] = []) =>
    moves.filter((move) => !/^(primary|secondary) /.test(move));
  expect(press(steps["dialog opens"])).toEqual(["dialog scale", "scrim opacity"]);
  expect(press(steps["dialog closes"])).toEqual(["scrim opacity"]);
  expect(steps["screen change"]).toContain("canvas-screen opacity");
  expect(press(steps["new selection"])).toEqual([
    "panel-section opacity",
    "side-sheet opacity",
    "side-sheet translate",
  ]);
  expect(press(steps.problems)).toEqual(["problem-rows opacity", "problem-rows translate"]);
});

for (const motion of ["reduced", "off"]) {
  test(`${motion}: nothing moves, and no tint fades`, async ({ page, service }) => {
    await open(page, service, motion);
    const steps = await round(page, true);
    expect(Object.values(steps).flat()).toEqual([]);
  });
}

test("system: nothing moves when the system asks for less motion", async ({ page, service }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, service, "system");
  expect(Object.values(await round(page, true)).flat()).toEqual([]);
});

test("the keyboard and a change of theme do not animate", async ({ page, service }) => {
  await open(page, service, "full");
  await page.getByRole("button", { name: "New empty project" }).press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".scrim")).toHaveCount(0);
  expect(await moved(page)).toEqual([]);

  // Every colour changes with the theme, and none of them fades: chosen here, or by the system.
  const background = () =>
    page.locator(".main").evaluate((main) => getComputedStyle(main).backgroundColor);
  await page.getByRole("navigation", { name: "Screens" }).getByText("Settings").click();
  const dark = page.getByRole("radio", { name: "Dark" });
  await dark.hover();
  await moved(page);
  const light = await background();
  await dark.click();
  await expect.poll(background).not.toBe(light);
  // The choice answers the press, and a button is off while it is saved; nothing else fades.
  const fades = await moved(page, true);
  expect(fades.filter((move) => !/^(choice|secondary) /.test(move))).toEqual([]);
  await page.getByRole("radio", { name: "System" }).first().click();
  await expect.poll(background).toBe(light);
  await moved(page);
  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(background).not.toBe(light);
  expect(await moved(page, true)).toEqual([]);
});

test("a dialog that fades takes no click and no focus", async ({ page, service }) => {
  await open(page, service, "full");
  const opener = page.getByRole("button", { name: "New empty project" });
  await opener.click();
  await expect(page.getByRole("dialog")).toBeVisible();
  // In one task of the page, so that the fade cannot have ended.
  const under = await opener.evaluate(async (button) => {
    const cancel = [...document.querySelectorAll<HTMLElement>(".dialog button")].find(
      (at) => at.textContent === "Cancel",
    );
    cancel?.click();
    // React answers a click in the microtask that follows it.
    await Promise.resolve();
    const { x, y, width, height } = button.getBoundingClientRect();
    return {
      fading: document.querySelector(".scrim.leaving") !== null,
      reached: button.contains(document.elementFromPoint(x + width / 2, y + height / 2)),
      inert: document.querySelector("#root")?.hasAttribute("inert"),
      focused: document.activeElement === button,
    };
  });
  expect(under).toEqual({ fading: true, reached: true, inert: false, focused: true });
  await opener.click();
  await expect(page.getByRole("dialog").getByRole("textbox")).toBeFocused();
});

test("the side sheet slides, takes the focus at once and does not move the screen", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 900, height: 700 });
  await open(page, service, "full");
  await page.locator(".project").first().click();
  const till = page.locator('.react-flow__node[data-id="till"]');
  await expect(till).toBeVisible();
  await moved(page);
  await till.click();
  const sheet = page.locator(".side-sheet");
  await expect(sheet).toBeInViewport({ ratio: 1 });
  expect(await moved(page)).toEqual(expect.arrayContaining(["side-sheet translate"]));
  await page.getByRole("button", { name: "Close the side panel" }).click();
  await expect(sheet).toBeHidden();
  expect(await moved(page)).toEqual(expect.arrayContaining(["side-sheet visibility"]));
  await page.locator(".title-button").click();
  await expect(sheet).toBeInViewport({ ratio: 1 });
  expect(await page.locator(".main").evaluate((main) => main.scrollLeft)).toBe(0);
});

test("a connection just made is drawn once, and is then a plain line", async ({
  page,
  service,
}) => {
  await open(page, service, "full");
  await page.locator(".project").first().click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await page.locator('.react-flow__node[data-id="arrivals"]').click();
  await moved(page);
  await page.keyboard.press("c");
  const dialog = page.getByRole("dialog", { name: "Connect arrivals" });
  await dialog.getByRole("combobox", { name: "Goes to" }).selectOption("exit.in");
  await dialog.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("arrivals.out now goes to exit.in")).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => (window as unknown as Recorded).moves))
    .toContain("react-flow__edge-path stroke-dashoffset");
  await expect(page.locator(".new-line")).toHaveCount(0);
  await expect(page.locator(".react-flow__edge-smoothstep")).toHaveCount(2);
});

test("a zoom or a centring that comes during a glide starts from where the glide goes", async ({
  page,
  service,
}) => {
  const id = await open(page, service, "full");
  await service.api("POST", `/v1/projects/${id}/model/edits`, {
    edits: [
      { edit: "add_component", id: "far", type: "server", params: {}, ui: { x: 900, y: 600 } },
    ],
  });
  await page.locator(".project").first().click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  const problem = page.locator(".problem-row", { hasText: "far" }).first();
  await expect(problem).toBeVisible();
  const level = page.locator(".zoom-level");
  const zoomIn = page.getByRole("button", { name: "Zoom in" });
  await level.click();
  await expect(level).toHaveText("100%");
  await zoomIn.dblclick();
  await expect(level).toHaveText("144%");
  await page.getByRole("button", { name: "Zoom out" }).dblclick();
  await expect(level).toHaveText("100%");

  // Clicks in one task of the page, so that the first glide cannot have ended.
  const click = (...names: string[]) =>
    page.evaluate((selectors) => {
      for (const selector of selectors) document.querySelector<HTMLElement>(selector)?.click();
    }, names);
  const offCentre = async () => {
    const far = await page.locator('.react-flow__node[data-id="far"]').boundingBox();
    const area = await page.locator(".react-flow").boundingBox();
    const strip = await page.locator(".palette").boundingBox();
    const sheet = await page.locator(".side-sheet").boundingBox();
    if (far === null || area === null || strip === null || sheet === null)
      return Number.POSITIVE_INFINITY;
    // Between the strip of block types and the side panel.
    const left = strip.x + strip.width;
    return Math.max(
      Math.abs(far.x + far.width / 2 - (left + sheet.x) / 2),
      Math.abs(far.y + far.height / 2 - area.y - area.height / 2),
    );
  };
  await problem.evaluate((row) => row.setAttribute("data-far", ""));
  await click('[aria-label="Zoom in"]', "[data-far]");
  await expect(level).toHaveText("120%");
  await expect.poll(offCentre).toBeLessThan(2);
  // The other way about: the zoom does not lose the centring, nor the fit.
  await click('[aria-label="Fit the model in view"]');
  await expect.poll(offCentre).toBeGreaterThan(50);
  await level.click();
  await expect(level).toHaveText("100%");
  await click("[data-far]", '[aria-label="Zoom in"]');
  await expect(level).toHaveText("120%");
  await expect.poll(offCentre).toBeLessThan(2);

  // A wheel breaks the glide off, and the next step starts from where the wheel left it.
  const canvas = await page.locator(".react-flow").boundingBox();
  if (canvas === null) throw new Error("no canvas");
  await page.mouse.move(canvas.x + canvas.width / 2, canvas.y + 40);
  await zoomIn.evaluate((button: HTMLElement) => {
    button.click();
    const pane = document.querySelector(".react-flow__pane");
    pane?.dispatchEvent(new WheelEvent("wheel", { deltaY: 200, bubbles: true, cancelable: true }));
  });
  await page.waitForFunction(() => document.getAnimations().length === 0);
  const left = Number.parseInt(await level.innerText(), 10);
  expect(left).toBeLessThan(120);
  await zoomIn.click();
  await expect
    .poll(async () => Math.abs(Number.parseInt(await level.innerText(), 10) - left * 1.2))
    .toBeLessThan(1.5);
});

test("a finished run's results arrive as a card", async ({ page, service }) => {
  await open(page, service, "full", { broken: false });
  await page.locator(".project").first().click();
  const run = page.getByRole("banner").getByRole("button", { name: "Run", exact: true });
  await expect(run).not.toHaveAttribute("aria-disabled", "true");
  await run.click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  expect(await moved(page)).toContain("progress-done scale");
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toBeVisible();
  expect(await moved(page)).toEqual(
    expect.arrayContaining(["headline-card opacity", "headline-card translate"]),
  );
});
