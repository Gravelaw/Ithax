/**
 * Every template drawn as a graph opens as a clear picture (issue 817): in the view the canvas
 * opens with, no line crosses an item and no line's words cover one. "Tidy" is one undo step.
 */
import type { Page } from "@playwright/test";
import type { Template } from "../src/api/types";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const GRAPHS = ["process", "system_dynamics", "agent"];

async function open(page: Page, service: Service, body: object, name: string): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name, ...body });
  expect(made.status).toBe(200);
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText(name).click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".react-flow__edge").first()).toBeAttached();
  return (made.body as { id: string }).id;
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

test("no line or word is in the way of an item when a template opens", async ({
  page,
  service,
}) => {
  const { body } = await service.api("GET", "/v1/templates");
  const graphs = (body as Template[]).filter(({ domain }) => GRAPHS.includes(domain ?? "process"));
  expect(graphs.length).toBeGreaterThanOrEqual(9);
  const found: Record<string, string[]> = {};
  for (const { id } of graphs) {
    await open(page, service, { template: id }, id);
    found[id] = await inTheWay(page);
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${id}.png` });
  }
  expect(found).toEqual(Object.fromEntries(graphs.map(({ id }) => [id, []])));
});
