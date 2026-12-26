/**
 * The Run monitor while a run goes on, against a real service (spec 3 "Run monitor"; M21a): the
 * key numbers so far and a search's trials (issue 116).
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

function example(...path: string[]): Record<string, unknown> {
  return JSON.parse(readFileSync(join(REPOSITORY, ...path), "utf8")) as Record<string, unknown>;
}

/** Starts a run of `model`'s experiment in a new project and opens the monitor at it. */
async function running(page: Page, service: Service, model: Record<string, unknown>) {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const created = await service.api("POST", "/v1/projects", { name: "Live", domain: "process" });
  const pid = (created.body as { id: string }).id;
  expect((await service.api("PUT", `/v1/projects/${pid}/model`, model)).status).toBe(200);
  const [experiment] = model.experiments as { id: string }[];
  const started = await service.api("POST", `/v1/projects/${pid}/runs`, {
    experiment_id: experiment?.id,
  });
  expect(started.status).toBe(202);
  const { run_id } = started.body as { run_id: string };
  await page.goto(service.url);
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/monitor/${pid}/${run_id}`);
  return { pid, rid: run_id };
}

test("a run shows each option's numbers so far, and a reload shows them again", async ({
  page,
  service,
}) => {
  const model = example("examples", "coffee_shop.json");
  const [experiment] = model.experiments as Record<string, unknown>[];
  Object.assign(experiment ?? {}, {
    length: "1500 h",
    replications: 500,
    scenarios: [
      { id: "today", set: {} },
      { id: "two_tills", set: { tills: 2 } },
    ],
  });
  await running(page, service, model);
  const table = page.getByRole("table", { name: "So far, from the repeat runs that finished" });
  const today = page.getByRole("columnheader", { name: /^Option today, from \d+ of 500/ });
  await expect(today).toBeVisible({ timeout: 60_000 });
  await expect(table.getByRole("row", { name: /^till: average wait \d.* min/ })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // Paused, they stand still while the run goes on.
  await page.getByRole("button", { name: "Pause updates" }).click();
  const held = await today.textContent();
  const message = await page.locator(".progress-text").textContent();
  await expect(page.locator(".progress-text")).not.toHaveText(message ?? "", { timeout: 60_000 });
  await expect(today).toHaveText(held ?? "");

  await page.reload();
  await expect(today).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Cancel run" }).click();
  await expect(page.locator(".state-badge")).toHaveText("Cancelled", { timeout: 60_000 });
  await expect(table).toHaveCount(0);
});

test("a search lists its trials as they finish", async ({ page, service }) => {
  const model = example("benchmarks", "machine_count", "model.json");
  await running(page, service, model);
  const table = page.getByRole("table", { name: /^Trials so far, in the order tried/ });
  await expect(table.getByRole("rowheader", { name: "0 (starting values)" })).toBeVisible({
    timeout: 60_000,
  });
  await expect(table.getByRole("rowheader", { name: "1", exact: true })).toBeVisible({
    timeout: 60_000,
  });
  await page.getByRole("button", { name: "Cancel run" }).click();
  await expect(page.locator(".state-badge")).toHaveText("Cancelled", { timeout: 60_000 });
});

/** Whether the run of `rid` is over. */
async function over(service: Service, rid: string): Promise<boolean> {
  const { state } = (await service.api("GET", `/v1/runs/${rid}`)).body as { state: string };
  return !["queued", "running"].includes(state);
}

test("a run tells the time taken and left, and the list is newest first (issue 592)", async ({
  page,
  service,
}) => {
  // On a busy machine the run alone can take more than the usual limit of a test.
  test.setTimeout(240_000);
  const model = example("examples", "coffee_shop.json");
  const [experiment] = model.experiments as Record<string, unknown>[];
  Object.assign(experiment ?? {}, { length: "1500 h", replications: 60 });
  const { rid } = await running(page, service, model);
  const left = page.getByText(/^Running for .*\. About .* left\./);
  await expect(left).toBeVisible({ timeout: 60_000 });
  // What it told at half way, against what it then took (spec 3 "Acceptance tests"): the first
  // few repeat runs can go much slower or faster than the rest where other work shares the machine.
  await expect(page.locator(".progress-text")).toHaveText(/^\s*[5-9]\d%/, { timeout: 120_000 });
  const told = await left.textContent();
  const at = Date.now();
  const [, count, unit] = /About (\d+) (s|min)(?: \d+ s)? left/.exec(told ?? "") ?? [];
  const seconds = Number(count) * (unit === "min" ? 60 : 1);
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
  const took = (Date.now() - at) / 1000;
  expect(seconds).toBeLessThan(took * 2 + 5);
  expect(seconds).toBeGreaterThan(took / 2 - 5);
  await expect(page.getByText(/^Took \d+/)).toBeVisible();
  expect(await over(service, rid)).toBe(true);
  const row = page.getByRole("table").last().getByRole("row").nth(1);
  await expect(row).toContainText("60 repeat runs");
});

test("Results says when the model has changed and when a newer run goes on (issue 592)", async ({
  page,
  service,
}) => {
  const model = example("examples", "coffee_shop.json");
  const [experiment] = model.experiments as Record<string, unknown>[];
  Object.assign(experiment ?? {}, { length: "20 h", warmup: "0 s", replications: 3 });
  const { pid, rid } = await running(page, service, model);
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.getByRole("heading", { name: "Key numbers" })).toBeVisible();
  await expect(page.getByText(/The model has changed since this run/)).toHaveCount(0);

  Object.assign(experiment ?? {}, { length: "1500 h", replications: 500 });
  await service.api("PUT", `/v1/projects/${pid}/model`, model);
  const next = await service.api("POST", `/v1/projects/${pid}/runs`, { experiment_id: "base" });
  await expect(page.getByText(/A newer run is in progress\./)).toBeVisible({ timeout: 30_000 });
  await page.reload();
  await expect(page.getByText(/The model has changed since this run/)).toBeVisible();
  expect(page.url()).toContain(rid);
  await page.getByRole("button", { name: "See the run", exact: true }).click();
  expect(page.url()).toContain((next.body as { run_id: string }).run_id);
  await page.getByRole("button", { name: "Cancel run" }).click();
  await expect(page.locator(".state-badge")).toHaveText("Cancelled", { timeout: 60_000 });
});
