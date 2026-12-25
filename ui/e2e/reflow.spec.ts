/**
 * Data, Experiment, Home, Calculators and Settings at 200% text and below 1,024 px (#710; WCAG 1.4.4 and
 * 1.4.10, `docs/design/accessibility.md`; design-system.md "Spacing and layout": "1024 px"
 * is 64 rem of the text size). When narrow their columns stack, every column has the
 * screen's width and nothing scrolls sideways; at the designed size they stand side by side.
 * The Canvas's own reflow is in `canvas-layout.spec.ts`.
 */
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

/** Each screen, its address and the grid that holds its columns. */
const SCREENS = [
  ["Home", "home", ".home"],
  ["Data", "data", ".data-screen"],
  ["Experiment", "experiment", ".experiment-screen"],
  ["Calculators", "calculators", ".calculators-screen"],
  ["Settings", "settings", ".settings-screen"],
] as const;

async function start(page: Page, service: Service, textSize: number): Promise<string> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize },
  });
  const made = (await service.api("POST", "/v1/projects", {
    name: "Coffee shop queue",
    template: "coffee_shop",
  })) as { body: { id: string } };
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  return made.body.id;
}

async function show(page: Page, screen: string, pid: string): Promise<void> {
  const inProject = screen === "data" || screen === "experiment";
  await page.evaluate(
    (hash) => {
      window.location.hash = hash;
    },
    inProject ? `#/${screen}/${encodeURIComponent(pid)}` : `#/${screen}`,
  );
  // Its second column is there once the service has listed the calculators.
  if (screen === "calculators") await expect(page.locator(".calculator")).toBeVisible();
}

/** Imports a file, so the Data screen's three columns all have their content. */
async function importFile(page: Page): Promise<void> {
  const rows = Array.from({ length: 40 }, (_, index) => `Mon,${1 + (index % 7) / 4}`);
  await page.locator("input.file-input").setInputFiles({
    name: "service_times.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`day,service_min\n${rows.join("\n")}\n`),
  });
  await expect(page.getByRole("rowheader", { name: "service_min" })).toBeVisible();
}

/** The columns of a grid, how much wider than its box the page is, and its children's boxes. */
async function layout(page: Page, grid: string) {
  await expect(page.locator(grid)).toBeVisible();
  return page.locator(grid).evaluate((element) => {
    const main = document.querySelector("main") as HTMLElement;
    const box = element.getBoundingClientRect();
    // An empty notices area is not drawn, so it is no column.
    const parts = [...element.children]
      .filter((child) => getComputedStyle(child).display !== "none")
      .map((child) => {
        const part = child.getBoundingClientRect();
        // Where what it holds ends, with its own padding below.
        const held = document.createRange();
        held.selectNodeContents(child);
        const { paddingBottom, borderBottomWidth } = getComputedStyle(child);
        const below = Number.parseFloat(paddingBottom) + Number.parseFloat(borderBottomWidth);
        return {
          name: child.className,
          left: part.left,
          right: part.right,
          width: part.width,
          empty: part.bottom - below - held.getBoundingClientRect().bottom,
        };
      });
    return {
      columns: new Set(parts.map((part) => Math.round(part.left))).size,
      sideways: main.scrollWidth - main.clientWidth,
      width: box.width,
      room: main.clientWidth,
      parts,
    };
  });
}

for (const [name, width, height, textSize] of [
  ["200% text at 1,280 × 800", 1280, 800, 200],
  ["100% text at 900 × 700", 900, 700, 100],
] as const) {
  test(`the screens' columns stack: ${name}`, async ({ page, service }) => {
    await page.setViewportSize({ width, height });
    const pid = await start(page, service, textSize);
    for (const [title, screen, grid] of SCREENS) {
      await test.step(title, async () => {
        await show(page, screen, pid);
        if (screen === "data") await importFile(page);
        const found = await layout(page, grid);
        expect(found.columns, title).toBe(1);
        expect(found.sideways, `${title} scrolls sideways`).toBe(0);
        expect(found.width).toBeGreaterThan(found.room * 0.8);
        for (const part of found.parts) {
          expect(part.left).toBeGreaterThanOrEqual(0);
          expect(part.right).toBeLessThanOrEqual(width);
          expect(part.width, `a column of ${title}`).toBeGreaterThan(found.width * 0.8);
          // No taller than what it holds: a pane's width is not its height here.
          expect(part.empty, `${part.name} of ${title}`).toBeLessThanOrEqual(24);
        }
      });
    }
  });
}

test("at the designed size the columns stand side by side, and follow the text size", async ({
  page,
  service,
}) => {
  const pid = await start(page, service, 100);
  for (const [title, screen, grid] of SCREENS) {
    await show(page, screen, pid);
    expect((await layout(page, grid)).columns, title).toBeGreaterThan(1);
  }
  // Settings is shown: a larger text size chosen there stacks it at once.
  await page.getByRole("radio", { name: "200%" }).check();
  await expect.poll(async () => (await layout(page, ".settings-screen")).columns).toBe(1);
});
