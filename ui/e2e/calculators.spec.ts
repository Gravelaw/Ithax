/**
 * The Calculators screen against a real service and the built interface (issue 783): every
 * calculator the service lists opens on its worked example and answers it; a problem shows at
 * its field; the screen meets WCAG 2.2 AA in both themes.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function open(page: Page, service: Service, textSize = 100): Promise<void> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize },
  });
  await page.goto(service.url);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Calculators" })
    .click();
  await expect(page.getByRole("heading", { name: "Calculators", level: 1 })).toBeVisible();
}

const choose = (page: Page, title: string) =>
  page
    .getByRole("navigation", { name: "Calculators" })
    .getByRole("button", { name: title, exact: true })
    .click();

test("every calculator answers its published worked example", async ({ page, service }) => {
  test.setTimeout(120_000);
  await open(page, service);
  const { body } = await service.api("GET", "/v1/calculators");
  const calculators = body as { kind: string; title: string }[];
  expect(calculators.length).toBeGreaterThanOrEqual(12);
  for (const { title } of calculators) {
    await choose(page, title);
    await expect(page.getByRole("heading", { name: title, level: 2 })).toBeVisible();
    await page.getByRole("button", { name: "Calculate" }).click();
    // A calculator that wraps an engine has 20 s.
    await expect(page.getByRole("region", { name: "Answer" })).toBeVisible({ timeout: 25_000 });
    await expect(page.getByRole("region", { name: "Source" })).toBeVisible();
  }
});

test("a problem shows at its field, and the corrected form answers", async ({ page, service }) => {
  await open(page, service);
  await choose(page, "Economic order quantity");
  const demand = page.getByRole("textbox", { name: "Demand per period" });
  await demand.fill("a few");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(demand).toHaveAccessibleDescription(/must be a number/);
  await demand.fill("1300");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("region", { name: "Answer" })).toContainText("304.047");

  // A row's cell, in a calculator with lists.
  await choose(page, "Fault tree");
  await page.getByRole("button", { name: "Add a row to Basic events" }).click();
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("textbox", { name: "Name 7" })).toHaveAccessibleDescription(/needs/);
});

test("a problem of a whole row reads across, not one letter to a line", async ({
  page,
  service,
}) => {
  await open(page, service);
  await choose(page, "Reliability block diagram");
  await page.getByRole("textbox", { name: "Reliability 1" }).fill("");
  await page.getByRole("button", { name: "Calculate" }).click();
  const message = page.getByText("needs a 'reliability', or both");
  await expect(message).toBeVisible();
  expect((await message.boundingBox())?.width).toBeGreaterThan(130);
});

test("a wide answer meets WCAG 2.2 AA in a small window with large text", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 800, height: 600 });
  await open(page, service, 200);
  await choose(page, "Safety stock in a supply chain (guaranteed service)");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible({ timeout: 25_000 });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

for (const scheme of ["light", "dark"] as const) {
  test(`the forms and an answer meet WCAG 2.2 AA, in the ${scheme} theme`, async ({
    page,
    service,
  }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await open(page, service);
    for (const title of ["Human error probability (SPAR-H)", "Lot sizing (Wagner-Whitin)"]) {
      await choose(page, title);
      await page.getByRole("button", { name: "Calculate" }).click();
      await expect(page.getByRole("region", { name: "Answer" })).toBeVisible({ timeout: 25_000 });
      expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
    }
  });
}
