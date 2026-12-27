/**
 * The top bar's order for the keyboard (issue 799; WCAG 2.4.3; `docs/design/accessibility.md`
 * "Focus order"): Tab visits its controls as they are drawn, from left to right, and why Run
 * waits, which stands first, is visited first.
 */
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

/** The coffee shop with a server whose required setting is gone: one step to undo, one error. */
async function broken(page: Page, service: Service, screen: string) {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", {
    name: "Shop",
    template: "coffee_shop",
  });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  const go = (to: string) =>
    page.evaluate((hash) => {
      window.location.hash = hash;
    }, `#/${to}/${pid}`);
  await go("canvas");
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await page.locator('.react-flow__node[data-id="till"]').click();
  await page.getByRole("combobox", { name: "Distribution" }).first().selectOption("weibull");
  await expect(page.locator("#run-reason")).toContainText("to fill in");
  if (screen !== "canvas") await go(screen);
  await expect(page.locator("#run-reason")).toContainText("to fill in");
  await expect(page.getByRole("button", { name: /^Undo:/ })).toBeEnabled();
}

for (const screen of ["canvas", "experiment"]) {
  test(`Tab visits the bar's controls from left to right on the ${screen} screen`, async ({
    page,
    service,
  }) => {
    await broken(page, service, screen);
    const bar = page.locator(".canvas-tools");
    const controls = bar.locator("button:not(:disabled), select:not(:disabled)");
    // The order drawn: by line, then from left to right.
    const drawn = await controls.evaluateAll((all) =>
      all
        .map((each) => ({ each, at: each.getBoundingClientRect() }))
        .sort((one, other) =>
          one.at.bottom <= other.at.top
            ? -1
            : other.at.bottom <= one.at.top
              ? 1
              : one.at.left - other.at.left,
        )
        .map(({ each }) => each.id || each.textContent || each.getAttribute("aria-label")),
    );
    expect(drawn.length).toBeGreaterThan(2);
    expect(drawn[0]).toBe("run-reason");
    expect(drawn.at(-1)).toBe(screen === "canvas" ? "Run options" : "Run");
    await page.locator("#run-reason").focus();
    const visited: string[] = [];
    for (const _ of drawn) {
      visited.push(
        await page.evaluate(
          () =>
            document.activeElement?.id ||
            document.activeElement?.textContent ||
            document.activeElement?.getAttribute("aria-label") ||
            "",
        ),
      );
      await page.keyboard.press("Tab");
    }
    expect(visited).toEqual(drawn);
    // The last Tab left the bar.
    expect(await bar.evaluate((each) => each.contains(document.activeElement))).toBe(false);
    await expect(bar.getByRole("button", { name: "Run", exact: true })).toHaveAccessibleDescription(
      /to fill in/,
    );
  });
}
