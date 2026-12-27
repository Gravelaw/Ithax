/**
 * "Do I need a second oven?" (journey 19, issue 1035): one oven under a shift, and a second one
 * tried from the oven's own capacity. The option raises the shift with it, so it bakes twice as
 * much, and the user is told before and after it is added.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** Dough every minute, baked by ten in 24 min, from 6:00 to 14:00: 20 loads a day from one oven. */
const BAKERY = {
  format_version: "0.23",
  meta: { name: "Bakery" },
  domain: "process",
  components: [
    {
      id: "dough",
      type: "source",
      params: { interarrival: { dist: "constant", value: "1 min" } },
      ui: { x: 0, y: 0 },
    },
    { id: "trays", type: "batch", params: { size: 10 }, ui: { x: 240, y: 0 } },
    {
      id: "oven",
      type: "server",
      params: { capacity: 1, service: { dist: "constant", value: "24 min" } },
      ui: { x: 480, y: 0 },
    },
    { id: "shop", type: "sink", params: {}, ui: { x: 720, y: 0 } },
    {
      id: "bakers",
      type: "schedule",
      params: { target: "oven", shifts: [{ start: "6 h", end: "14 h", capacity: 1 }] },
      ui: { x: 480, y: 200 },
    },
  ],
  connections: [
    { from: "dough.out", to: "trays.in" },
    { from: "trays.out", to: "oven.in" },
    { from: "oven.out", to: "shop.in" },
  ],
  experiments: [{ id: "base", length: "5 d", replications: 2, seed: 1 }],
  run: { target: "local", fidelity: "standard" },
};

test("a second oven under a shift is one step, and bakes twice as much", async ({
  page,
  service,
}) => {
  test.slow();
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, motion: "off" },
  });
  const made = await service.api("POST", "/v1/projects", { name: "Bakery" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  const path = `/v1/projects/${pid}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const put = await service.api("PUT", `${path}?base_revision=${revision}`, BAKERY);
  expect(put.status).toBe(200);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/canvas/${id}`;
  }, pid);

  await page.locator('.react-flow__node[data-id="oven"]').click();
  await page.getByRole("button", { name: "Try a change to Capacity" }).click();
  const form = page.getByRole("form", { name: "Try a change to Capacity" });
  await form.getByRole("textbox", { name: "What value do you want to try?" }).fill("2");
  await expect(form.getByRole("status")).toHaveText(
    "The option raises capacity of shift 1 of bakers to 2 too: the units at work are the smaller of the two.",
  );
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await form.getByRole("textbox", { name: "Name for the option" }).fill("Two ovens");
  await form.getByRole("button", { name: "Add the option" }).click();
  await expect(page.getByText(/which raises capacity of shift 1 of bakers too\./)).toBeVisible();
  await expect(page.locator(".save-state")).toHaveText("Saved");

  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  const table = page.getByRole("table", { name: /^The average of each measure/ });
  await expect(
    table.getByRole("row", {
      name: /^shop: items finished, a batch or assembly as one 100 .* 200 /,
    }),
  ).toBeVisible();
  await expect(page.locator(".headline-card")).toContainText("from 20 per day to 40 per day");
});
