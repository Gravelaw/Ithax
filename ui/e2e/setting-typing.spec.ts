/**
 * Typing on in a block's settings and on the Study screen (#872): a value typed while another is
 * being saved is saved after it, in the block and the scenario it was typed for.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { Page, Route } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const COFFEE = JSON.parse(
  readFileSync(join(REPOSITORY, "examples", "coffee_shop.json"), "utf8"),
) as { components: { id: string }[]; experiments: { id: string }[] };

/** Opens the coffee shop on `screen`; gives its model as the service holds it. */
async function open(page: Page, service: Service, screen: "canvas" | "experiment") {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, motion: "off" },
  });
  const made = await service.api("POST", "/v1/projects", { name: "Shop" });
  const path = `/v1/projects/${encodeURIComponent((made.body as { id: string }).id)}`;
  expect((await service.api("PUT", `${path}/model`, COFFEE)).status).toBe(200);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate(
    (hash) => {
      window.location.hash = hash;
    },
    `#/${screen}/${path.split("/").pop()}`,
  );
  return async () =>
    ((await service.api("GET", `${path}/model`)).body as { model: typeof COFFEE }).model;
}

/** Holds every save until it is let go. */
async function hold(page: Page) {
  const held: Route[] = [];
  let holding = true;
  await page.route("**/model/edits", async (route) => {
    if (holding) held.push(route);
    else await route.continue();
  });
  return async () => {
    await expect.poll(() => held.length).toBe(1);
    holding = false;
    await held[0]?.continue();
  };
}

/** Types over what a field holds, and leaves it by Tab. */
async function type(page: Page, name: string, text: string) {
  await page.getByRole("textbox", { name, exact: true }).focus();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type(text);
  await page.keyboard.press("Tab");
}

test("a block's name, label and time typed without a pause are all saved", async ({
  page,
  service,
}) => {
  const model = await open(page, service, "canvas");
  await page.locator('.react-flow__node[data-id="till"]').click();
  await expect(page.getByRole("textbox", { name: "Id", exact: true })).toHaveValue("till");
  const release = await hold(page);
  await type(page, "Id", "desk");
  await type(page, "Label (optional)", "Front desk");
  await type(page, "Mean", "4");
  await expect(page.getByRole("textbox", { name: "Mean", exact: true })).toHaveValue("4");
  await release();
  await expect
    .poll(async () => (await model()).components.find(({ id }) => id === "desk"))
    .toMatchObject({ label: "Front desk", params: { service: { mean: "4 min" } } });
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.getByText(/^Not saved/)).toHaveCount(0);
});

test("the values of a study typed without a pause are all saved", async ({ page, service }) => {
  const model = await open(page, service, "experiment");
  await expect(page.getByRole("heading", { name: "base", exact: true })).toBeVisible();
  const release = await hold(page);
  await type(page, "Run length", "300");
  await type(page, "Repeat runs", "12");
  await type(page, "Seed", "77");
  await release();
  await expect
    .poll(async () => (await model()).experiments[0])
    .toMatchObject({ length: "300 h", replications: 12, seed: 77 });
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.getByText(/^Not saved/)).toHaveCount(0);
});
