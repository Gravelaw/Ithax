/**
 * The rail's places, the run chip, the model in the side panel and the narrow window against a
 * real service (issue 845; spec 3 "Screens").
 */
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { showModel } from "./palette";
import type { Service } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** The coffee shop, opened on its canvas; its runs last `length` where one is given. */
async function open(page: Page, service: Service, length?: string): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = (await service.api("POST", "/v1/projects", {
    name: "Coffee shop queue",
    template: "coffee_shop",
  })) as { body: { id: string } };
  const pid = made.body.id;
  if (length !== undefined) {
    const edited = (await service.api("POST", `/v1/projects/${pid}/model/edits`, {
      base_revision: 0,
      edits: [{ edit: "set_experiment", id: "base", length }],
    })) as { status: number };
    expect(edited.status).toBe(200);
  }
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/canvas/${pid}`);
  await expect(page.getByRole("region", { name: "Canvas" })).toBeVisible();
  return pid;
}

const rail = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Screens" }).getByRole("button", { name });

test("the panel says what the model is, and its last answer once a run is done", async ({
  page,
  service,
}) => {
  await open(page, service);
  await showModel(page);
  const about = page.locator(".model-about");
  await expect(about.getByRole("heading", { name: "Coffee shop" })).toBeVisible();
  await expect(about).toContainText("Run length210 h");
  await expect(about).toContainText("None yet. Press Run to get one.");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Runs", level: 1, exact: true })).toBeVisible();
  await expect(rail(page, "Results")).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await rail(page, "Model").click();
  await showModel(page);
  await expect(about).toContainText("Key measuretill: average wait, ");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await about.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toBeVisible();
  await page.getByRole("button", { name: "See the runs" }).click();
  await expect(page.getByRole("heading", { name: "Runs", level: 1, exact: true })).toBeVisible();
});

test("a run that goes on is told on every screen, and its end where it was not watched", async ({
  page,
  service,
}) => {
  await open(page, service, "3000 h");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Running");
  const chip = page.locator(".run-chip");
  await expect(chip).toHaveCount(0);
  await rail(page, "Study").click();
  await expect(chip).toHaveText("Running");
  await rail(page, "Settings").click();
  await expect(chip).toHaveText("Running");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await expect(chip).toHaveText("Run done", { timeout: 90_000 });
  await chip.click();
  await expect(page.locator(".headline-card")).toBeVisible();
  await expect(chip).toHaveCount(0);
});

test("a narrow window says so where a model is edited, and Results reads well in it", async ({
  page,
  service,
}) => {
  await open(page, service);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.setViewportSize({ width: 480, height: 800 });
  await rail(page, "Model").click();
  const told = page.getByText("Editing a model needs a wide window");
  await expect(told).toBeVisible();
  await rail(page, "Results").click();
  await expect(page.locator(".headline-card")).toBeVisible();
  await expect(told).toHaveCount(0);
  // Nothing but a table, in its own box, is wider than the screen; no word of the answer is cut.
  const wide = await page.evaluate(() => {
    const main = document.querySelector("main") as HTMLElement;
    const right = main.getBoundingClientRect().right;
    return {
      page: main.scrollWidth - main.clientWidth,
      past: [...main.querySelectorAll("*")]
        .filter((part) => part.closest(".table-wrap, svg, canvas") === null)
        .filter((part) => part.getBoundingClientRect().right > right + 1)
        .map((part) => `${part.tagName}.${part.className}`),
    };
  });
  expect(wide).toEqual({ page: 0, past: [] });
});
