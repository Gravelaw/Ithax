/**
 * The sets, tables and bounds of an indexed plan changed on the Model screen (issue 118; the
 * checks of owner decision 546), with the service and its solver.
 */
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { openPlan } from "./plans";
import type { Service } from "./service";

type Parts = Parameters<typeof openPlan>[2];

const read = (path: string) =>
  JSON.parse(readFileSync(new URL(`../../${path}/model.json`, import.meta.url), "utf8")) as Parts;

const box = (page: Page, name: string) => page.getByRole("textbox", { name, exact: true });

async function type(page: Page, name: string, value: string) {
  await box(page, name).fill(value);
  await box(page, name).press("Enter");
}

async function accessible(page: Page): Promise<void> {
  const found = await new AxeBuilder({ page }).include(".plan-table-view").analyze();
  expect(found.violations).toEqual([]);
}

/** The model file, once the last change is saved. */
async function saved(page: Page, service: Service, pid: string): Promise<Parts> {
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  const { body } = await service.api("GET", `/v1/projects/${pid}/model`);
  return (body as { model: Parts }).model;
}

test("a customer is added to the transport plan and served", async ({ page, service }) => {
  const pid = await openPlan(page, service, read("templates/transport_plan"));
  await page.getByRole("button", { name: "Add to customers" }).click();
  await expect(box(page, "Name of member 5 of customers")).toBeFocused();
  await type(page, "Name of member 5 of customers", "Old Mill");
  await expect(page.getByText("The table demand has no number for old_mill.")).toBeVisible();
  await accessible(page);
  // The reason that Run waits leads to each number in turn.
  await type(page, "demand for old_mill", "20");
  for (const [depot, cost] of [
    ["north", "2"],
    ["centre", "3"],
    ["south", "4"],
  ])
    await type(page, `cost for ${depot}, old_mill`, cost ?? "");
  await expect(page.locator(".problems [role=status]").first()).toHaveText("No problems");
  const model = await saved(page, service, pid);
  expect(model.tables).toMatchObject({
    demand: { values: { old_mill: 20 } },
    cost: { values: { north: { old_mill: 2 } } },
  });
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await page.getByRole("button", { name: "See the results" }).click({ timeout: 30_000 });
  await expect(page.getByText("ship[north,old_mill]").first()).toBeVisible();
});

test("a depot is renamed everywhere, removed whole, and comes back", async ({ page, service }) => {
  const pid = await openPlan(page, service, read("templates/transport_plan"));
  const before = await saved(page, service, pid);
  await type(page, "Name of member 1 of depots", "Quay");
  await expect(box(page, "supply for quay")).toHaveValue("300");
  await expect(page.locator(".problems [role=status]").first()).toHaveText("No problems");
  const renamed = JSON.stringify(await saved(page, service, pid));
  expect(renamed).toBe(JSON.stringify(before).replaceAll('"north"', '"quay"'));
  await page.getByRole("button", { name: /^Undo/ }).click();
  await expect(box(page, "supply for north")).toBeVisible();
  expect(JSON.stringify(await saved(page, service, pid))).toBe(JSON.stringify(before));
  await page.getByRole("button", { name: "Remove north from depots" }).click();
  await expect(box(page, "supply for north")).toHaveCount(0);
  expect(JSON.stringify(await saved(page, service, pid))).not.toContain('"north"');
});

test("the shortest path keeps its alias and its bound through a rename", async ({
  page,
  service,
}) => {
  const pid = await openPlan(page, service, read("benchmarks/shortest_path"));
  await expect(page.getByText("the members of nodes")).toBeVisible();
  await expect(
    page.getByRole("combobox", { name: "Upper bound of flow: one number or a table" }),
  ).toHaveValue("table arc");
  await type(page, "Name of member 4 of nodes", "yard");
  await expect(box(page, "length for yard, z")).toHaveValue("2");
  const model = await saved(page, service, pid);
  expect(model.sets).toEqual({ nodes: ["s", "t", "x", "yard", "z"], to: { alias: "nodes" } });
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await page.getByRole("button", { name: "See the results" }).click({ timeout: 30_000 });
  await expect(page.getByText("flow[s,yard]").first()).toBeVisible();
  await expect(page.locator("main")).toContainText(/\b9\b/);
});
