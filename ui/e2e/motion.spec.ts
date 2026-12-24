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

async function open(page: Page, service: Service, motion: string): Promise<string> {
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
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  return (made.body as { id: string }).id;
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
  expect(press(steps["new selection"])).toEqual(["panel-section opacity"]);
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
  await page.getByRole("button", { name: "Close the panel" }).click();
  await expect(sheet).toBeHidden();
  expect(await moved(page)).toEqual(expect.arrayContaining(["side-sheet visibility"]));
  await page.locator(".topbar").getByRole("button", { name: "Show the panel" }).click();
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

test("a finished run's results arrive as a card", async ({ page, service }) => {
  await open(page, service, "full");
  await page.locator(".project").first().click();
  const run = page.getByRole("banner").getByRole("button", { name: "Run" });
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
