/**
 * A file dropped on the window outside a drop area does nothing, on every screen (#710): the
 * page stays, no tab opens and no file is imported. The drop is a real one, sent through Chromium's own
 * drag events, since a scripted DragEvent has no default action to stop. The Data screen is a
 * drop area: it imports the file as its button does (#715).
 */
import { mkdirSync, writeFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

/** Drags the file at `path` over the window and drops it at (x, y). */
async function dropFile(
  page: Page,
  path: string,
  x: number,
  y: number,
  types: readonly ("dragEnter" | "dragOver" | "dragCancel" | "drop")[] = [
    "dragEnter",
    "dragOver",
    "drop",
  ],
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

async function openData(page: Page, service: Service): Promise<void> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/data/${id}`;
  }, pid);
  await expect(page.getByText("No files imported yet.")).toBeVisible();
}

test("a file dropped on the Data screen is imported as by its button", async ({
  page,
  service,
  sent,
}, info) => {
  const file = info.outputPath("walks.csv");
  writeFileSync(file, "day,minutes\nMon,1\nTue,3\n");
  await openData(page, service);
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

test("the cover goes with the drag, and never takes a click after it", async ({
  page,
  service,
  sent,
}, info) => {
  const file = info.outputPath("walks.csv");
  writeFileSync(file, "day,minutes\nMon,1\nTue,3\n");
  await openData(page, service);
  await dropFile(page, file, 640, 500);
  await expect(page.getByRole("heading", { name: "walks.csv" })).toBeVisible();
  const cover = page.locator(".drop-cover");
  const remove = page.getByRole("button", { name: "Remove walks.csv" });
  const dialog = page.getByRole("dialog");

  await test.step("a drop on a dialog, or beside it, while it is open", async () => {
    await remove.click();
    const box = await dialog.boundingBox();
    if (box === null) throw new Error("no dialog");
    for (const [x, y] of [
      [box.x + box.width / 2, box.y + box.height / 2],
      [box.x + box.width / 2, box.y + box.height + 60],
    ] as const) {
      await dropFile(page, file, x, y);
      await expect(cover).not.toHaveClass(/ over/);
    }
    // Clicks answer, in the dialog and then on the screen.
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toHaveCount(0);
  });

  await test.step("a folder is refused in words", async () => {
    const folder = info.outputPath("walks-2026");
    mkdirSync(folder);
    await dropFile(page, folder, 640, 500);
    await expect(
      page.getByText("Nothing was imported: walks-2026 is a folder. Drop one file at a time."),
    ).toBeVisible();
    await expect(cover).not.toHaveClass(/ over/);
  });

  await test.step("a drag seen once on the screen, then on the rail or outside", async () => {
    await dropFile(page, file, 640, 500, ["dragEnter"]);
    await dropFile(page, file, 38, 700, ["dragOver"]);
    await expect(cover).not.toHaveClass(/ over/);
    // A drag whose end was never told to the page: the next press ends it.
    await dropFile(page, file, 640, 500, ["dragEnter", "dragCancel"]);
    await expect(cover).toHaveClass(/ over/);
    await page.mouse.click(640, 700);
    await expect(cover).not.toHaveClass(/ over/);
    await remove.click();
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Cancel" }).click();
  });
  expect(
    sent.filter(({ method, path }) => method === "POST" && path.endsWith("/data")),
  ).toHaveLength(1);
});
