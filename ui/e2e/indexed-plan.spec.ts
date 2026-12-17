/**
 * An indexed plan's set members edited in the Table view against a real service (issue 118,
 * judge decision on issue 546): on the transport plan, a depot renamed keeps the model
 * valid and one Undo restores the file; a customer removed leaves nothing naming it; and
 * the CLRS shortest path (an alias and a table bound) still solves to 9 after a rename.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

function read(...path: string[]): Record<string, unknown> {
  return JSON.parse(readFileSync(join(REPOSITORY, ...path), "utf8")) as Record<string, unknown>;
}

async function opened(page: Page, service: Service, model: Record<string, unknown>) {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const created = await service.api("POST", "/v1/projects", {
    name: "Indexed plan",
    domain: "optimization",
  });
  const pid = (created.body as { id: string }).id;
  expect((await service.api("PUT", `/v1/projects/${pid}/model`, model)).status).toBe(200);
  await page.goto(service.url);
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/canvas/${pid}`);
  await settled(page);
  return pid;
}

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
}

async function saved(service: Service, pid: string): Promise<Record<string, unknown>> {
  return ((await service.api("GET", `/v1/projects/${pid}/model`)).body as { model: never }).model;
}

async function rename(page: Page, name: string, value: string): Promise<void> {
  const field = page.getByRole("textbox", { name, exact: true });
  await field.fill(value);
  await page.locator("#plan-heading").click();
  await settled(page);
}

test("a depot renamed stays valid, one Undo restores the file, and a removed customer leaves no trace", async ({
  page,
  service,
}) => {
  const pid = await opened(page, service, read("templates", "transport_plan", "model.json"));
  const before = await saved(service, pid);
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await rename(page, "Member 1 of depots", "hill");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  const renamed = await saved(service, pid);
  expect((renamed.sets as Record<string, unknown>).depots).toEqual(["hill", "centre", "south"]);
  expect(JSON.stringify({ sets: renamed.sets, tables: renamed.tables })).not.toContain("north");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Undo: rename north to hill in depots" }).click();
  await settled(page);
  expect(JSON.stringify(await saved(service, pid))).toBe(JSON.stringify(before));

  await page.getByRole("button", { name: "Remove park from customers" }).click();
  await settled(page);
  const removed = await saved(service, pid);
  const { sets, tables, objective, constraints, variables } = removed;
  expect(JSON.stringify({ sets, tables, objective, constraints, variables })).not.toContain("park");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
});

test("the shortest path, over a set and its alias with a table bound, still solves to 9 after a rename", async ({
  page,
  service,
}) => {
  const pid = await opened(page, service, read("benchmarks", "shortest_path", "model.json"));
  await expect(page.getByText("to: the members of nodes, which change with it.")).toBeVisible();
  await rename(page, "Member 1 of nodes", "source");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  const started = await service.api("POST", `/v1/projects/${pid}/runs`, {});
  const rid = (started.body as { run_id: string }).run_id;
  await expect
    .poll(
      async () => ((await service.api("GET", `/v1/runs/${rid}`)).body as { state: string }).state,
    )
    .toBe("done");
  const body = (await service.api("GET", `/v1/runs/${rid}/summary`)).body as {
    summary: { objective: number; variables: Record<string, number> };
  };
  expect(body.summary.objective).toBeCloseTo(9, 6);
  expect(body.summary.variables["flow[source,y]"]).toBeCloseTo(1, 6);
});

test("a customer added and filled in is in the solution, and the same edits through the API give the same file", async ({
  page,
  service,
}) => {
  const template = read("templates", "transport_plan", "model.json");
  const pid = await opened(page, service, template);
  const sentEdits: unknown[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith(`/projects/${pid}/model/edits`)) {
      sentEdits.push((request.postDataJSON() as { edits: unknown }).edits);
    }
  });
  // Supply is 750 and demand 720, so a customer of 30 can be served in full.
  await page.getByRole("textbox", { name: "New member of customers" }).fill("airport");
  await page.getByRole("button", { name: "Add member" }).nth(1).click();
  await expect(
    page.getByText(/airport added to customers: demand and cost gained cells/),
  ).toBeVisible();
  await settled(page);
  for (const [name, value] of [
    ["demand airport", "30"],
    ["cost north, airport", "2"],
    ["cost centre, airport", "3"],
    ["cost south, airport", "4"],
  ]) {
    await rename(page, name as string, value as string);
  }
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  const started = await service.api("POST", `/v1/projects/${pid}/runs`, {});
  const rid = (started.body as { run_id: string }).run_id;
  await expect
    .poll(
      async () => ((await service.api("GET", `/v1/runs/${rid}`)).body as { state: string }).state,
    )
    .toBe("done");
  const body = (await service.api("GET", `/v1/runs/${rid}/summary`)).body as {
    summary: { status: string; variables: Record<string, number> };
  };
  expect(body.summary.status).toBe("optimal");
  const served = Object.entries(body.summary.variables)
    .filter(([name]) => name.endsWith(",airport]"))
    .reduce((total, [, value]) => total + value, 0);
  expect(served).toBeCloseTo(30, 6);

  // One mechanism: the edits the view sent, made through the API on a fresh copy.
  const again = (
    (await service.api("POST", "/v1/projects", { name: "Again", domain: "optimization" })).body as {
      id: string;
    }
  ).id;
  await service.api("PUT", `/v1/projects/${again}/model`, template);
  for (const edits of sentEdits) {
    const answer = await service.api("POST", `/v1/projects/${again}/model/edits`, { edits });
    expect(answer.status).toBe(200);
  }
  expect(JSON.stringify(await saved(service, again))).toBe(
    JSON.stringify(await saved(service, pid)),
  );
});

test("a table of 1,000 cells stays responsive: a cell is saved and checked within 3 s", async ({
  page,
  service,
}) => {
  const model = read("templates", "transport_plan", "model.json");
  const depots = Array.from({ length: 25 }, (_, at) => `d${at}`);
  const customers = Array.from({ length: 40 }, (_, at) => `c${at}`);
  const sets = model.sets as Record<string, unknown>;
  sets.depots = depots;
  sets.customers = customers;
  const tables = model.tables as Record<string, { values: unknown }>;
  (tables.supply as { values: unknown }).values = Object.fromEntries(depots.map((d) => [d, 100]));
  (tables.demand as { values: unknown }).values = Object.fromEntries(customers.map((c) => [c, 10]));
  (tables.cost as { values: unknown }).values = Object.fromEntries(
    depots.map((d, i) => [d, Object.fromEntries(customers.map((c, j) => [c, 1 + ((i + j) % 9)]))]),
  );
  await opened(page, service, model);
  const grid = page.getByRole("table", { name: "cost over depots × customers" });
  await expect(grid.getByRole("textbox")).toHaveCount(1000);
  const cell = page.getByRole("textbox", { name: "cost d24, c39", exact: true });
  const started = Date.now();
  await cell.fill("42");
  await page.locator("#plan-heading").click();
  await settled(page);
  await expect(cell).toHaveValue("42");
  // Measured 2026-12-17 on the development container: 961 to 1,007 ms over three runs, from
  // typing to saved and checked; the bound leaves room for a slower machine.
  expect(Date.now() - started).toBeLessThan(3000);
});
