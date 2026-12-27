/**
 * Spec 3 "Performance targets" (proposed): "Canvas stays responsive with 200 components: an
 * end-to-end test adds 200 components by API and selecting a block paints within 100 ms"
 * (AKS-121). Started by `tests/perf/test_interface.py`, which starts the service and passes
 * its address and token in `ITHAX_PERF_ORIGIN` and `ITHAX_PERF_TOKEN`, and reads what this
 * writes to `ITHAX_PERF_OUT`; not part of `npm run e2e`.
 *
 * The model is the one `models.ts` gives for `ITHAX_PERF_DOMAIN`, written by API with
 * `PUT .../model`: for `process` a source, 198 servers in a line and a sink (as spec 3's
 * validation target measures). The Canvas opens on it, "Fit the model in view" shows all that
 * the smallest zoom can, and the mouse moves onto it; then each of 12 drawn items, spread over those whose centre can be
 * pressed, is clicked in turn. One selection's time runs from the
 * `pointerdown` event's time stamp to the first frame painted after the block is drawn
 * selected and the side panel names it: the frame's `requestAnimationFrame` callback, then a
 * message posted from it, which the browser delivers after that frame has been painted.
 */
import { writeFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";
import { MODELS } from "./models";

const ORIGIN = process.env.ITHAX_PERF_ORIGIN ?? "";
const TOKEN = process.env.ITHAX_PERF_TOKEN ?? "";
const OUT = process.env.ITHAX_PERF_OUT ?? "";
const DOMAIN = process.env.ITHAX_PERF_DOMAIN ?? "process";
const SELECTIONS = 12;
/** The least number of items a fit draws: the stocks stand in one row, wider than a view (#817). */
const ENOUGH = 24;
const DRAGS = 6;
const EDGE = 80;

async function api(method: string, path: string, body?: unknown): Promise<unknown> {
  const response = await fetch(ORIGIN + path, {
    method,
    headers: { Authorization: `Bearer ${TOKEN}`, "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  expect(response.status, `${method} ${path}`).toBeLessThan(300);
  return response.json();
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? (sorted[middle] ?? 0)
    : ((sorted[middle - 1] ?? 0) + (sorted[middle] ?? 0)) / 2;
}

/** The items whose centre can be pressed: one at the edge of the view can have it under a pane's
 * divider (issue 714), or under the side panel (#1064). */
const pressable = (page: Page) =>
  page.locator(".react-flow__node").evaluateAll((elements) =>
    elements
      .filter((element) => {
        const { x, y, width, height } = element.getBoundingClientRect();
        return element.contains(document.elementFromPoint(x + width / 2, y + height / 2));
      })
      .map((element) => element.getAttribute("data-id") ?? "")
      // Where a flow leaves the model is drawn, and is no item to select.
      .filter((id) => !id.startsWith("cloud:")),
  );

/** Waits until nothing moves: neither the view, in two looks a glide's length apart, nor the side
 * panel, which slides in over the items. */
async function still(page: Page): Promise<void> {
  const view = () =>
    page.evaluate(() => {
      const panel = document.querySelector(".side-panel")?.getBoundingClientRect();
      const at = document.querySelector(".react-flow__viewport")?.getAttribute("style");
      return `${at} ${panel?.left} ${panel?.width}`;
    });
  let before: string | null = null;
  await expect
    .poll(
      async () => {
        const now = await view();
        const isStill = now === before;
        before = now;
        return isStill;
      },
      { intervals: [400] },
    )
    .toBe(true);
}

test("selecting an item on a 200-component canvas paints within 100 ms", async ({
  page,
  browser,
}) => {
  test.setTimeout(180_000);
  expect(
    ORIGIN && TOKEN && OUT,
    "ITHAX_PERF_ORIGIN, ITHAX_PERF_TOKEN and ITHAX_PERF_OUT",
  ).toBeTruthy();
  await api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const { id: pid } = (await api("POST", "/v1/projects", {
    name: "200 components",
    domain: DOMAIN,
  })) as { id: string };
  const model = MODELS[DOMAIN]?.();
  if (model === undefined) throw new Error(`no 200-component model of the domain ${DOMAIN}`);
  await api("PUT", `/v1/projects/${pid}/model`, model);

  const opening = Date.now();
  await page.goto(`${ORIGIN}/v1/ui/#token=${TOKEN}`);
  await expect(page.getByRole("heading", { name: "What would you like to do?" })).toBeVisible();
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/canvas/${pid}`);
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems", {
    timeout: 60_000,
  });
  const nodes = page.locator(".react-flow__node");
  await expect(nodes.first()).toBeVisible();
  const openMs = Date.now() - opening;
  // The Canvas opens where its text can be read (#1064), on a few items of a large model. All of
  // them are drawn for the measurement, as many as a fit can hold.
  const flow = page.locator(".canvas-flow");
  await expect(flow).toHaveAttribute("data-fitted", "true");
  // With the button: a key says that the page is not moved by a pointer (`src/theme/motion.ts`), and
  // the first click would then pay for restyling all of it.
  await page.getByRole("button", { name: "Fit the model in view" }).click();
  await expect.poll(async () => (await pressable(page)).length).toBeGreaterThanOrEqual(ENOUGH);
  await still(page);
  const drawn = await pressable(page);

  await page.evaluate(() => {
    const state = window as unknown as { pressed: number };
    document.addEventListener(
      "pointerdown",
      (event) => {
        state.pressed = event.timeStamp;
      },
      true,
    );
  });
  // A hand moves the mouse onto the canvas before it presses. The first move lets the page
  // move (`src/theme/motion.ts`), which restyles all of it: in frames of its own, as here.
  const canvas = await page.locator(".react-flow__pane").boundingBox();
  expect(canvas).not.toBeNull();
  if (canvas === null) return;
  await page.mouse.move(canvas.x + canvas.width / 2, canvas.y + 5);
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  );
  const times: number[] = [];
  const chosen: string[] = [];
  for (let index = 0; index < SELECTIONS; index++) {
    // Asked again each time: the side panel, open from the first on, lies over some of them.
    await still(page);
    const left = (await pressable(page)).filter((id) => !chosen.includes(id));
    const id = left[Math.floor((index * left.length) / SELECTIONS)] ?? "";
    expect(id, "an item that can be pressed").not.toBe("");
    chosen.push(id);
    await page.evaluate((target) => {
      const state = window as unknown as { pressed: number; painted: Promise<number> };
      state.painted = new Promise((resolve) => {
        const shown = () => {
          const node = document.querySelector(`.react-flow__node[data-id="${target}"]`);
          const heading = document.getElementById("block-heading");
          // A state's id holds its population's: `state:<population>:<name>`.
          const name = target.split(":").at(-1);
          return (
            node?.classList.contains("selected") === true &&
            heading?.textContent?.startsWith(`${name} `) === true
          );
        };
        const observer = new MutationObserver(() => {
          if (!shown()) return;
          observer.disconnect();
          requestAnimationFrame(() => {
            const channel = new MessageChannel();
            channel.port1.onmessage = () => resolve(performance.now() - state.pressed);
            channel.port2.postMessage(0);
          });
        });
        observer.observe(document.body, {
          subtree: true,
          childList: true,
          attributes: true,
          characterData: true,
        });
      });
    }, id);
    const box = await page.locator(`.react-flow__node[data-id="${id}"]`).boundingBox();
    expect(box, id).not.toBeNull();
    if (box === null) return;
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    times.push(
      await page.evaluate(() => (window as unknown as { painted: Promise<number> }).painted),
    );
    await expect(page.locator("#block-heading")).toContainText(id.split(":").at(-1) ?? id);
  }

  // A drag is one edit, sent when the item is let go (issue 590): from there to "Saved".
  const saves: number[] = [];
  // Not a transition's bar, which stands between its states and has no place of its own, nor an
  // item near the canvas's edge, where a drag moves the view and other items out of it.
  const movable = await page.locator(".react-flow__node.draggable").evaluateAll(
    (elements, [top, bottom]) =>
      elements
        .filter((element) => {
          const { x, y, width, height } = element.getBoundingClientRect();
          const at = document.elementFromPoint(x + width / 2, y + height / 2);
          return y > (top ?? 0) && y + height < (bottom ?? 0) && element.contains(at);
        })
        .map((element) => element.getAttribute("data-id") ?? ""),
    [canvas.y + EDGE, canvas.y + canvas.height - EDGE],
  );
  for (let index = 0; index < DRAGS; index++) {
    // A drag can move the view, and an item with it.
    await still(page);
    const id = movable[Math.floor((index * movable.length) / DRAGS)] ?? "";
    const box = await page.locator(`.react-flow__node[data-id="${id}"]`).boundingBox();
    if (box === null) continue;
    const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + 2, y);
    await page.mouse.move(x + 24, y + 16, { steps: 4 });
    const answered = page.waitForResponse((response) => response.url().endsWith("/model/edits"));
    await page.evaluate(() => {
      const state = window as unknown as { saved: Promise<number>; released: number };
      state.saved = new Promise((resolve) => {
        document.addEventListener("pointerup", (event) => (state.released = event.timeStamp), {
          capture: true,
          once: true,
        });
        let saving = false;
        const watch = new MutationObserver(() => {
          const text = document.querySelector(".save-state")?.textContent ?? "";
          if (text.startsWith("Saving")) saving = true;
          else if (saving && text.startsWith("Saved")) {
            watch.disconnect();
            resolve(performance.now() - state.released);
          }
        });
        watch.observe(document.body, { subtree: true, childList: true, characterData: true });
      });
    });
    await page.mouse.up();
    await answered;
    saves.push(await page.evaluate(() => (window as unknown as { saved: Promise<number> }).saved));
  }

  expect(saves.length).toBe(DRAGS);

  const result = {
    drag_to_saved_ms: saves.map((time) => Math.round(time * 10) / 10),
    drag_to_saved_median_ms: Math.round(median(saves) * 10) / 10,
    domain: DOMAIN,
    components: (model.components as unknown[]).length,
    drawn: drawn.length,
    open_ms: openMs,
    selected: chosen,
    selection_ms: times.map((time) => Math.round(time * 10) / 10),
    max_ms: Math.round(Math.max(...times) * 10) / 10,
    median_ms: Math.round(median(times) * 10) / 10,
    first_ms: Math.round((times[0] ?? 0) * 10) / 10,
    browser: `${browser.browserType().name()} ${browser.version()}`,
    viewport: page.viewportSize(),
  };
  writeFileSync(OUT, JSON.stringify(result, null, 2));
  expect(Math.max(...times)).toBeLessThan(100);
});
