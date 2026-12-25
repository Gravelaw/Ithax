/**
 * A file dropped on the window outside a drop area does nothing, on every screen (#710): the
 * page stays, no tab opens and no file is imported. The drop is a real one, sent through Chromium's own
 * drag events, since a scripted DragEvent has no default action to stop. The Data screen is a
 * drop area: it imports the file as its button does (#715).
 */
import { writeFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

/** Drags the file at `path` over the window and drops it at (x, y). */
async function dropFile(
  page: Page,
  path: string,
  x: number,
  y: number,
  types: readonly ("dragEnter" | "dragOver" | "drop")[] = ["dragEnter", "dragOver", "drop"],
): Promise<void> {
  const session = await page.context().newCDPSession(page);
  const data = { items: [], files: [path], dragOperationsMask: 1 };
  for (const type of types) {
    await session.send("Input.dispatchDragEvent", { type, x, y, data });
  }
  await session.detach();
}

test("a file dropped on any screen opens nothing, and imports nothing that is not data", async ({
  page,
  service,
  sent,
}, info) => {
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

test("a file dropped on the Data screen is imported as by its button", async ({
  page,
  service,
  sent,
}, info) => {
  const file = info.outputPath("walks.csv");
  writeFileSync(file, "day,minutes\nMon,1\nTue,3\n");
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/data/${id}`;
  }, pid);
  await expect(page.getByText("No files imported yet.")).toBeVisible();
  const cover = page.locator(".drop-cover");
  await dropFile(page, file, 640, 500, ["dragEnter", "dragOver"]);
  await expect(cover).toHaveClass(/ over/);
  // It covers the screen, and the rail is not part of it.
  const [drop, main] = [
    await cover.boundingBox(),
    await page.locator(".data-screen").boundingBox(),
  ];
  expect(drop).toEqual(main);
  await dropFile(page, file, 38, 700, ["dragOver"]);
  await expect(cover).not.toHaveClass(/ over/);
  await dropFile(page, file, 640, 500);
  await expect(page.getByRole("heading", { name: "walks.csv" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Tue" })).toBeVisible();
  expect(
    sent.filter(({ method, path }) => method === "POST" && path.endsWith("/data")),
  ).toHaveLength(1);
});
