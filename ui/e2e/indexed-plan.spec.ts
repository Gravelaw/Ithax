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
