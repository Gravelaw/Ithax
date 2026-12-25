/**
 * Every template drawn as a graph opens as a clear picture (issue 817): in the view the canvas
 * opens with, no line crosses an item and no line's words cover one. So does the same model with
 * its places left out, which the layout draws. "Tidy" is one undo step.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { REPOSITORY_ROOT, type Service } from "./service";

interface Written {
  domain: string;
  components: { id: string; ui?: Record<string, unknown>; [key: string]: unknown }[];
  connections?: unknown[];
  [key: string]: unknown;
}

/** The templates drawn as a graph, by name. A plan is a table and has no places. */
const TEMPLATES = join(REPOSITORY_ROOT, "templates");
const GRAPHS = readdirSync(TEMPLATES)
  .map((name): [string, Written] => [
    name,
    JSON.parse(readFileSync(join(TEMPLATES, name, "model.json"), "utf8")),
  ])
  .filter(([, { domain }]) => domain !== "optimization");

const withoutPlaces = (model: Written): Written => ({
  ...model,
  components: model.components.map(({ ui: _, ...part }) => part),
});

/** Makes a project of `model` and opens its Canvas, every line drawn. */
async function open(page: Page, service: Service, name: string, model: Written): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name, domain: model.domain });
  const { id } = made.body as { id: string };
  const put = await service.api("PUT", `/v1/projects/${id}/model`, model);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await page.goto(service.url);
  await page.getByRole("heading", { name: "Projects" }).waitFor();
  await page.evaluate((pid) => {
    window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
  }, id);
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator("[data-fitted=true]")).toBeVisible();
  await expect
    .poll(() => page.locator(".react-flow__edge path").count())
    .toBeGreaterThanOrEqual(Math.max(1, model.connections?.length ?? 0));
  return id;
}

/** What is in the way on the screen: an item under a line that neither starts nor ends at it, or
 * under a line's words. An item that holds others, as a population does, is no obstacle. */
function inTheWay(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const EDGE = 3; // a line that only touches an item's border does not cross it
    const WITHIN = 8;
    const inside = ({ x, y }: DOMPoint, box: DOMRect, room: number) =>
      x > box.left - room && x < box.right + room && y > box.top - room && y < box.bottom + room;
    const items = [...document.querySelectorAll<HTMLElement>(".react-flow__node")]
      .filter((item) => !item.classList.contains("react-flow__node-population"))
      .map((item) => ({ id: item.dataset.id ?? "", box: item.getBoundingClientRect() }));
    const found = new Set<string>();
    for (const line of document.querySelectorAll<SVGPathElement>(".react-flow__edges path")) {
      const matrix = line.getScreenCTM();
      const length = line.getTotalLength();
      if (matrix === null || length === 0) continue;
      const point = (share: number) => {
        const at = line.getPointAtLength(length * share);
        return new DOMPoint(at.x, at.y).matrixTransform(matrix);
      };
      // It may touch the block it starts or ends at, and not run through it: a pipe alone goes
      // on to its valve, inside the item.
      const isPipe = line.closest(".react-flow__edge-pipe") !== null;
      const isEnd = (box: DOMRect) => inside(point(0), box, 12) || inside(point(1), box, 12);
      const others = items.flatMap((item) => {
        const isOwn = isEnd(item.box);
        return isPipe && isOwn ? [] : [{ ...item, room: isOwn ? -WITHIN : -EDGE }];
      });
      const name = line.closest(".react-flow__edge")?.getAttribute("data-id") ?? "a line";
      for (let step = 0; step <= 400; step += 1) {
        for (const { id, box, room } of others) {
          if (inside(point(step / 400), box, room)) found.add(`${name} crosses ${id}`);
        }
      }
    }
    for (const words of document.querySelectorAll(".react-flow__edgelabel-renderer > *")) {
      const text = words.getBoundingClientRect();
      for (const { id, box } of items) {
        const across = Math.min(text.right, box.right) - Math.max(text.left, box.left);
        const down = Math.min(text.bottom, box.bottom) - Math.max(text.top, box.top);
        if (across > EDGE && down > EDGE) found.add(`"${words.textContent}" covers ${id}`);
      }
    }
    return [...found];
  });
}

for (const [kept, change] of [
  ["with its places", (model: Written) => model],
  ["without places", withoutPlaces],
] as const) {
  test(`no line or word is in the way of an item when a template opens ${kept}`, async ({
    page,
    service,
  }) => {
    expect(GRAPHS.length).toBeGreaterThanOrEqual(9);
    const found: Record<string, string[]> = {};
    for (const [name, model] of GRAPHS) {
      await open(page, service, name, change(model));
      found[name] = await inTheWay(page);
      const folder = process.env.SHOTS;
      if (folder) await page.screenshot({ path: join(folder, `${name} ${kept}.png`) });
    }
    expect(found).toEqual(Object.fromEntries(GRAPHS.map(([name]) => [name, []])));
  });
}

/** A process model without places: `lines` joins its blocks, `rest` serves them. */
function drawn(lines: string[], rest: Record<string, object> = {}): Written {
  const clinic = GRAPHS.find(([name]) => name === "clinic_patient_flow")?.[1] as Written;
  const ends = lines.map((line) => line.split(">") as [string, string]);
  const ids = [...new Set(ends.flat())];
  const routes = (id: string) => ends.filter(([from]) => from === id).map(([, to]) => to);
  const component = (id: string) => {
    if (id === "in")
      return {
        id,
        type: "source",
        params: { interarrival: { dist: "exponential", mean: "5 min" } },
      };
    if (id === "out" || id === "scrap") return { id, type: "sink", params: {} };
    const ways = routes(id);
    if (ways.length > 1) {
      const names = ways.map((to) => `to_${to}`);
      const weights = Object.fromEntries(names.map((name) => [name, 1]));
      return { id, type: "branch", params: { routes: names, rule: "probability", weights } };
    }
    const params = { capacity: 1, service: { dist: "constant", value: "1 min" } };
    return { id, type: "server", params: { ...params, ...rest[id] } };
  };
  return {
    ...clinic,
    components: [
      ...ids.map(component),
      ...("pool" in rest ? [{ id: "staff", type: "resource_pool", params: { capacity: 2 } }] : []),
    ],
    connections: ends.map(([from, to]) => ({
      from: `${from}.${routes(from).length > 1 ? `to_${to}` : "out"}`,
      to: `${to}.in`,
    })),
  };
}
const STAFF = { pool: "staff" };
const SHAPES: Record<string, Written> = {
  "a loop back": drawn(["in>cut", "cut>weld", "weld>check", "check>out", "check>cut"]),
  "a loop back over four": drawn([
    ...["in>a", "a>b", "b>c", "c>d", "d>check", "check>out", "check>a"],
  ]),
  "two loops back": drawn([
    ...["in>a", "a>b", "b>test", "test>c", "test>a", "c>check", "check>out", "check>a"],
  ]),
  "a loop back to the block before a tall branch": drawn([
    ...["in>a", "a>b", "b>check", "check>out", "check>scrap", "check>b", "check>a"],
  ]),
  "a way past one of three": drawn(["in>sort", "sort>scrap", "sort>x", "sort>out", "x>out"]),
  "a pool on both sides of a tall branch": drawn(
    [
      ...["in>first", "first>r1", "first>sort", "first>r2", "r1>out", "r2>out"],
      ...["sort>out", "sort>scrap", "sort>a", "sort>b", "sort>c", "sort>d"],
      ...["a>out", "b>out", "c>out", "d>out"],
    ],
    { pool: {}, r1: STAFF, r2: STAFF },
  ),
  "a pool for three side by side": drawn(
    ["in>sort", "sort>r1", "sort>r2", "sort>r3", "r1>out", "r2>out", "r3>out"],
    { pool: {}, r1: STAFF, r2: STAFF, r3: STAFF },
  ),
  "a pool for five side by side": drawn(
    [1, 2, 3, 4, 5].flatMap((n) => [`sort>r${n}`, `r${n}>out`]).concat("in>sort"),
    { pool: {}, r1: STAFF, r2: STAFF, r3: STAFF, r4: STAFF, r5: STAFF },
  ),
  "a way to scrap after each step": drawn([
    ...["in>a", "a>qa", "qa>b", "qa>scrap", "b>qb", "qb>c", "qb>scrap", "c>qc", "qc>out"],
    "qc>scrap",
  ]),
};

test("no line or word is in the way of an item with loops, shared pools and scrap", async ({
  page,
  service,
}) => {
  const found: Record<string, string[]> = {};
  for (const [name, model] of Object.entries(SHAPES)) {
    await open(page, service, name, model);
    found[name] = await inTheWay(page);
    const folder = process.env.SHOTS;
    if (folder) await page.screenshot({ path: join(folder, `${name}.png`) });
  }
  expect(found).toEqual(Object.fromEntries(Object.keys(SHAPES).map((name) => [name, []])));
});

test("the check sees a block on a line and words on a block, and Tidy clears them in one step", async ({
  page,
  service,
}) => {
  const clinic = GRAPHS.find(([name]) => name === "clinic_patient_flow")?.[1] as Written;
  const at = new Map<string, Record<string, unknown>>([
    ["reception", { x: 280, y: 280 }],
    ["nurses", { x: 40, y: 280 }],
  ]);
  const model = {
    ...clinic,
    components: clinic.components.map((part) => ({ ...part, ui: at.get(part.id) ?? part.ui })),
  };
  const id = await open(page, service, "Crossed", model);
  const places = async () => {
    const { body } = await service.api("GET", `/v1/projects/${id}/model`);
    return (body as { model: Written }).model.components.map(({ ui }) => ui);
  };
  const before = await places();
  const found = await inTheWay(page);
  expect(found.some((line) => line.includes(" crosses "))).toBe(true);
  expect(found.some((line) => line.includes(" covers "))).toBe(true);

  await page.getByRole("button", { name: "Tidy the drawing", exact: true }).click();
  await expect(page.getByText("Tidied the drawing. Undo (Ctrl+Z).")).toBeVisible();
  await expect.poll(() => inTheWay(page)).toEqual([]);
  expect(await places()).not.toEqual(before);

  await page.getByRole("button", { name: "Undo: tidy the drawing" }).click();
  await expect.poll(places).toEqual(before);
  await page.getByRole("button", { name: "Redo: tidy the drawing" }).click();
  await expect.poll(places).not.toEqual(before);
  await page.getByRole("button", { name: "Tidy the drawing", exact: true }).click();
  await expect(page.getByText("The drawing is already tidy.")).toBeVisible();
});
