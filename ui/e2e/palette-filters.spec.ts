/**
 * The palette's filters and order against a real service (issue 272; the M9 design review,
 * choice 12): by text (a name or a description), by kind, A to Z, and the most used in this
 * model first, the order taken from the blocks the model holds.
 */
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { drop } from "./palette";

const palette = (page: Page) => page.getByRole("complementary", { name: "Blocks" });
const items = (page: Page) => palette(page).locator(".palette-item");

test("the palette filters by text and by kind, and sorts", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await service.api("POST", "/v1/projects", { name: "Shop" });
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Shop").click();
  await expect(page.locator(".save-state")).toHaveText("Saved");

  // It opens to the names, the filter and the orders (issue 1064).
  await palette(page).getByRole("button", { name: "Show names" }).click();

  // By kind, the design system's groups.
  await expect(palette(page).locator(".palette-group")).toHaveText(["Flow", "Work", "Resources"]);
  await page.getByLabel("Kind").selectOption({ label: "Resources" });
  await expect(items(page)).toHaveText(["Resource pool", "Schedule", "Opening hours", "Failure"]);
  // Text, read in descriptions too: a schedule's and opening hours' speak of pools.
  await page.getByRole("searchbox", { name: "Filter blocks" }).fill("pool");
  await expect(items(page)).toHaveText(["Resource pool", "Schedule", "Opening hours"]);
  await page.getByRole("searchbox", { name: "Filter blocks" }).fill("nothing like it");
  // Announced as a status (WCAG 4.1.3), not only shown.
  await expect(palette(page).getByRole("status")).toHaveText("No block matches.");
  await page.getByRole("searchbox", { name: "Filter blocks" }).fill("");
  await page.getByLabel("Kind").selectOption({ label: "All kinds" });

  // A to Z: one list, by name.
  await page.getByLabel("Order").selectOption({ label: "A to Z" });
  await expect(palette(page).locator(".palette-group")).toHaveText(["A to Z"]);
  await expect(items(page).first()).toHaveText("Assemble");

  // Most used in this model: two servers put Server first.
  await drop(page, "server", 300, 200, "server_1");
  await drop(page, "server", 500, 200, "server_2");
  await page.getByLabel("Order").selectOption({ label: "Most used" });
  await expect(items(page).first()).toHaveText("Server");
  await expect(items(page).nth(1)).toHaveText("Assemble");
});
