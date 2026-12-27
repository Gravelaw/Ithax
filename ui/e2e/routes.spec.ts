/** A day of deliveries on Results, against a real service (issue 627): the plot and its tables. */
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
/** Two places on each side of the yard: the vans carry two each, so each takes one side. */
const SHOPS = { west_a: [-8, 1], west_b: [-9, 4], east_a: [8, 1], east_b: [9, 4] } as const;

test("a routing model's plan is drawn, and its tables say the same", async ({
  page,
  service,
}, info) => {
  const made = await service.api("POST", "/v1/projects", { name: "Round", domain: "routing" });
  const { id } = made.body as { id: string };
  const model = {
    ...{ format_version: "0.23", meta: { name: "Round" }, domain: "routing", parameters: {} },
    components: [
      { id: "yard", type: "depot", params: { x: 0, y: 0 } },
      ...Object.entries(SHOPS).map(([name, [x, y]]) => ({
        ...{ id: name, type: "stop" },
        params: { x, y, demand: 1, service: "5 min", earliest: "8 h" },
      })),
      {
        ...{ id: "van", type: "vehicle" },
        params: { start: "yard", count: 3, capacity: 2, speed: "40 1/h" },
      },
    ],
  };
  expect((await service.api("PUT", `/v1/projects/${id}/model`, model)).status).toBe(200);
  const started = await service.api("POST", `/v1/projects/${id}/runs`, {});
  const { run_id } = started.body as { run_id: string };
  await expect
    .poll(async () => (await service.api("GET", `/v1/runs/${run_id}`)).body, { timeout: 60_000 })
    .toMatchObject({ state: "done" });
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/results/${id}/${run_id}`);

  await expect(page.getByText(/^The best plan found visits 4 stops in 2 routes/)).toBeVisible();
  const map = page.getByRole("img", { name: /^Each route as a line/ });
  await map.scrollIntoViewIfNeeded();
  await expect(map.getByText("yard", { exact: true })).toBeVisible();
  for (const name of Object.keys(SHOPS)) {
    await expect(map.getByText(name, { exact: true })).toBeVisible();
  }
  // The plot is to scale: 16 across at y 1 are as long as 16 up would be.
  const at = async (name: string) => {
    const box = await map.getByText(name, { exact: true }).boundingBox();
    if (box === null) throw new Error(`${name} is not drawn`);
    return { left: box.x, y: box.y + box.height / 2 };
  };
  // Each name stands 13 px right of its stop.
  const [near, far, across] = [await at("east_a"), await at("east_b"), await at("west_a")];
  const unit = (near.left - across.left) / 16;
  expect((near.y - far.y) / 3 / unit).toBeCloseTo(1, 1);

  const routes = page.getByRole("table", { name: "The routes, one for each vehicle used" });
  await expect(routes.locator("tbody tr")).toHaveCount(2);
  // The plot under the pointer lights its route in the table, and says the stop.
  await page.mouse.move(near.left - 13, near.y);
  await expect(page.getByText(/^Stop [12] of route [12] \(van\)$/)).toBeVisible();
  await expect(routes.locator("tr[data-lit]")).toHaveCount(1);
  // It stays lit while the pointer moves within the mark.
  await page.mouse.move(near.left - 11, near.y + 1);
  await page.mouse.move(near.left - 12, near.y + 2, { steps: 4 });
  await expect(page.getByText(/^Arrives 8:0/)).toBeVisible();
  await expect(routes.locator("tr[data-lit]")).toHaveCount(1);
  const stops = page.getByRole("table", { name: "The stops, in the order of each route" });
  await expect(stops.locator("tbody tr")).toHaveCount(4);
  // The keyboard's way to what the plot shows: the tables, one after the other.
  await page.getByRole("region", { name: "The routes", exact: true }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("region", { name: /^The stops/ })).toBeFocused();
  await page.keyboard.press("Tab");
  const [byStop, byRoute] = await stops.getByRole("button").all();
  if (byStop === undefined || byRoute === undefined) throw new Error("No button sorts the stops.");
  await expect(byStop).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(byRoute).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(stops.locator("th[aria-sort]")).toHaveText(/^Route/);
  await info.attach("routes", { body: await page.screenshot({ fullPage: true }) });
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT, fullPage: true });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});
