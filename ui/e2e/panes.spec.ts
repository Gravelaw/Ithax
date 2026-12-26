/**
 * The panes in the running interface (#714, #697; docs/design/design-system.md "Panes"):
 * dragging, the limits, what is remembered, that they lie over the drawing, and that a resize
 * never moves the user's view. The keyboard and the size menu are in `src/panes/Pane.test.tsx`.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

type Panes = Record<string, { size?: number; collapsed?: boolean }>;

async function open(page: Page, service: Service, panes: Panes = {}, textSize = 100) {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize },
    panes,
  });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  return (made.body as { id: string }).id;
}

async function show(page: Page, screen: string, pid: string): Promise<void> {
  await page.evaluate(
    (hash) => {
      window.location.hash = hash;
    },
    `#/${screen}/${encodeURIComponent(pid)}`,
  );
  await expect(page.locator(".save-state")).toHaveText("Saved");
  if (screen === "canvas") {
    await expect(page.locator(".canvas-flow")).toHaveAttribute("data-fitted", "true");
    await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
  }
}

/** The palette opened to its names, as a user who asked for them has it (issue 1064). */
const NAMES = { collapsed: false };

const till = (page: Page) => page.locator('.react-flow__node[data-id="till"]');

const divider = (page: Page, pane: string) =>
  page.getByRole("separator", { name: `Resize the ${pane}` });

const width = async (element: Locator) => (await element.boundingBox())?.width ?? 0;
const height = async (element: Locator) => (await element.boundingBox())?.height ?? 0;

/** Presses on a divider and moves the pointer by `dx`, `dy`; the button stays down. */
async function pull(page: Page, handle: Locator, dx: number, dy = 0): Promise<void> {
  const box = await handle.boundingBox();
  if (box === null) throw new Error("the divider has no box");
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + dx / 2, y + dy / 2);
  await page.mouse.move(x + dx, y + dy);
}

async function stored(service: Service): Promise<Panes> {
  const body = (await service.api("GET", "/v1/settings")).body as { settings: { panes: Panes } };
  return body.settings.panes;
}

/** Makes one block's setting wrong, so that the model has a problem. */
async function breakModel(service: Service, pid: string): Promise<void> {
  const path = `/v1/projects/${encodeURIComponent(pid)}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  await service.api("POST", `${path}/edits`, {
    edits: [{ edit: "set_parameter", id: "tills", value: 0 }],
    base_revision: revision,
  });
}

test("panes are dragged within their limits, and are as they were after a reload", async ({
  page,
  service,
}) => {
  const pid = await open(page, service, { palette: NAMES });
  await show(page, "canvas", pid);
  await till(page).click();
  const palette = page.locator(".palette");
  const side = page.locator(".side-pane");
  const view = page.locator(".react-flow__viewport");
  expect([await width(palette), await width(side)]).toEqual([208, 320]);
  await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
  const before = await view.getAttribute("style");
  const canvas = page.locator(".react-flow");
  const whole = await width(canvas);

  await pull(page, divider(page, "palette"), 48);
  expect(await width(palette)).toBeCloseTo(256, 0);
  // Nothing is written until the drag ends.
  expect(await stored(service)).toEqual({ palette: NAMES });
  await page.mouse.up();
  await expect.poll(() => stored(service)).toEqual({ palette: { size: 16, ...NAMES } });

  // Past the largest, and to the left for a pane on the right.
  await pull(page, divider(page, "side panel"), -400);
  await page.mouse.up();
  expect(await width(side)).toBe(480);
  // The drawing keeps its size and its zoom; only what is selected moves, out from under it.
  expect(await width(canvas)).toBe(whole);
  const zoom = (style: string | null) => /scale\(([\d.]+)\)/.exec(style ?? "")?.[1];
  expect(zoom(await view.getAttribute("style"))).toBe(zoom(before));
  await expect(async () => {
    const [block, panel] = [await till(page).boundingBox(), await side.boundingBox()];
    if (block === null || panel === null) throw new Error("not drawn");
    expect(block.x + block.width).toBeLessThanOrEqual(panel.x + 0.5);
  }).toPass();

  // Escape puts a drag back; past half the smallest size the pane collapses.
  await pull(page, divider(page, "palette"), 60);
  await page.keyboard.press("Escape");
  expect(await width(palette)).toBeCloseTo(256, 0);
  await page.mouse.up();
  expect(await width(palette)).toBeCloseTo(256, 0);
  await pull(page, divider(page, "palette"), -200);
  await page.mouse.up();
  await expect(page.locator("#palette-filter")).toBeHidden();
  const wanted = { palette: { size: 16 }, "side-panel": { size: 30 } };
  await expect.poll(() => stored(service)).toEqual(wanted);

  await page.reload();
  await show(page, "canvas", pid);
  await expect(page.locator("#palette-filter")).toBeHidden();
  await till(page).click();
  expect(await width(side)).toBe(480);
  await page.getByRole("button", { name: "Show names" }).click();
  expect(await width(palette)).toBe(256);
  await divider(page, "palette").dblclick();
  expect(await width(palette)).toBe(208);

  // "Reset layout" in Settings.
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByRole("button", { name: "Reset layout" }).click();
  await expect(page.getByText("Every pane is back to its standard size.")).toBeVisible();
  expect(await stored(service)).toEqual({});
  await show(page, "canvas", pid);
  await till(page).click();
  expect(await width(side)).toBe(320);
});

test("a drag let go of at once keeps the size it reached, not the one last drawn", async ({
  page,
  service,
}) => {
  const pid = await open(page, service, { palette: NAMES });
  await show(page, "canvas", pid);
  const palette = page.locator(".palette");
  /** Presses on the divider, then moves by `dx` and lets go before the page draws again. */
  const flick = async (dx: number) => {
    const handle = divider(page, "palette");
    await pull(page, handle, 0);
    await handle.evaluate((element, by) => {
      const { left, width, top } = element.getBoundingClientRect();
      const at = { clientX: left + width / 2 + by, clientY: top + 100 };
      const init = { ...at, bubbles: true, pointerId: 1, pointerType: "mouse" };
      element.dispatchEvent(new PointerEvent("pointermove", { ...init, buttons: 1 }));
      element.dispatchEvent(new PointerEvent("pointerup", init));
    }, dx);
    await page.mouse.up();
  };
  await flick(80);
  await expect.poll(() => stored(service)).toEqual({ palette: { size: 18, ...NAMES } });
  expect(await width(palette)).toBe(288);

  // A collapsed pane pulled out opens where the pointer went, not at its smallest.
  await page.getByRole("button", { name: "Hide names" }).click();
  const strip = await width(palette);
  await flick(240);
  expect(await width(palette)).toBeCloseTo(strip + 240, 0);

  // The last step of a steady drag counts, and so does where the button was let go.
  await flick(-24);
  expect(await width(palette)).toBeCloseTo(strip + 216, 0);
  // The service has it a moment after the page: a press is judged against what was saved.
  const before = { palette: { size: (strip + 216) / 16, ...NAMES } };
  await expect.poll(() => stored(service)).toEqual(before);
  // A press without a move changes nothing.
  await flick(0);
  expect(await stored(service)).toEqual(before);
});

for (const [name, textSize, size] of [
  ["a stored height of 40 rem", 100, 40],
  ["the standard height at 200% text", 200, 10],
] as const) {
  test(`the opening view leaves the problems list no more than half: ${name}`, async ({
    page,
    service,
  }) => {
    await page.setViewportSize({ width: 1280, height: 600 });
    // The check is answered only once the view is settled, so the list opens after it.
    const flow = page.locator(".canvas-flow");
    await page.route("**/validate", async (route) => {
      await expect(flow).toHaveAttribute("data-fitted", "early");
      await expect(page.locator(".react-flow__node").first()).toBeVisible();
      await route.continue();
    });
    const pid = await open(page, service, { problems: { size } }, textSize);
    await breakModel(service, pid);
    await show(page, "canvas", pid);
    await expect(divider(page, "problems list")).toBeVisible();
    const half = (await height(page.locator(".canvas-centre"))) / 2;
    expect(half).toBeLessThan((size * 16 * textSize) / 100);
    // The three blocks in a line are as wide as the canvas allows: 0.2 when no room was left. The
    // drawing grows with the text, so its zoom is counted with it.
    const view = await page.locator(".react-flow__viewport").getAttribute("style");
    const zoom = Number(/scale\(([\d.]+)\)/.exec(view ?? "")?.[1]);
    expect((zoom * textSize) / 100).toBeGreaterThan(0.8);
    if (textSize > 100) return; // The top bar takes another line with the errors' link.
    const outside = await flow.evaluate((canvas) => {
      const whole = canvas.getBoundingClientRect();
      return [...canvas.querySelectorAll(".react-flow__node")].filter((block) => {
        const box = block.getBoundingClientRect();
        return box.top < whole.top || box.bottom > whole.bottom;
      }).length;
    });
    expect(outside).toBe(0);
  });
}

test("panes that do not both fit narrow, and never leave the window", async ({ page, service }) => {
  const pid = await open(page, service, {
    palette: { size: 20, ...NAMES },
    "side-panel": { size: 30 },
  });
  await page.setViewportSize({ width: 1024, height: 700 });
  await show(page, "canvas", pid);
  const canvas = await width(page.locator(".canvas-flow"));
  await till(page).click();
  await expect(page.locator(".side-sheet")).toBeInViewport({ ratio: 1 });
  await expect(page.locator(".palette")).toBeInViewport({ ratio: 1 });
  expect(await width(page.locator(".canvas-flow"))).toBe(canvas);
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect.poll(() => width(page.locator(".side-pane"))).toBe(480);
});

test("below 64 rem the panes have their smallest sizes, and the names close once a type is chosen", async ({
  page,
  service,
}) => {
  const pid = await open(
    page,
    service,
    { palette: { size: 20, ...NAMES }, "side-panel": { size: 30 } },
    200,
  );
  await show(page, "canvas", pid);
  const filter = page.locator("#palette-filter");
  await expect(page.getByRole("separator")).toHaveCount(0);
  expect(await width(page.locator(".palette"))).toBe(352);
  const queue = page.getByRole("button", { name: "Queue", exact: true });
  await queue.click();
  await expect(filter).toBeHidden();
  // The type stays chosen, and the focus with it.
  await expect(queue).toHaveAttribute("aria-pressed", "true");
  await expect(queue).toBeFocused();
  await page.keyboard.press("Escape");
  await till(page).click();
  await expect(page.locator(".side-sheet").getByRole("textbox", { name: "Id" })).toHaveValue(
    "till",
  );
  await page.getByRole("button", { name: "Close the side panel" }).click();
  await expect(page.locator(".side-sheet")).toBeHidden();
  // In a wide window the user still has the names they asked for.
  expect((await stored(service)).palette).toEqual({ size: 20, ...NAMES });
  await page.setViewportSize({ width: 2100, height: 900 });
  await expect(filter).toBeVisible();
  // Hidden there and narrow again, one press shows them.
  await page.getByRole("button", { name: "Hide names" }).click();
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.getByRole("button", { name: "Show names" }).click();
  await expect(filter).toBeVisible();

  // Where the columns stack, a collapsed pane is one line across the screen.
  await show(page, "experiment", pid);
  await page.getByRole("button", { name: "Collapse the search pane" }).click();
  expect(await height(page.locator(".experiment-optimization"))).toBeLessThan(160);
});

test("the side panel opens with a selection and goes with it, whatever was stored", async ({
  page,
  service,
}) => {
  const pid = await open(page, service, { "side-panel": { collapsed: true } });
  await breakModel(service, pid);
  await show(page, "canvas", pid);
  const sheet = page.locator(".side-sheet");
  const id = page.getByRole("textbox", { name: "Id" });
  const tags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
  await expect(sheet).toBeHidden();
  expect((await new AxeBuilder({ page }).withTags(tags).analyze()).violations).toEqual([]);
  await till(page).click();
  await expect(id).toHaveValue("till");
  // Closed, it leaves nothing selected, and gives the focus back.
  await page.getByRole("button", { name: "Close the side panel" }).click();
  await expect(sheet).toBeHidden();
  await expect(till(page)).not.toHaveClass(/\bselected\b/);
  await expect(till(page)).toBeFocused();
  await page.keyboard.press("F2");
  await expect(id).toBeFocused();
  await page.locator(".react-flow__pane").click({ position: { x: 300, y: 30 } });
  await expect(sheet).toBeHidden();
  // A problem of the model's own parameter opens it on the parameter.
  await page
    .locator(".problems")
    .getByRole("button", { name: /^Error/ })
    .first()
    .click();
  await expect(sheet).toBeInViewport({ ratio: 1 });
});

test("an empty problems list is not drawn; with problems it resizes up to half", async ({
  page,
  service,
}) => {
  const pid = await open(page, service);
  await show(page, "canvas", pid);
  const problems = page.locator(".problems");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  expect(await height(problems)).toBeLessThanOrEqual(1);
  await expect(divider(page, "problems list")).toHaveCount(0);

  await breakModel(service, pid);
  await expect(divider(page, "problems list")).toBeVisible();
  expect(await height(problems)).toBe(160);
  await pull(page, divider(page, "problems list"), 0, -500);
  await page.mouse.up();
  const column = await height(page.locator(".canvas-centre"));
  expect(await height(problems)).toBeCloseTo(column / 2, 0);

  // Collapsed, it opens for the link beside Run that names its errors.
  await page.getByRole("button", { name: "Collapse the problems list" }).click();
  expect(await height(problems)).toBeLessThanOrEqual(48);
  await page.locator("#run-reason").click();
  await expect(problems.locator(".problem-row").first()).toBeVisible();
});

test("nothing in the palette is clipped, from its smallest to its largest", async ({
  page,
  service,
}) => {
  for (const size of [11, 13, 20]) {
    const pid = await open(page, service, { palette: { size, ...NAMES } });
    await show(page, "canvas", pid);
    await page.locator("#palette-order").selectOption("used");
    const clipped = await page.locator(".palette").evaluate((palette) => {
      const body = palette.querySelector(".pane-body") as HTMLElement;
      const right = body.getBoundingClientRect().left + body.clientWidth;
      const pen = document.createElement("canvas").getContext("2d") as CanvasRenderingContext2D;
      const short: string[] = [];
      for (const part of palette.querySelectorAll<HTMLElement>("input, label, button, h2, h3"))
        if (part.scrollWidth > part.clientWidth + 1 && !part.matches(".visually-hidden"))
          short.push(part.textContent ?? "");
        else if (body.contains(part) && part.getBoundingClientRect().right > right + 0.5)
          short.push(`${part.textContent} is past the edge`);
      // A list box cuts its text without saying so: every choice must fit beside the arrow.
      for (const list of palette.querySelectorAll<HTMLSelectElement>("select.palette-filter")) {
        const style = getComputedStyle(list);
        pen.font = style.font;
        const padding =
          Number.parseFloat(style.paddingLeft) + Number.parseFloat(style.paddingRight);
        for (const option of list.options)
          if (pen.measureText(option.text).width + padding + 20 > list.clientWidth)
            short.push(option.text);
      }
      return short;
    });
    expect(clipped, `at ${size} rem`).toEqual([]);
  }
});

test("Data's and Experiment's panes resize, and their middle column gives no table away", async ({
  page,
  service,
}) => {
  const pid = await open(page, service);
  await show(page, "data", pid);
  await page.locator("input.file-input").setInputFiles({
    name: "calls.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("call_id,queue_length,service_min\n1,4,2.5\n2,3,1.5\n3,6,2.25\n"),
  });
  await expect(page.getByRole("rowheader", { name: "service_min" })).toBeVisible();
  const table = page.locator(".data-main .table-wrap").first();
  const hidden = () => table.evaluate((wrap) => wrap.scrollWidth - wrap.clientWidth);
  expect(await hidden()).toBe(0);
  const fit = page.locator(".fit-panel");
  expect(await width(fit)).toBe(384);
  await expect(page.getByRole("button", { name: /fit pane$/ })).toHaveCount(0);
  await pull(page, divider(page, "fit pane"), 200);
  await page.mouse.up();
  expect(await width(fit)).toBe(320);
  await page.getByRole("combobox", { name: "Size of the fit pane" }).selectOption("Wide");
  // It is given the room there is: the middle column keeps 24 rem.
  await expect.poll(() => width(page.locator(".data-main"))).toBeCloseTo(384, 0);

  await show(page, "experiment", pid);
  const main = page.locator(".experiment-main");
  const before = await width(main);
  await page.getByRole("button", { name: "Collapse the search pane" }).click();
  await expect(page.getByRole("button", { name: "Add objective" })).toBeHidden();
  expect(await width(main)).toBeGreaterThan(before + 200);
  await expect
    .poll(() => stored(service))
    .toEqual({
      "data-fit": { size: 36 },
      "experiment-search": { collapsed: true },
    });
});
