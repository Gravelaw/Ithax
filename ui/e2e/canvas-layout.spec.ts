/**
 * The Canvas at 200% text and below 1,024 px (#93, Reviewer B finding 4; WCAG 1.4.4 and
 * 1.4.10, `docs/design/accessibility.md`; design-system.md "Spacing and layout": "Below
 * 1024 px wide the side panel becomes an overlay that opens on selection").
 *
 * In each case the top bar shows every tool whole, Run with it, and the side panel is not a
 * column taking the canvas's room: it opens over the canvas when a block is selected and
 * closes with its Close button. At the designed size the panel stays a column.
 */
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

async function open(page: Page, service: Service, textSize: number): Promise<void> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize },
  });
  const made = (await service.api("POST", "/v1/projects", {
    name: "Coffee shop queue",
    template: "coffee_shop",
  })) as { body: { id: string } };
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((pid) => {
    window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
  }, made.body.id);
  await expect(page.locator(".save-state")).toHaveText("Saved");
}

/** Each control wholly inside the window and inside the top bar. */
async function whole(page: Page, controls: Locator[]): Promise<void> {
  const bar = await page.locator(".topbar").boundingBox();
  if (bar === null) throw new Error("no top bar");
  for (const control of controls) {
    await expect(control).toBeInViewport({ ratio: 1 });
    const box = await control.boundingBox();
    if (box === null) throw new Error("a control has no box");
    expect(box.y).toBeGreaterThanOrEqual(bar.y - 0.5);
    expect(box.y + box.height).toBeLessThanOrEqual(bar.y + bar.height + 0.5);
  }
}

function tools(page: Page): Locator[] {
  const bar = page.locator(".topbar");
  return [
    bar.getByRole("button", { name: "Undo" }),
    bar.getByRole("button", { name: "Redo" }),
    bar.getByRole("button", { name: "Run", exact: true }),
    bar.getByRole("button", { name: "Run options" }),
  ];
}

for (const [name, width, height, textSize] of [
  ["200% text at 1,280 × 800", 1280, 800, 200],
  ["100% text at 900 × 700", 900, 700, 100],
] as const) {
  test(`the canvas reflows: ${name}`, async ({ page, service }) => {
    await page.setViewportSize({ width, height });
    await open(page, service, textSize);
    await whole(page, tools(page));

    // No block selected: no panel over the canvas, and the canvas has the room.
    const sheet = page.locator(".side-sheet");
    await expect(sheet).toBeHidden();
    const canvas = await page.locator(".canvas-flow").boundingBox();
    expect(canvas?.width ?? 0).toBeGreaterThan(width * 0.4);

    // Selecting a block opens the panel over the canvas; Close closes it.
    await page.locator('.react-flow__node[data-id="till"]').click();
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole("textbox", { name: "Id" })).toHaveValue("till");
    await expect(sheet).toBeInViewport({ ratio: 1 });
    const after = await page.locator(".canvas-flow").boundingBox();
    expect(after?.width).toBe(canvas?.width);
    await sheet.getByRole("button", { name: "Close the side panel" }).click();
    await expect(sheet).toBeHidden();

    // The parameters, with nothing selected, open from the project's name in the top bar.
    await page.locator(".title-button").click();
    await expect(sheet).toBeVisible();
  });
}

test("when narrow, the review list opens the panel and takes the focus (review of PR #192)", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 900, height: 700 });
  await open(page, service, 100);
  const pid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
  const current = await service.api("GET", `/v1/projects/${pid}/model`);
  await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    edits: [{ edit: "set_setting", id: "till", path: "/capacity", value: 3 }],
    base_revision: (current.body as { revision: number }).revision,
  });
  const review = page.getByRole("button", { name: "1 change to review" });
  await expect(review).toBeVisible();
  await expect(page.locator(".side-sheet")).toBeHidden();
  await review.click();
  await expect(page.locator(".side-sheet")).toBeVisible();
  await expect(page.locator("#review-heading")).toBeFocused();
});

test("a draft in the panel survives the window crossing the narrow width (review of PR #192)", async ({
  page,
  service,
}) => {
  await open(page, service, 100);
  await page.locator('.react-flow__node[data-id="till"]').click();
  const id = page.locator(".side-panel").getByRole("textbox", { name: "Id" });
  await id.fill("till_draft");
  await page.setViewportSize({ width: 900, height: 700 });
  await expect(page.locator(".side-sheet")).toBeVisible();
  await expect(page.locator(".side-panel").getByRole("textbox", { name: "Id" })).toHaveValue(
    "till_draft",
  );
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page.locator(".side-panel").getByRole("textbox", { name: "Id" })).toHaveValue(
    "till_draft",
  );
});

test("when narrow, F2 and a chosen problem open the closed panel (review of pull request 192)", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 900, height: 700 });
  await open(page, service, 100);
  const sheet = page.locator(".side-sheet");
  const till = page.locator('.react-flow__node[data-id="till"]');

  // F2 with the block selected and the panel closed: the panel opens on the Id field.
  await till.click();
  await sheet.getByRole("button", { name: "Close the side panel" }).click();
  await expect(sheet).toBeHidden();
  await till.focus();
  await page.keyboard.press("F2");
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("textbox", { name: "Id" })).toBeFocused();

  // A problem about the selected block, with the panel closed: the panel opens.
  const pid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
  const current = await service.api("GET", `/v1/projects/${pid}/model`);
  await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    edits: [{ edit: "set_parameter", id: "tills", value: 0 }],
    base_revision: (current.body as { revision: number }).revision,
  });
  const row = page
    .locator(".problems")
    .getByRole("button", { name: /^Error/ })
    .first();
  await expect(row).toBeVisible();
  await sheet.getByRole("button", { name: "Close the side panel" }).click();
  await expect(sheet).toBeHidden();
  await row.click();
  await expect(sheet).toBeVisible();
});

/** What React Flow 13 changed by default or by its cascade layer, held as it was (#704). */
test("the canvas keeps its margins, line order, cursor and focus marks", async ({
  page,
  service,
}) => {
  await open(page, service, 100);
  const flow = page.locator(".canvas-flow");
  await expect(flow).toHaveAttribute("data-fitted", "true");
  const till = page.locator('.react-flow__node[data-id="till"]');

  // Fit leaves room for a model a tenth larger: 1/22 of the width on each side, and at the left
  // a strip's width and 16 px more. In a window the model does not fit at 100%.
  await page.setViewportSize({ width: 800, height: 800 });
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  const small = await flow.boundingBox();
  if (small === null) throw new Error("the canvas has no box");
  const side = Math.floor(small.width / 22);
  await expect(async () => {
    const first = await page.locator('.react-flow__node[data-id="arrivals"]').boundingBox();
    const last = await page.locator('.react-flow__node[data-id="exit"]').boundingBox();
    if (first === null || last === null) throw new Error("a block has no box");
    const strip = await page.locator(".palette").boundingBox();
    if (strip === null) throw new Error("the strip has no box");
    expect(Math.abs(first.x - strip.x - strip.width - 16)).toBeLessThan(1.5);
    expect(Math.abs(small.x + small.width - last.x - last.width - side)).toBeLessThan(1.5);
  }).toPass();
  await page.setViewportSize({ width: 1280, height: 800 });
  const room = await flow.boundingBox();
  if (room === null) throw new Error("the canvas has no box");

  // The lines of a selected block stay where they were in the order of drawing.
  const order = () =>
    page
      .locator(".react-flow__edges svg:has(.react-flow__edge)")
      .evaluateAll((lines) => lines.map((line) => getComputedStyle(line).zIndex));
  const before = await order();
  expect(before.length).toBeGreaterThan(0);
  await till.click();
  await expect(till).toHaveClass(/\bselected\b/);
  expect(await order()).toEqual(before);

  // A block focused from the keyboard has the dashed ring, which is not the solid one of a
  // selected block; the box round several has only its border.
  const outline = (selector: string) =>
    page.locator(selector).evaluate((element) => getComputedStyle(element).outlineStyle);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Tab");
  await expect(page.locator(".react-flow__node:focus-visible")).toHaveCount(1);
  expect(await outline(".react-flow__node:focus-visible")).toBe("dashed");
  await page.keyboard.down("Shift");
  // Above the strip, the notices and the zoom controls, 16 px from the edges.
  await page.mouse.move(room.x + 90, room.y + 5);
  await page.mouse.down();
  await page.mouse.move(room.x + room.width / 2, room.y + room.height - 130, { steps: 5 });
  await page.mouse.up();
  await page.keyboard.up("Shift");
  await expect(page.locator(".react-flow__nodesselection-rect")).toBeFocused();
  expect(await outline(".react-flow__nodesselection-rect")).toBe("none");

  // While a block type waits to be placed, the pointer over the empty canvas is a cross.
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Queue", exact: true }).click();
  await expect(page.locator(".canvas-screen")).toHaveClass(/\bplacing\b/);
  expect(
    await page
      .locator(".react-flow__pane")
      .evaluate((pane) => getComputedStyle(pane, "::before").cursor),
  ).toBe("crosshair");
});

test("blocks keep their room between them at 200% text", async ({ page, service }) => {
  await open(page, service, 200);
  await expect(page.locator("[data-fitted=true]")).toBeVisible();
  const boxes = await page
    .locator(".react-flow__node")
    .evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().toJSON() as DOMRect));
  expect(boxes.length).toBe(3);
  const over = boxes.flatMap((a, index) =>
    boxes
      .slice(index + 1)
      .filter((b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom),
  );
  expect(over).toEqual([]);
});
