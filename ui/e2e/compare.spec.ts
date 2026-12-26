/**
 * Two runs beside each other on Results, against a real service (issue 800): two plans by their
 * goal and the decisions that differ, and two simulations, of two projects, on chosen measures.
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
type Model = Record<string, unknown>;

const read = (...path: string[]): Model =>
  JSON.parse(readFileSync(join(REPOSITORY, ...path), "utf8")) as Model;

async function made(service: Service, name: string, model: Model): Promise<string> {
  const { body } = await service.api("POST", "/v1/projects", {
    name,
    domain: model.domain ?? "process",
  });
  return (body as { id: string }).id;
}

/** Saves `model` in the project and runs it to its end; the run's id. */
async function ran(service: Service, pid: string, model: Model): Promise<string> {
  expect((await service.api("PUT", `/v1/projects/${pid}/model`, model)).status).toBe(200);
  const isPlan = model.domain === "optimization";
  const started = await service.api(
    "POST",
    `/v1/projects/${pid}/runs`,
    isPlan ? {} : { experiment_id: "base" },
  );
  const { run_id } = started.body as { run_id: string };
  await expect
    .poll(async () => (await service.api("GET", `/v1/runs/${run_id}`)).body, { timeout: 60_000 })
    .toMatchObject({ state: "done" });
  return run_id;
}

async function opened(page: Page, service: Service, pid: string, rid: string): Promise<void> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/results/${pid}/${rid}`);
  await page.getByRole("button", { name: "Compare with another run" }).click();
}

test("two plans are read side by side: the goal, and the decisions that differ (issue 800)", async ({
  page,
  service,
}, info) => {
  const model = read("benchmarks", "product_mix", "model.json");
  const pid = await made(service, "Product mix", model);
  await ran(service, pid, model);
  // Fewer hours of labour: 400 = 5c + 20t and 300 = 10c + 15t give 0 chairs and 20 tables.
  const less = JSON.parse(JSON.stringify(model).replaceAll("450", "300")) as Model;
  const rid = await ran(service, pid, less);
  await opened(page, service, pid, rid);
  await page.getByRole("combobox", { name: "Other run" }).selectOption({ index: 1 });
  const goals = page.getByRole("table", { name: "The goal of the two plans" });
  await expect(goals.getByRole("row").nth(1).getByRole("cell")).toHaveText([
    "1,600",
    "2,200",
    "+600",
  ]);
  await expect(page.getByText("2 decisions differ.")).toBeVisible();
  const decisions = page.getByRole("table", { name: /^The decisions that differ/ });
  await expect(decisions.getByRole("row", { name: /^chairs/ }).getByRole("cell")).toHaveText([
    "0",
    "24",
    "+24",
  ]);
  await page.screenshot({ path: info.outputPath("plans.png") });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("two simulations of two projects are compared on chosen measures (issue 800)", async ({
  page,
  service,
}, info) => {
  const model = read("examples", "three_machine_line.json");
  const first = await made(service, "Line today", model);
  await ran(service, first, model);
  const quicker = JSON.parse(
    JSON.stringify(model).replace('"mean":"1.8 min"', '"mean":"1.2 min"'),
  ) as Model;
  const second = await made(service, "Line with a new welder", quicker);
  const rid = await ran(service, second, quicker);
  await opened(page, service, second, rid);
  await page.getByRole("combobox", { name: "Project" }).selectOption("Line today");
  await page.getByRole("combobox", { name: "Other run" }).selectOption({ index: 1 });
  const table = page.getByRole("table", { name: "The chosen measures of the two runs" });
  const wait = table.getByRole("row", { name: /^weld: average wait/ });
  await expect(wait).toContainText("15.7 min");
  await expect(wait).toContainText("the likely ranges are apart");
  await page.getByText(/^Choose the measures/).click();
  await page.screenshot({ path: info.outputPath("simulations.png"), fullPage: true });
  // In a narrow window the table scrolls, by the keyboard too (review).
  await page.setViewportSize({ width: 480, height: 800 });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.setViewportSize({ width: 1280, height: 800 });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("checkbox", { name: "weld: average wait" }).uncheck();
  await expect(wait).toHaveCount(0);
});
