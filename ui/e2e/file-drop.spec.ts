/**
 * A file dropped on the window outside a drop area does nothing, on every screen (#710): the
 * page stays, no tab opens and no file is imported. The drop is a real one, sent through Chromium's own
 * drag events, since a scripted DragEvent has no default action to stop.
 */
import { writeFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

/** Drags the file at `path` over the window and drops it at (x, y). */
async function dropFile(page: Page, path: string, x: number, y: number): Promise<void> {
  const session = await page.context().newCDPSession(page);
  const data = { items: [], files: [path], dragOperationsMask: 1 };
  for (const type of ["dragEnter", "dragOver", "drop"] as const) {
    await session.send("Input.dispatchDragEvent", { type, x, y, data });
  }
  await session.detach();
}

test("a file dropped on any screen does nothing", async ({ page, service, sent }, info) => {
  const file = info.outputPath("dropped.html");
  writeFileSync(file, "<title>dropped</title><p>The dropped file.</p>");
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = (await service.api("POST", "/v1/projects", {
    name: "Coffee shop queue",
    template: "coffee_shop",
  })) as { body: { id: string } };
  const pid = encodeURIComponent(made.body.id);
  const opened: string[] = [];
  page.context().on("page", (other) => opened.push(other.url()));
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  // A mark a navigation, or a reload, would clear.
  await page.evaluate(() => {
    (window as unknown as { stayed: boolean }).stayed = true;
  });
  for (const screen of [
    "home",
    "build",
    `canvas/${pid}`,
    `data/${pid}`,
    `experiment/${pid}`,
    `monitor/${pid}`,
    `results/${pid}`,
    "settings",
    "help",
  ]) {
    await test.step(screen, async () => {
      await page.evaluate((hash) => {
        window.location.hash = hash;
      }, `#/${screen}`);
      await expect(page.locator("main")).not.toBeEmpty();
      await page.waitForLoadState("networkidle");
      const before = page.url();
      // The main area, the rail and the top bar.
      for (const [x, y] of [
        [640, 500],
        [38, 700],
        [640, 20],
      ] as const) {
        await dropFile(page, file, x, y);
      }
      expect(
        await page.evaluate(() => (window as unknown as { stayed?: boolean }).stayed),
        `the page stays on ${screen}`,
      ).toBe(true);
      expect(page.url()).toBe(before);
      expect(sent.filter(({ method, path }) => method !== "GET" && /\/data\b/.test(path))).toEqual(
        [],
      );
      expect(opened).toEqual([]);
    });
  }
});
