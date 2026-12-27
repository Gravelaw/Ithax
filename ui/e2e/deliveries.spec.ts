/** The routing lesson, from Home to its answer, on the screen of a routing model (issue 627). */
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function check(page: Page, name: string): Promise<void> {
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-${name}.png` });
}

test.setTimeout(120_000);

test("a day of deliveries is learnt, changed, run and typed in", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.getByRole("button", { name: "Start the lesson A day of deliveries" }).click();
  const card = page.locator(".step-card");
  await expect(card.getByRole("heading", { name: "The six customers" })).toBeVisible();
  const ringed = page.locator(".learn-target");
  await expect(ringed).toHaveAttribute("data-part", "school");
  await check(page, "stops");
  const next = card.getByRole("button", { name: "Next" });
  for (const part of ["van", "bakery", "kiosk"]) {
    await next.click();
    await expect(ringed).toHaveAttribute("data-part", part);
    await expect(ringed).toBeInViewport();
  }
  await next.click();
  await expect(card.getByRole("heading", { name: "Run it" })).toBeVisible();
  await expect(ringed).toHaveCount(0);
  await card.getByRole("button", { name: "Run the model" }).click();
  await expect(card.getByRole("status")).toHaveText(/^Your run: The day's deliveries cost £/, {
    timeout: 60_000,
  });
  await next.click();
  await expect(ringed).toHaveAttribute("data-part", "van");
  await expect(card.getByRole("list", { name: "The change" })).toHaveText(
    "capacity of van: 10 → 12",
  );
  await card.getByRole("button", { name: "Make the change" }).click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.getByRole("textbox", { name: "Capacity of van" })).toHaveValue("12");
  await check(page, "van");
  await card.getByRole("radio", { name: /falls by about £44/ }).check();
  await card.getByRole("button", { name: "Run the exercise" }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.getByText("That is right.")).toBeVisible();
  await expect(page.locator(".headline-card")).toContainText("The day's deliveries cost £141.45.");
  await check(page, "results");

  // Two cells typed one after the other are both kept, and the plan runs again.
  await page.getByRole("button", { name: "Back to the model" }).click();
  await card.getByRole("button", { name: "Exit lesson" }).click();
  await page.getByRole("textbox", { name: "Demand of kiosk" }).fill("3");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.type("9:15");
  await page.keyboard.press("Tab");
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.getByRole("textbox", { name: "Not before of kiosk" })).toHaveValue("9:15");
  await expect(page.getByRole("textbox", { name: "Demand of kiosk" })).toHaveValue("3");
  await page.getByRole("button", { name: "Add stop" }).click();
  await expect(page.getByRole("textbox", { name: "Name of stop_1" })).toBeFocused();
  await expect(page.locator(".problems")).toContainText("stop_1");
  await check(page, "typed");

  // The numbers that its template asks for are one press away, as on every Model screen.
  await page.getByRole("button", { name: "Your numbers" }).click();
  await expect(page.getByRole("heading", { name: "Your numbers" })).toBeVisible();
});
