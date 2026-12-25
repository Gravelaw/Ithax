/**
 * Typing on in a plan with the keyboard alone (#795): Tab goes to the next cell after a rename,
 * and a value typed while another is being saved is saved after it.
 */
import type { Route } from "@playwright/test";
import { expect, test } from "./fixtures";
import { openPlan } from "./plans";

const PLAN = {
  variables: ["chairs", "tables"].map((id) => ({ id, type: "continuous", lower: 0 })),
  objective: { sense: "maximize", linear: { chairs: 45, tables: 80 } },
  constraints: ["limit_1", "limit_2"].map((id) => ({ id, linear: {}, op: "<=", rhs: 0 })),
};

test("limits and solver limits typed without a pause keep every value and its place", async ({
  page,
  service,
}) => {
  const pid = await openPlan(page, service, PLAN);
  // Every save waits until the last value has been typed, but the first.
  const held: Route[] = [];
  let holding = true;
  await page.route("**/model/edits", async (route) => {
    if (holding) held.push(route);
    else await route.continue();
  });
  await page.getByRole("textbox", { name: "Name of limit 1" }).focus();
  // Focusing by Tab selects the cell's text, as it does for a person.
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("wood");
  await page.keyboard.press("Tab");
  await page.keyboard.type("5");
  await expect.poll(() => held.length).toBe(1);
  await held[0]?.continue();
  await expect(page.getByRole("textbox", { name: "Name of limit 1" })).toHaveValue("wood");
  const cell = page.getByRole("textbox", { name: "Coefficient of chairs in wood" });
  await expect(cell).toBeFocused();
  await expect(cell).toHaveValue("5");
  await page.keyboard.press("Tab");
  await page.keyboard.type("20");
  await page.keyboard.press("Tab");
  await page.getByRole("combobox", { name: "How wood must hold" }).selectOption(">=");
  await page.keyboard.press("Tab");
  await page.keyboard.type("400");
  await page.getByRole("textbox", { name: "Time limit (optional)" }).focus();
  await page.keyboard.type("10 min");
  await page.keyboard.press("Tab");
  await page.keyboard.type("0.01");
  await page.keyboard.press("Tab");
  holding = false;
  await expect.poll(() => held.length).toBe(2);
  await held[1]?.continue();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.getByText(/^Not saved/)).toHaveCount(0);
  const { model } = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: Record<string, unknown>;
  };
  expect(model.constraints).toEqual([
    { id: "wood", linear: { chairs: 5, tables: 20 }, op: ">=", rhs: 400 },
    PLAN.constraints[1],
  ]);
  expect(model.solver).toEqual({ time_limit: "10 min", mip_gap: 0.01 });
});

test("a value still typed when its row is removed is told once, with the reason", async ({
  page,
  service,
}) => {
  await openPlan(page, service, PLAN);
  const held: Route[] = [];
  await page.route("**/model/edits", (route) => {
    held.push(route);
  });
  await page.getByRole("button", { name: "Remove limit limit_1" }).click();
  await expect.poll(() => held.length).toBe(1);
  await page.getByRole("textbox", { name: "Limit of limit_1" }).focus();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("77");
  await held[0]?.continue();
  await expect(page.getByText(/^Not saved/)).toHaveText([
    'Not saved: Limit of limit_1, "77". It was removed.',
  ]);
  await expect(page.getByRole("textbox", { name: "Limit of limit_2" })).toHaveValue("0");
  await expect(page.locator(".save-state")).toHaveText("Saved");
  expect(held).toHaveLength(1);
});
