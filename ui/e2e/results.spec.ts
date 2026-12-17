/**
 * The Run monitor and Results against a real service (AKS-138).
 *
 * Runs start from the Canvas's Run button. The coffee shop (`examples/coffee_shop.json`,
 * 30 repeat runs of 210 h at seed 12345) fires no finding (spec 4: till 0.748, 3.4%), and
 * its results carry every footer item; its exports give the CSV, a PDF whose every page
 * carries the footer, and the project zip. The three-machine line fires `bottleneck` (weld
 * 90%) and `not_enough_runs` (15.7 min plus or minus 2.09 min) before any chart. A fresh
 * load of the page while a run goes on finds the run and shows its progress until done
 * (spec 3's acceptance row "Reopening the interface mid-run shows its progress"). The
 * product mix's run shows 24 chairs, 14 tables and 2,200. The Pareto tills benchmark's run shows
 * its front, every till from 1 to 5 (issue 400).
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { getDocument } from "pdfjs-dist/legacy/build/pdf.mjs";
import { expect, test } from "./fixtures";
import { python, type Service } from "./service";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const NO_WARRANTY = "Simulation results are estimates and carry no warranty.";

function example(...path: string[]): Record<string, unknown> {
  return JSON.parse(readFileSync(join(REPOSITORY, ...path), "utf8")) as Record<string, unknown>;
}

/** A project holding `model`, made as a script would; the page opens on its Canvas. */
async function openProject(
  page: Page,
  service: Service,
  name: string,
  model: Record<string, unknown>,
): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const created = await service.api("POST", "/v1/projects", {
    name,
    domain: model.domain ?? "process",
  });
  const pid = (created.body as { id: string }).id;
  const put = await service.api("PUT", `/v1/projects/${pid}/model`, model);
  expect(put.status).toBe(200);
  await page.goto(service.url);
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/canvas/${pid}`);
  await expect(page.locator(".save-state")).toHaveText("Saved");
  return pid;
}

/** Presses Run once it is free, and returns the run id the monitor opens at. */
async function run(page: Page): Promise<string> {
  const button = page.getByRole("banner").getByRole("button", { name: "Run" });
  await expect(button).not.toHaveAttribute("aria-disabled", "true");
  await button.click();
  await expect(page.getByRole("heading", { name: "Run monitor" })).toBeVisible();
  const rid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
  await expect(page.getByRole("heading", { name: `Run ${rid}` })).toBeVisible();
  return rid;
}

async function done(page: Page): Promise<void> {
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
}

async function pdfPages(path: string): Promise<string[]> {
  const document = await getDocument({
    data: new Uint8Array(readFileSync(path)),
    standardFontDataUrl: `${join(dirname(fileURLToPath(import.meta.url)), "..", "node_modules", "pdfjs-dist", "standard_fonts")}/`,
  }).promise;
  const pages: string[] = [];
  for (let number = 1; number <= document.numPages; number += 1) {
    const content = await (await document.getPage(number)).getTextContent();
    pages.push(
      content.items
        .map((item) => ("str" in item ? item.str : ""))
        .join(" ")
        .replace(/\s+/g, " "),
    );
  }
  await document.destroy();
  return pages;
}

async function saved(page: Page, button: string): Promise<{ name: string; path: string }> {
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: button }).click(),
  ]);
  return { name: download.suggestedFilename(), path: await download.path() };
}

test("a chart that fails shows the Results screen's message; the other screens still work (issue 535)", async ({
  page,
  service,
}) => {
  // The chart chunk is served as one whose drawing throws, as ECharts does on an option it
  // refuses (review of PR 533).
  await page.route(/\/assets\/draw-[^/]*\.js$/, (route) =>
    route.fulfill({
      contentType: "text/javascript",
      body: 'export function drawIn() { throw new Error("forced chart error"); }',
    }),
  );
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  await openProject(page, service, "Coffee shop", example("examples", "coffee_shop.json"));
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();

  const failed = page.getByRole("alert", { name: "The Results screen failed" });
  await expect(failed).toBeVisible();
  await expect(failed).toContainText("forced chart error");
  expect(errors.some((text) => text.includes("Ithax: the Results screen failed."))).toBe(true);
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // The rest of the interface works: the Canvas shows the model, saved.
  const rail = page.getByRole("navigation", { name: "Screens" });
  await rail.getByRole("button", { name: "Canvas" }).click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator('.react-flow__node[data-id="till"]')).toBeVisible();
  // Back on Results, Reload this screen draws it afresh, and the chart fails again.
  await rail.getByRole("button", { name: "Results" }).click();
  await expect(failed).toBeVisible();
  await failed.getByRole("button", { name: "Reload this screen" }).click();
  await expect(failed).toBeVisible();
});

test("the coffee shop runs from the Canvas; its results have no finding, the footer and the exports", async ({
  page,
  service,
  sent,
}) => {
  // ECharts is a chunk of its own, asked for the first time a chart is shown (issue 267).
  const chartChunks: string[] = [];
  page.on("request", (request) => {
    if (/\/assets\/draw-[^/]*\.js$/.test(request.url())) chartChunks.push(request.url());
  });
  const pid = await openProject(
    page,
    service,
    "Coffee shop",
    example("examples", "coffee_shop.json"),
  );
  const rid = await run(page);
  await expect(page.getByRole("progressbar", { name: `Progress of run ${rid}` })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await done(page);
  expect(chartChunks).toEqual([]);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toHaveText(
    "No finding rule fired at the thresholds in Settings.",
  );
  await expect(page.locator(".chart svg").first()).toBeAttached();
  expect(chartChunks).toHaveLength(1);
  const runBody = (await service.api("GET", `/v1/runs/${rid}`)).body as {
    engine: { name: string; version: string };
  };
  expect(runBody.engine.name).toBe("simpy");
  const footerItems = [
    "Model: Coffee shop",
    `Run: ${rid}`,
    "Fidelity: Standard: 30 replications of 210 h, 95% confidence",
    "Replications: 30 · Confidence: 95%",
    `Engine: simpy ${runBody.engine.version}`,
    NO_WARRANTY,
  ];
  const footer = page.locator(".results-footer");
  for (const item of footerItems) await expect(footer).toContainText(item);
  const wait = page.getByRole("rowheader", { name: "till: average wait" }).locator("xpath=..");
  await expect(wait).toContainText("4.46 min");
  await expect(page.getByRole("img", { name: /^Busy share by component/ })).toBeVisible();
  // Every repeat run as a dot, with the average and its likely range (issue 269).
  const dots = page.getByRole("img", { name: /^Repeat runs: .*, one dot per run/ });
  await expect(dots).toBeVisible();
  await expect(dots.locator("svg path").first()).toBeAttached();
  await page.getByRole("combobox", { name: "Value of each run" }).selectOption("till.wait.mean");
  await page
    .getByRole("button", { name: /^Show as table: Repeat runs: till: average wait/ })
    .click();
  await expect(
    page
      .getByRole("table", { name: /^Repeat runs: till: average wait/ })
      .getByRole("row")
      .nth(1),
  ).toContainText("30");
  const feedback = page.getByRole("link", { name: "Tell us what you built (opens your browser)" });
  await expect(feedback).toHaveAttribute("rel", "noopener noreferrer");
  await expect(feedback).toHaveAttribute("target", "_blank");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  const csv = await saved(page, "Export repeat runs (CSV)");
  expect(csv.name).toBe(`${rid}-replications.csv`);
  expect(readFileSync(csv.path, "utf8").split("\r\n")[0]).toBe(
    "scenario,replication,metric,value,unit",
  );
  const pdf = await saved(page, "Export PDF");
  expect(pdf.name).toBe(`${rid}.pdf`);
  const pages = await pdfPages(pdf.path);
  expect(pages.length).toBeGreaterThan(0);
  for (const text of pages) for (const item of footerItems) expect(text).toContain(item);
  const zip = await saved(page, "Export project (zip)");
  expect(zip.name).toBe("Coffee shop.zip");
  const names = execFileSync(
    python(),
    [
      "-I",
      "-c",
      "import sys, zipfile; print('\\n'.join(zipfile.ZipFile(sys.argv[1]).namelist()))",
      zip.path,
    ],
    { encoding: "utf8" },
  )
    .trim()
    .split("\n");
  expect(names).toEqual(
    expect.arrayContaining(["project.json", "model.json", `runs/${rid}/summary.json`]),
  );
  expect(names).not.toContain("index.sqlite");
  // The routes the screens used (a WebSocket is not a request the page records).
  const paths = new Set(sent.map((request) => `${request.method} ${request.path}`));
  for (const path of [
    `POST /v1/projects/${pid}/runs`,
    `GET /v1/runs/${rid}/summary`,
    `GET /v1/runs/${rid}/tables/replications`,
    `GET /v1/projects/${pid}/export`,
  ]) {
    expect(paths).toContain(path);
  }
});

test("the three-machine line shows its bottleneck and not-enough-runs findings before its charts", async ({
  page,
  service,
}) => {
  await openProject(
    page,
    service,
    "Three-machine line",
    example("examples", "three_machine_line.json"),
  );
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const findings = page.getByRole("list", { name: "Findings" }).getByRole("listitem");
  await expect(findings).toHaveCount(2);
  await expect(findings.nth(0)).toContainText("Bottleneck");
  await expect(findings.nth(0)).toContainText("weld is the bottleneck: busy 90% of the time");
  await expect(findings.nth(1)).toContainText("Not enough runs");
  await expect(findings.nth(1)).toContainText("15.7 min plus or minus 2.09 min");
  await expect(page.locator(".headline-card")).toContainText("weld is the bottleneck");
  const before = await page.evaluate(() => {
    const list = document.querySelector(".findings");
    const chart = document.querySelector(".result-chart");
    return list !== null && chart !== null && Boolean(list.compareDocumentPosition(chart) & 4);
  });
  expect(before).toBe(true);
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // How the likely range narrows (issue 269): read from the service's convergence table,
  // its last point is the key number's range (judge decision on issue 548, check 8).
  await page.getByRole("combobox", { name: "Value of each run" }).selectOption("weld.wait.mean");
  await page.getByRole("button", { name: "Are these repeat runs enough?" }).click();
  await expect(
    page.getByRole("img", { name: /^How the likely range of weld: average wait narrows/ }),
  ).toBeVisible();
  await expect(page.getByText(/About \d+ repeat runs would give ±10%/)).toBeVisible();
  await page
    .getByRole("button", { name: /^Show as table: How the likely range of weld: average wait/ })
    .click();
  const rows = page
    .getByRole("table", { name: /^How the likely range of weld: average wait/ })
    .getByRole("row");
  await expect(rows).toHaveCount(30);
  const last = rows.last();
  await expect(last).toContainText("15.7 min");
  await expect(last).toContainText("± 2.09 min");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("a fresh load mid-run finds the run and shows its progress until it is done", async ({
  page,
  service,
}) => {
  const model = example("examples", "coffee_shop.json");
  const [experiment] = model.experiments as Record<string, unknown>[];
  if (experiment) experiment.length = "1500 h";
  const pid = await openProject(page, service, "Long coffee shop", model);
  const rid = await run(page);
  const bar = page.getByRole("progressbar", { name: `Progress of run ${rid}` });
  await expect(page.locator(".state-badge")).toHaveText("Running");
  // A fresh load of the project's Run monitor, which names no run, while the run goes on.
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/monitor/${pid}`);
  await page.reload();
  await expect(page.getByRole("heading", { name: `Run ${rid}` })).toBeVisible();
  await expect(page.locator(".state-badge")).toHaveText("Running");
  await expect(bar).toHaveAttribute("aria-valuetext", /replication \d+ of 30/);
  const shown = Number(await bar.getAttribute("aria-valuenow"));
  expect(shown).toBeGreaterThanOrEqual(0);
  expect(shown).toBeLessThanOrEqual(100);
  await done(page);
  await expect(bar).toHaveAttribute("aria-valuenow", "100");
});

test("an optimization model's run shows the best plan", async ({ page, service }) => {
  await openProject(
    page,
    service,
    "Product mix",
    example("benchmarks", "product_mix", "model.json"),
  );
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.getByRole("heading", { name: "The best plan" })).toBeVisible();
  await expect(page.getByText(/Goal: 2,200/)).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "chairs" }).locator("xpath=..")).toContainText(
    "24",
  );
  await expect(page.getByRole("rowheader", { name: "tables" }).locator("xpath=..")).toContainText(
    "14",
  );
  await expect(page.locator(".results-footer")).toContainText(
    "Replications and confidence: not replicated",
  );
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("a Pareto search's run shows its front, every till on it (issue 400)", async ({
  page,
  service,
}) => {
  await openProject(
    page,
    service,
    "Pareto tills",
    example("benchmarks", "pareto_tills", "model.json"),
  );
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.getByRole("heading", { name: "The trade-off" })).toBeVisible();
  await expect(
    page.getByText(
      "5 settings that no other setting tried beats in every goal, found by trying every setting.",
    ),
  ).toBeVisible();
  await expect(
    page.getByText(/^Non-dominated on confirmed means of 30 replications/),
  ).toBeVisible();
  const table = page.getByRole("table", { name: /settings of the front/ });
  await expect(table.getByRole("rowheader")).toHaveText([
    "tills 1",
    "tills 2",
    "tills 3",
    "tills 4",
    "tills 5",
  ]);
  await expect(
    // Named as Key numbers name the metrics (issue 419).
    page.getByRole("img", { name: /The settings of the front by till: average wait/ }),
  ).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("the trials table sorts, filters, and Use puts a trial into the model (issue 268)", async ({
  page,
  service,
}) => {
  const pid = await openProject(
    page,
    service,
    "Pareto tills",
    example("benchmarks", "pareto_tills", "model.json"),
  );
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const table = page.getByRole("table", { name: "All trials, in the order tried" });
  await expect(table.getByRole("rowheader").first()).toHaveText("0 (starting values)");
  // Sort by tills, most first.
  await table.getByRole("button", { name: "tills" }).click();
  await table.getByRole("button", { name: "tills" }).click();
  await expect(table.getByRole("columnheader", { name: "tills" })).toHaveAttribute(
    "aria-sort",
    "descending",
  );
  await expect(table.locator("tbody tr").first().locator("td").first()).toHaveText("5");
  // Filter by a value shown in a cell.
  await page.getByRole("searchbox", { name: "Filter trials" }).fill("starting");
  await expect(table.locator("tbody tr")).toHaveCount(1);
  await page.getByRole("searchbox", { name: "Filter trials" }).fill("");
  // Use: the trial's settings go into the model, one undo step the notice can undo.
  const parameter = async () =>
    (
      (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
        model: { parameters: { tills: { value: number } } };
      }
    ).model.parameters.tills.value;
  const before = await parameter();
  const use = table
    .locator("tbody tr")
    .first()
    .getByRole("button", { name: /^Use trial/ });
  await expect(use).not.toHaveAttribute("aria-disabled", "true");
  await use.click();
  await expect(
    page.getByRole("status").filter({ hasText: "settings are in the model" }),
  ).toHaveText(/tills 5\./);
  await expect.poll(parameter).toBe(5);
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect.poll(parameter).toBe(before);
});

test("Use writes a quantity variable as a time, and the model stays valid (review of PR 523)", async ({
  page,
  service,
}) => {
  const model = example("benchmarks", "machine_count", "model.json") as {
    parameters: Record<string, unknown>;
    components: { id: string; params: Record<string, unknown> }[];
    experiments: Record<string, unknown>[];
  };
  // The search moves the service time, a quantity, and nothing else.
  model.parameters = {
    tills: { value: 2, type: "integer" },
    service: { value: "1.5 min", type: "quantity", min: "1 min", max: "1.5 min" },
  };
  const till = model.components.find((item) => item.id === "till");
  if (till) till.params.service = { dist: "exponential", mean: { $param: "service" } };
  model.experiments = [
    {
      id: "base",
      length: "20 h",
      warmup: "1 h",
      replications: 5,
      seed: 12345,
      search: { objective: "wait", budget: 3 },
    },
  ];
  const pid = await openProject(page, service, "Quantity search", model);
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const table = page.getByRole("table", { name: "All trials, in the order tried" });
  const use = table.getByRole("button", { name: "Use trial 1" });
  await expect(use).not.toHaveAttribute("aria-disabled", "true");
  await use.click();
  await expect(
    page.getByRole("status").filter({ hasText: "settings are in the model" }),
  ).toBeVisible();
  // The notice shows the time in its unit, not as a bare number of seconds.
  await expect(
    page.getByRole("status").filter({ hasText: "settings are in the model" }),
  ).toContainText(/service [\d.]+ (s|min)\./);
  const read = async () =>
    (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: { parameters: { service: { value: unknown } } };
    };
  await expect
    .poll(async () => String((await read()).model.parameters.service.value))
    .toMatch(/^\d+(\.\d+)?(e-?\d+)? s$/);
  // Valid: a plain number there would be E123 (issue 524 is the service's side of it).
  const checked = (await service.api("POST", `/v1/projects/${pid}/validate`)).body as {
    issues: { code: string }[];
  };
  expect(checked.issues.map((issue) => issue.code)).not.toContain("E123");
});
