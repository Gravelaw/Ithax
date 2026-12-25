/**
 * What the pointer gets back (#711; docs/design/design-system.md "States" and "Elevation"),
 * read from the running page in both themes: the hover and pressed tints, the selected
 * item, and the three elevation levels.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Locator, Page } from "@playwright/test";
import type { DesignTokens, ThemeName } from "../src/theme/tokens";
import { expect, test } from "./fixtures";
import { REPOSITORY_ROOT } from "./service";

const designTokens = JSON.parse(
  readFileSync(join(REPOSITORY_ROOT, "docs", "design", "tokens.json"), "utf8"),
) as DesignTokens;

function rgb(hex: string): string {
  return `rgb(${[1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16)).join(", ")})`;
}

async function presses(page: Page, theme: ThemeName, control: Locator, primary = false) {
  const { hover, pressed, "accent-hover": deeper } = designTokens.themes[theme];
  await control.hover();
  await expect(control).toHaveCSS("background-color", rgb((primary ? deeper : hover) as string));
  await page.mouse.down();
  await expect(control).toHaveCSS("background-color", rgb((primary ? deeper : pressed) as string));
  // Let go elsewhere, so nothing is chosen.
  await page.mouse.move(2, 2);
  await page.mouse.up();
}

for (const theme of ["light", "dark"] as const) {
  test(`controls answer the pointer and layers stand apart: ${theme}`, async ({
    page,
    service,
  }) => {
    await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true, theme } });
    const made = await service.api("POST", "/v1/projects", {
      name: "Coffee shop",
      template: "coffee_shop",
    });
    const colours = designTokens.themes[theme];
    await page.goto(service.url);
    const rail = page.getByRole("navigation", { name: "Screens" });
    await expect(rail.getByRole("button", { name: "Home" })).toHaveCSS(
      "background-color",
      rgb(colours.selected as string),
    );
    await presses(page, theme, page.locator(".project").first());
    await presses(page, theme, page.locator(".entry").first());
    await presses(page, theme, page.locator(".gallery .secondary").first());
    await presses(page, theme, page.locator(".project-row .icon-button").first());
    await presses(page, theme, rail.getByRole("button", { name: "Settings" }));

    // A page, its cards and a dialog are three levels, by colour and by shadow.
    await expect(page.locator(".main")).toHaveCSS(
      "background-color",
      rgb(colours.canvas as string),
    );
    const recent = page.locator(".recent");
    await expect(recent).toHaveCSS("background-color", rgb(colours.surface as string));
    await page.getByRole("button", { name: "New empty project" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toHaveCSS("background-color", rgb(colours["surface-overlay"] as string));
    const shadow = (at: Locator) => at.evaluate((element) => getComputedStyle(element).boxShadow);
    expect(await shadow(recent)).not.toBe("none");
    expect(await shadow(dialog)).not.toBe(await shadow(recent));
    await presses(page, theme, dialog.getByRole("button", { name: "Create" }), true);
    await dialog.getByRole("button", { name: "Cancel" }).click();

    await page.evaluate(
      (pid) => {
        window.location.hash = `#/canvas/${pid}`;
      },
      (made.body as { id: string }).id,
    );
    await expect(page.locator(".save-state")).toHaveText("Saved");
    await presses(page, theme, page.locator(".palette-item").first());
    await presses(page, theme, page.locator(".zoom-level"));
    // Choosing a type tints it as selected, and the pointer over it does not take that away.
    await page.locator(".palette-item").first().click();
    await expect(page.locator(".palette-item").first()).toHaveCSS(
      "background-color",
      rgb(colours.selected as string),
    );
  });
}
