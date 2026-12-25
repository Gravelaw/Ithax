/**
 * A block carried from the palette (#715; canvas-interactions.md "Adding a block"): the canvas
 * shows where it will land, it lands there, and on a connection it joins the line, in one undo
 * step. The rows "Palette drag" and "Block dropped" of the choreography table are held here too.
 */
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { block, settled } from "./palette";
import type { Service } from "./service";

async function open(
  page: Page,
  service: Service,
  motion: string,
  { template = "coffee_shop", places = {} as Record<string, [number, number]> } = {},
): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true, motion } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  await put(service, pid, places);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/canvas/${id}`;
  }, pid);
  await expect(page.locator(".canvas-flow")).toHaveAttribute("data-fitted", "true");
  await settled(page);
  return pid;
}

/** Puts blocks at `places`, as another program does. */
async function put(
  service: Service,
  pid: string,
  places: Record<string, [number, number]>,
): Promise<void> {
  const edits = Object.entries(places).map(([id, [x, y]]) => ({
    edit: "set_ui",
    id,
    ui: { x, y },
  }));
  if (edits.length === 0) return;
  const path = `/v1/projects/${pid}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const answer = await service.api("POST", `${path}/edits`, { edits, base_revision: revision });
  expect(answer.status).toBe(200);
}

/** The middle of a connection's line on the screen, and how many screen pixels a unit takes. */
const halfway = (page: Page, line: string) =>
  page
    .locator(`[aria-label="Connection from ${line}"] .react-flow__edge-path`)
    .evaluate((path: SVGPathElement) => {
      const toScreen = path.getScreenCTM();
      if (toScreen === null) throw new Error("the line is not drawn");
      const { x, y } = path.getPointAtLength(path.getTotalLength() / 2).matrixTransform(toScreen);
      return { x, y, zoom: toScreen.a };
    });

/** Two frames: a change is drawn in the first and the place looked for again in the second. */
const redrawn = (page: Page) =>
  page.evaluate(
    () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))),
  );

async function middle(at: Locator): Promise<{ x: number; y: number }> {
  const box = await at.boundingBox();
  if (box === null) throw new Error("nothing is drawn there");
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** Presses `type` in the palette and carries it to (x, y), without letting go. */
async function carry(page: Page, type: string, x: number, y: number): Promise<Locator> {
  const item = page.getByRole("button", { name: type, exact: true });
  const from = await middle(item);
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(x, y, { steps: 4 });
  return item;
}

/** Where each block is in the model's own pixels, whatever the view. */
const places = (page: Page): Promise<Record<string, string>> =>
  page
    .locator(".react-flow__node")
    .evaluateAll((blocks) =>
      Object.fromEntries(
        blocks.map((each) => [
          each.getAttribute("data-id") ?? "",
          (each as HTMLElement).style.transform,
        ]),
      ),
    );

/** The pairs of blocks, the one being carried among them, that lie over each other. */
const overlaps = (page: Page): Promise<string[]> =>
  page.locator(".block").evaluateAll((blocks) => {
    const boxes = blocks.map((each) => each.getBoundingClientRect());
    return boxes.flatMap((a, at) =>
      boxes
        .slice(at + 1)
        .filter((b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)
        .map((b) => `${a.left},${a.top} over ${b.left},${b.top}`),
    );
  });

const ends = (service: Service, pid: string) => async () =>
  (
    (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: { connections: { from: string; to: string }[] };
    }
  ).model.connections
    .map(({ from, to }) => `${from} ${to}`)
    .sort();

test("a carried block lands where it was shown", async ({ page, service }) => {
  await open(page, service, "off");
  const canvas = page.locator(".canvas-flow");
  const box = await canvas.boundingBox();
  if (box === null) throw new Error("no canvas");
  const landing = page.locator(".block-landing");
  // Beside the pointer until it is over the canvas.
  await carry(page, "Sink", box.x + 60, box.y - 20);
  await expect(page.locator(".palette-ghost")).toBeVisible();
  await expect(landing).toHaveCount(0);
  await page.mouse.move(box.x + 160, box.y + 120, { steps: 3 });
  await expect(landing).toBeVisible();
  const shown = await landing.boundingBox();
  await page.mouse.up();
  await expect(landing).toHaveCount(0);
  await expect(block(page, "sink_1")).toBeVisible();
  const landed = await block(page, "sink_1").boundingBox();
  for (const key of ["x", "y", "width", "height"] as const) {
    expect(Math.abs((landed?.[key] ?? 0) - (shown?.[key] ?? 0)), key).toBeLessThan(1);
  }
  await settled(page);

  // Escape puts it back, and so does letting go over the palette or a control of the canvas.
  await carry(page, "Sink", box.x + 160, box.y + 300);
  await page.keyboard.press("Escape");
  await expect(landing).toHaveCount(0);
  await page.mouse.up();
  const zoom = await middle(page.locator(".zoom-controls"));
  await carry(page, "Sink", zoom.x, zoom.y);
  await expect(landing).toHaveCount(0);
  await page.mouse.up();
  await expect(page.locator(".palette-ghost")).toHaveCount(0);
  await expect(block(page, "sink_2")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Sink", exact: true })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
});

test("a block joins a line within 8 px of it on the screen, at any zoom", async ({
  page,
  service,
}) => {
  await open(page, service, "off");
  const landing = page.locator(".block-landing");
  const drawn = () => halfway(page, "arrivals.out to till.in");
  const zooms: number[] = [];
  for (const clicks of [0, 1, 2]) {
    const wanted = (zooms.at(-1) ?? 0) * 1.1;
    for (let click = 0; click < clicks; click += 1) {
      await page.getByRole("button", { name: "Zoom in" }).click();
    }
    await expect.poll(async () => (await drawn()).zoom).toBeGreaterThan(wanted);
    const { x, y, zoom } = await drawn();
    zooms.push(zoom);
    await carry(page, "Queue", x, y);
    for (const [by, joins] of [
      [0, true],
      [7, true],
      [9, false],
      [16, false],
      [-7, true],
      [-9, false],
    ] as const) {
      await page.mouse.move(x, y + by);
      await expect(landing, `${by} px away at zoom ${zoom}`).toHaveText(
        joins ? "QueueJoins this line" : "Queue",
      );
    }
    await page.keyboard.press("Escape");
    await page.mouse.up();
  }
});

test("a block let go on a line joins it, in one undo step", async ({ page, service }) => {
  const pid = await open(page, service, "full");
  const now = ends(service, pid);
  const before = await now();
  const placed = await places(page);
  const line = page.locator('[aria-label="Connection from arrivals.out to till.in"]');
  const at = await middle(line);
  const item = await carry(page, "Queue", at.x, at.y);
  await expect(page.locator(".block-landing")).toContainText("Joins this line");
  // The gap is too short for it, so the blocks after it are drawn where they will make room.
  await expect.poll(() => overlaps(page)).toEqual([]);
  const place = await places(page);
  await expect(line).toHaveClass(/joined/);
  await expect(item).toHaveClass(/carried/);
  await expect(item.locator("span").last()).toHaveCSS("opacity", "0.5");
  await page.evaluate(() => {
    const record: string[] = [];
    (window as unknown as { moves: string[] }).moves = record;
    window.addEventListener(
      "transitionrun",
      (event) => {
        const target = event.target as Element;
        if (target.classList.contains("block")) record.push(event.propertyName);
      },
      { capture: true },
    );
  });
  await page.mouse.up();
  await expect(block(page, "queue_1")).toBeVisible();
  await expect(page.getByText("queue_1 now sits between arrivals.out and till.in.")).toBeVisible();
  await settled(page);
  expect(await overlaps(page)).toEqual([]);
  // The last block was out of view until then, and so not drawn.
  expect(await places(page)).toMatchObject(place);
  expect(await now()).toEqual(
    [
      ...before.filter((each) => each !== "arrivals.out till.in"),
      "arrivals.out queue_1.in",
      "queue_1.out till.in",
    ].sort(),
  );
  // The block settled where it landed, and the line starts at its port, not where the port was
  // while the block still grew.
  const moves = await page.evaluate(() => (window as unknown as { moves: string[] }).moves);
  expect([...new Set(moves)].sort()).toEqual(["opacity", "scale"]);
  const gap = (id: string, line: string) => async () => {
    // From the block's edge: the thicker outline of its error moves the port itself by 1 px.
    const box = await block(page, id).boundingBox();
    const start = await page
      .locator(`[aria-label="Connection from ${line}"] .react-flow__edge-path`)
      .evaluate((path: SVGPathElement) => {
        const { x } = path.getPointAtLength(0).matrixTransform(path.getScreenCTM() ?? undefined);
        return x;
      });
    return start - (box === null ? 0 : box.x + box.width);
  };
  // Against another line of the same view, which is fitted again round the longer row.
  const usual = gap("till", "till.out to exit.in");
  const joined = gap("queue_1", "queue_1.out to till.in");
  await expect.poll(async () => (await joined()) - (await usual())).toBeCloseTo(0, 0);
  await expect(block(page, "exit")).toBeInViewport({ ratio: 1 });

  await page.getByRole("button", { name: "Undo: add queue_1" }).click();
  await settled(page);
  await expect(block(page, "queue_1")).toHaveCount(0);
  expect(await now()).toEqual(before);
  await expect.poll(() => places(page)).toEqual(placed);
});

for (const { name, line, made, ...where } of [
  {
    name: "back to the next row",
    template: "clinic_patient_flow",
    line: ["exam_rooms.out", "home.in"],
    made: "queue_1",
  },
  {
    name: "down to a block beside it",
    places: { arrivals: [40, 40], till: [264, 112], exit: [488, 112] } as Record<
      string,
      [number, number]
    >,
    line: ["arrivals.out", "till.in"],
    made: "queue_1",
  },
]) {
  test(`a block joins a bent line under an unsteady hand: ${name}`, async ({ page, service }) => {
    const pid = await open(page, service, "off", where);
    const { x, y } = await halfway(page, line.join(" to "));
    await carry(page, "Queue", x, y);
    const landing = page.locator(".block-landing");
    for (const by of [0, 1, 0, -1, 0, 1]) {
      await page.mouse.move(x + by, y + by);
      await redrawn(page);
      expect(await landing.textContent()).toBe("QueueJoins this line");
    }
    const shown = await landing.evaluate((each: HTMLElement) => [each.style.left, each.style.top]);
    const others = await places(page);
    await page.mouse.up();
    await expect(block(page, made)).toBeVisible();
    await settled(page);
    expect(await ends(service, pid)()).toEqual(
      expect.arrayContaining([`${line[0]} ${made}.in`, `${made}.out ${line[1]}`]),
    );
    const now = await places(page);
    expect(now).toMatchObject(others);
    expect(now[made]).toBe(`translate(${shown.join(", ")})`);
  });
}

test("a block leaves a line that another program moves away", async ({ page, service }) => {
  const pid = await open(page, service, "off", {
    places: { arrivals: [40, 40], till: [520, 40], exit: [744, 40] },
  });
  // A view that is not fitted again when the blocks move.
  await page.getByRole("button", { name: "Zoom out" }).click();
  const { x, y } = await halfway(page, "arrivals.out to till.in");
  await carry(page, "Queue", x, y);
  const landing = page.locator(".block-landing");
  await expect(landing).toHaveText("QueueJoins this line");
  await put(service, pid, { arrivals: [40, 240], till: [520, 240] });
  await expect(landing).toHaveText("Queue");
  // The line is found where it now is.
  await page.mouse.move(x, (await halfway(page, "arrivals.out to till.in")).y);
  await expect(landing).toHaveText("QueueJoins this line");
  await page.keyboard.press("Escape");
  await page.mouse.up();
});

test("a view the user changes while a block is being added stays", async ({ page, service }) => {
  await open(page, service, "off");
  let answer = () => {};
  const answered = new Promise<void>((done) => {
    answer = done;
  });
  await page.route("**/model/edits", async (route) => {
    await answered;
    await route.continue();
  });
  const view = () => page.locator(".react-flow__viewport").getAttribute("style");
  const fitted = await view();
  const { x, y } = await halfway(page, "arrivals.out to till.in");
  await carry(page, "Queue", x, y);
  const asked = page.waitForRequest("**/model/edits");
  await page.mouse.up();
  await asked;
  await page.mouse.wheel(0, 240);
  await expect.poll(view).not.toBe(fitted);
  await redrawn(page);
  const chosen = await view();
  answer();
  await expect(block(page, "queue_1")).toBeFocused();
  await settled(page);
  await redrawn(page);
  await redrawn(page);
  expect(await view()).toBe(chosen);
});
