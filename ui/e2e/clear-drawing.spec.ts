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
      const others = items.filter(
        ({ box }) => !inside(point(0), box, 12) && !inside(point(1), box, 12),
      );
      const name = line.closest(".react-flow__edge")?.getAttribute("data-id") ?? "a line";
      for (let step = 0; step <= 400; step += 1) {
        for (const { id, box } of others) {
          if (inside(point(step / 400), box, -EDGE)) found.add(`${name} crosses ${id}`);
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
