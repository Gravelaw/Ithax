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
 * its front, every till from 1 to 5 (issue 400). A transport plan of 800 decisions keeps a short
 * page (issue 693).
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { readPdf } from "../src/test/readPdf";
import { expect, test } from "./fixtures";
import { showModel } from "./palette";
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
  const button = page.getByRole("banner").getByRole("button", { name: "Run", exact: true });
  await expect(button).not.toHaveAttribute("aria-disabled", "true");
  await button.click();
  await expect(page.getByRole("heading", { name: "Runs", level: 1, exact: true })).toBeVisible();
  const rid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
  await expect(page.getByRole("heading", { name: `Run ${rid}` })).toBeVisible();
  return rid;
}

async function done(page: Page): Promise<void> {
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
}

async function saved(page: Page, button: string): Promise<{ name: string; path: string }> {
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: button, exact: true }).click(),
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
  await rail.getByRole("button", { name: "Model" }).click();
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
    "An item spends 5.96 min in the system on average. till is busy 75% of the time.",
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
  // One station is one bar, which compares nothing (issue 593).
  await expect(page.getByRole("img", { name: /^Busy share by component/ })).toHaveCount(0);
  const feedback = page.getByRole("link", { name: "Tell us what you built (opens your browser)" });
  await expect(feedback).toHaveAttribute("rel", "noopener noreferrer");
  await expect(feedback).toHaveAttribute("target", "_blank");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  const csv = await saved(page, "Export repeat runs (CSV)");
  expect(csv.name).toBe(`Coffee shop ${rid}-replications.csv`);
  expect(readFileSync(csv.path, "utf8").split("\r\n")[0]).toBe(
    "scenario,replication,metric,value,unit",
  );
  // A note is kept with the run, and is in the report and the list of runs (issue 1144).
  const note = "One till, as it is today.";
  await page.getByRole("button", { name: "Add a note" }).click();
  await page.getByRole("textbox", { name: "Note on this run" }).fill(note);
  await page.getByRole("button", { name: "Save the note" }).click();
  await expect(page.getByRole("button", { name: "Change the note" })).toBeFocused();
  const pdf = await saved(page, "Export PDF");
  expect(pdf.name).toBe(`Coffee shop ${rid}.pdf`);
  const read = await readPdf(readFileSync(pdf.path));
  const pages = read.map((item) => item.text);
  expect(pages.length).toBeGreaterThan(0);
  for (const text of pages) for (const item of footerItems) expect(text).toContain(item);
  // The fonts and the chart are in the file, which needs nothing else to be read (issue 270).
  const fonts = read.flatMap((item) => item.fonts);
  expect(fonts.length).toBeGreaterThan(0);
  for (const { name, isEmbedded } of fonts) {
    expect(name).toMatch(/^AtkinsonHyperlegibleNext-/);
    expect(isEmbedded).toBe(true);
  }
  expect(read[0]?.pictures).toHaveLength(1);
  expect(pages[0]).toContain("Each repeat run: till: average wait");
  expect(pages[0]).toContain("The main numbers");
  expect(pages[0]).toContain(`Note: ${note}`);
  expect(pages[0]).toContain("What was modelled Run length 8.75 d, of which the first 10 h settle");
  expect(pages.at(-1)).toContain("till Server Capacity tills Service exponential, mean 1.5 min");
  await page.getByRole("button", { name: "Export project (zip)" }).click();
  const dialog = page.getByRole("dialog", { name: "Export project" });
  await expect(dialog.getByRole("checkbox")).toHaveAccessibleName(/^Past runs/);
  const zip = await saved(page, "Export");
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
    `GET /v1/runs/${rid}/model`,
    `GET /v1/runs/${rid}/tables/replications`,
    `GET /v1/projects/${pid}/export`,
  ]) {
    expect(paths).toContain(path);
  }
});

test("the three-machine line leads with its bottleneck, and its not-enough-runs caveat runs it again", async ({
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
  await expect(page.locator(".headline-card")).toContainText(
    "weld is the bottleneck: busy 90% of the time",
  );
  const caveats = page.getByRole("list", { name: "What to watch out for" }).getByRole("listitem");
  await expect(caveats).toHaveCount(1);
  await expect(caveats).toContainText("Not enough runs");
  await expect(caveats).toContainText("15.7 min plus or minus 2.09 min");
  // The answer is not said twice (issue 595).
  await expect(page.getByText("None besides the answer above.")).toBeVisible();
  const before = await page.evaluate(() => {
    const list = document.querySelector(".findings");
    const chart = document.querySelector(".result-chart");
    return list !== null && chart !== null && Boolean(list.compareDocumentPosition(chart) & 4);
  });
  expect(before).toBe(true);
  await expect(page.getByRole("img", { name: /^Over time: / })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // The caveat's own way out: the repeat runs it asks for, in the model and run (issue 595).
  const again = page.getByRole("button", { name: /^Run again with \d+ repeat runs$/ });
  const count = /\d+/.exec((await again.textContent()) ?? "")?.[0];
  await expect(caveats).toContainText(`About ${count} repeat runs`);
  await again.click();
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".results-footer")).toContainText(`Replications: ${count}`);
});

test("a blocked station is told from a working one, and a batch from its items (issue 820)", async ({
  page,
  service,
}) => {
  const model = example("benchmarks", "blocked_line", "model.json") as {
    components: Record<string, unknown>[];
    connections: { from: string; to: string }[];
  };
  model.components.push({ id: "pack", type: "batch", params: { size: 4 } });
  const last = model.connections.pop() as { from: string };
  model.connections.push({ from: last.from, to: "pack.in" }, { from: "pack.out", to: "exit.in" });
  await openProject(page, service, "Blocked line", { ...model });
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toContainText("oven is the bottleneck: busy 100%");
  const table = page.getByRole("table", { name: /^The share of its time/ });
  const texts = (name: string) => table.getByRole("row", { name }).getByRole("cell");
  await expect(table.getByRole("columnheader")).toHaveText(["Station", "Working", "Blocked"]);
  await expect(texts("press")).toHaveText(["", "66.7%", "33.3%"]);
  await expect(texts("oven")).toHaveText(["", "100%", "0%"]);
  const blocked = table.getByRole("row", { name: "press" }).locator(".station-bar .state-blocked");
  const [part, whole] = await blocked.evaluate((mark) => [
    mark.getBoundingClientRect().width,
    (mark.parentElement as HTMLElement).clientWidth,
  ]);
  expect((part as number) / (whole as number)).toBeCloseTo(1 / 3, 1);
  const row = (name: string) => page.getByRole("row", { name }).first();
  await expect(row("exit: items finished, a batch or assembly as one")).toContainText("25");
  await expect(row("exit: items finished, inside batches too")).toContainText("100");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.screenshot({ path: test.info().outputPath("stations.png"), fullPage: true });
});

test("an overloaded day tells who is still inside, and how long most waited (issue 819)", async ({
  page,
  service,
}) => {
  await openProject(page, service, "Day", example("benchmarks", "overloaded_day", "model.json"));
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const findings = page.getByRole("list", { name: "Findings" }).getByRole("listitem");
  await expect(findings.filter({ hasText: "Not finished at the end" })).toContainText(
    "49 of the 96 items that arrived were still inside at the end of the run, and their number was still growing.",
  );
  const table = page.getByRole("table", { name: /^The average of each wait and time/ });
  await expect(table.getByRole("row", { name: "desk: wait" }).getByRole("cell")).toHaveText([
    "5.88 h ± 0 h",
    "5.88 h ± 0 h",
    "10.6 h ± 0 h",
    "11.2 h ± 0 h",
    "11.8 h ± 0 h",
    "52.1% ± 0%",
  ]);
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("a chart's row and its table's light together, and long names are whole (issue 713)", async ({
  page,
  service,
}) => {
  const long = "robotic_welding_cell_north";
  const model = JSON.parse(
    JSON.stringify(example("examples", "three_machine_line.json")).replaceAll('"weld', `"${long}`),
  ) as { experiments: Record<string, unknown>[] };
  Object.assign(model.experiments[0] ?? {}, { length: "30 h", warmup: "1 h", replications: 3 });
  await openProject(page, service, "Three-machine line", model);
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const figure = page.locator(".result-chart").first();
  const chart = figure.getByRole("img", { name: /^Busy share by component/ });
  // The name is on two level lines, inside the drawing.
  const drawn = chart.locator("svg text", { hasText: /^(robotic_welding_cell_|north)$/ });
  await expect(drawn).toHaveCount(2);
  for (const line of await drawn.all()) {
    expect(await line.getAttribute("transform")).not.toMatch(/rotate|matrix\((?!1 0 0 1)/);
  }
  const box = await chart.boundingBox();
  const name = await drawn.first().boundingBox();
  if (box === null || name === null) throw new Error("the chart is not shown");
  expect(name.x).toBeGreaterThanOrEqual(box.x);

  // The keyboard's way to the numbers: the table.
  await figure.getByRole("button", { name: /^Show as table/ }).press("Enter");
  const row = figure.getByRole("row", { name: new RegExp(long) });
  await expect(row).toBeVisible();
  await expect(row).not.toHaveAttribute("data-lit");
  // Pointing at the chart's second row of three says it in words and lights the table's.
  await chart.hover({ position: { x: box.width / 2, y: name.y + name.height - box.y } });
  await expect(chart).toContainText(/robotic_welding_cell_north: busy [\d.]+%, likely [\d.]+% to/);
  await expect(row).toHaveAttribute("data-lit", "true");
  // And the other way: the row pointed at stays, the others fade.
  const faded = chart.locator('svg path[fill-opacity^="0.10"]');
  await row.hover();
  await expect(faded).toHaveCount(2);
  await page.getByRole("heading", { name: "Results", exact: true }).first().hover();
  await expect(faded).toHaveCount(0);
  await expect(row).not.toHaveAttribute("data-lit");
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

test("a run cancelled part way offers the results of its finished repeat runs (issue 813)", async ({
  page,
  service,
}) => {
  const model = example("examples", "coffee_shop.json");
  const [experiment] = model.experiments as Record<string, unknown>[];
  if (experiment) Object.assign(experiment, { length: "1500 h", replications: 500 });
  await openProject(page, service, "Cancelled coffee shop", model);
  await run(page);
  await expect(page.locator(".progress-text")).toContainText(/replication [1-9]\d* of 500/, {
    timeout: 60_000,
  });
  await page.getByRole("button", { name: "Cancel run" }).click();
  await expect(page.locator(".state-badge")).toHaveText("Cancelled", { timeout: 60_000 });
  await expect(page.getByText(/of 500 repeat runs that had finished are on Results/)).toBeVisible();
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.getByText(/^This run was stopped before its end\./)).toBeVisible();
  await expect(page.getByText(/Standard, stopped early: \d+ of 500 replications/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Key numbers" })).toBeVisible();
});

test("two options share one table, below the chart, and the document stays put (issue 593)", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const model = example("examples", "coffee_shop.json") as {
    experiments: Record<string, unknown>[];
  };
  const [experiment] = model.experiments;
  if (experiment === undefined) throw new Error("The coffee shop has no experiment.");
  delete experiment.search;
  experiment.scenarios = [
    { id: "today", set: { tills: 1 } },
    { id: "two_tills", set: { tills: 2 } },
  ];
  await openProject(page, service, "Two options", model);
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const chart = page.getByRole("img", { name: /^Busy share by component/ });
  await expect(chart).toBeInViewport();
  const table = page.getByRole("table", { name: /^The average of each measure/ });
  await expect(table.getByRole("columnheader")).toHaveText([
    "Measure",
    /^today30 repeat runs$/,
    /^two_tills30 repeat runs$/,
    "Difference: two_tills from today",
  ]);
  await expect(table.getByRole("row", { name: /^till: average wait/ })).toContainText("told apart");
  await expect(table.getByRole("row", { name: /availability/ })).toHaveCount(0);
  await page.getByRole("button", { name: /^Show all \d+ measures$/ }).click();
  await expect(table.getByRole("row", { name: /availability/ })).toContainText("the same");
  // Hidden words placed far down the page do not stretch the document below it.
  const extra = await page.evaluate(
    () => document.documentElement.scrollHeight - document.documentElement.clientHeight,
  );
  expect(extra).toBe(0);
});

test("the arrow keys scroll a table of many options, its measures staying in sight (issue 593)", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1000, height: 800 });
  const model = example("examples", "coffee_shop.json") as {
    experiments: Record<string, unknown>[];
  };
  const [experiment] = model.experiments;
  if (experiment === undefined) throw new Error("The coffee shop has no experiment.");
  delete experiment.search;
  experiment.scenarios = [1, 2, 3, 4, 5].map((tills) => ({
    id: `a_long_option_name_${tills}`,
    set: { tills },
  }));
  await openProject(page, service, "Five options", model);
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const box = page.getByRole("region", { name: "Key numbers of each option" });
  await box.focus();
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => box.evaluate((element) => element.scrollLeft)).toBeGreaterThan(0);
  const measure = box.getByRole("rowheader", { name: "till: average wait" });
  const [inBox, inRow] = [await box.boundingBox(), await measure.boundingBox()];
  expect(inRow?.x).toBeCloseTo(inBox?.x ?? -1, 0);
});

test("each repeat run is a dot, and the range narrows to the key number's (issue 269)", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const model = example("examples", "coffee_shop.json") as {
    experiments: Record<string, unknown>[];
  };
  const [experiment] = model.experiments;
  if (experiment === undefined) throw new Error("The coffee shop has no experiment.");
  delete experiment.search;
  experiment.scenarios = [
    { id: "today", set: { tills: 1 } },
    { id: "two_tills", set: { tills: 2 } },
  ];
  await openProject(page, service, "Repeat runs", model);
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const measure = "till: average wait";
  await page.getByRole("combobox", { name: "Measure", exact: true }).selectOption(measure);
  const strip = page.getByRole("img", { name: `Each repeat run: ${measure}` });
  await strip.scrollIntoViewIfNeeded();
  // 30 dots for each option, and its average and range.
  await expect(strip.locator("svg path[fill-opacity='0.55']")).toHaveCount(60);
  await page.getByRole("button", { name: `Show as table: Each repeat run: ${measure}` }).click();
  const runs = page.getByRole("table", { name: `Each repeat run: ${measure}` });
  await expect(runs.getByRole("row")).toHaveCount(32);

  const title = `How the likely range narrows: ${measure}`;
  await expect(page.getByRole("img", { name: title })).toBeVisible();
  await page.getByRole("button", { name: `Show as table: ${title}` }).click();
  const last = page.getByRole("table", { name: title }).getByRole("row").last();
  await expect(last.getByRole("rowheader")).toHaveText("30");
  const key = page
    .getByRole("table", { name: /^The average of each measure/ })
    .getByRole("row", { name: new RegExp(`^${measure}`) });
  for (const at of [0, 1]) {
    const shown = (await key.getByRole("cell").nth(at).textContent()) ?? "";
    await expect(last.getByRole("cell").nth(at)).toHaveText(shown.trim());
  }
});

/** The blocks that the answer card lies over. */
const under = (page: Page) =>
  page.evaluate(() => {
    const top = document.querySelector(".answer-card")?.getBoundingClientRect().top ?? 0;
    return [...document.querySelectorAll<HTMLElement>(".react-flow__node")]
      .filter((node) => node.getBoundingClientRect().bottom > top + 1)
      .map((node) => node.dataset.id);
  });

test("the canvas shows the last run on its blocks, and says when the model has changed (issue 269)", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const model = example("examples", "three_machine_line.json");
  const pid = await openProject(page, service, "Marks of a run", model);
  await expect(page.locator(".answer-card")).toHaveCount(0);
  await run(page);
  await done(page);
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/canvas/${pid}`);
  const weld = page.locator('.react-flow__node[data-id="weld"]');
  await expect(weld.locator(".block-ran")).toHaveText(/^90%average wait 15.7 minBottleneck$/);
  await expect(page.locator('.react-flow__node[data-id="exit"]')).toContainText(/[\d,]+ went out/);
  // The marks stand inside the block (#1064), which is drawn as large as the design system says.
  const inside = await weld.evaluate((node) => {
    const zoom = new DOMMatrix(getComputedStyle(node.parentElement as Element).transform).a;
    const box = node.getBoundingClientRect();
    const out = [...node.querySelectorAll(".block-ran > :not(.ran-tag)")].filter((mark) => {
      const at = mark.getBoundingClientRect();
      return at.left < box.left || at.right > box.right || at.bottom > box.bottom;
    });
    return { out: out.length, width: box.width / zoom, height: box.height / zoom };
  });
  expect(inside.out).toBe(0);
  expect(inside.width).toBeCloseTo(211.2, 0);
  expect(inside.height).toBeCloseTo(96, 0);
  // The pointer on it moves nothing in it.
  const places = () =>
    weld.evaluate((node) =>
      [node, ...node.querySelectorAll(".block-text, .ran-busy, .ran-wait")].map((part) => {
        const { x, y, width, height } = part.getBoundingClientRect();
        return [x, y, width, height];
      }),
    );
  const before = await places();
  await weld.hover();
  expect(await places()).toEqual(before);
  await expect(weld).toHaveAccessibleName(
    /in the last run, busy 90.1%, average wait 15.7 min, the bottleneck$/,
  );
  const bar = page.locator(".answer-card");
  await expect(bar).toContainText("Run of");
  // The card gives the headline that Results gives (#1064), clear of every block.
  const told = await bar.getByRole("heading").innerText();
  await expect.poll(() => under(page)).toEqual([]);
  await page.screenshot({ path: test.info().outputPath("after-run.png") });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  const changed = structuredClone(model) as { components: Record<string, unknown>[] };
  const target = changed.components.find(({ id }) => id === "weld");
  if (target === undefined) throw new Error("The line has no weld station.");
  target.params = { ...(target.params as object), capacity: 2 };
  expect((await service.api("PUT", `/v1/projects/${pid}/model`, changed)).status).toBe(200);
  await expect(bar).toContainText("The model has changed since the run of");
  await expect(weld).toHaveAccessibleName(/in the last run, before the model changed, busy 90.1%/);
  await page.screenshot({ path: test.info().outputPath("after-run-old.png") });

  await page.getByRole("button", { name: "Hide the run" }).click();
  await expect(page.locator(".block-ran")).toHaveCount(0);
  await page.getByRole("button", { name: "Show the last run" }).click();
  await expect(weld.locator(".block-ran")).toBeVisible();
  await bar.getByRole("button", { name: "See all results" }).click();
  await expect(page.locator(".headline-card")).toHaveText(told);
});

test("the report of a model over time has its chart over time (issue 270)", async ({
  page,
  service,
}) => {
  const drug = example("templates", "drug_infusion", "model.json");
  await openProject(page, service, "Drug infusion", drug);
  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const pdf = await saved(page, "Export PDF");
  const pages = await readPdf(readFileSync(pdf.path));
  // The three stocks on one chart, on the screen and in the report (issue 595).
  const together = "bag, body and eliminated over time";
  expect(pages[0]?.text).toContain(together);
  const charts = page.locator(".result-chart .subheading");
  await expect(charts.first()).toHaveText(together);
  await expect(
    page.getByRole("img", { name: `${together}. Show as table gives the numbers.` }),
  ).toBeVisible();
  await page.getByRole("button", { name: `Show as table: ${together}` }).click();
  const last = page.getByRole("table", { name: together }).getByRole("row").last();
  await expect(last).toHaveText("252050430");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  expect(pages[0]?.pictures).toHaveLength(1);
  const told = pages.map(({ text }) => text).join(" ");
  expect(told).toContain("infusion_rate 10 any not given");

  // A refusal is said in the report, not passed over.
  const issue = { code: "E185", message: "Other files are being read." };
  await page.route(/tables\/timeseries/, (route) =>
    route.fulfill({ status: 503, json: { error: issue, issues: [] } }),
  );
  const without = await saved(page, "Export PDF");
  const plain = await readPdf(readFileSync(without.path));
  expect(plain[0]?.pictures).toHaveLength(0);
  expect(plain.map(({ text }) => text).join(" ")).toContain(
    "The values over time could not be read, so their chart is not here.",
  );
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
  await expect(
    page.getByText(/The goal is the most 45 chairs \+ 80 tables\. This plan reaches 2,200\./),
  ).toBeVisible();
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

/** A transport plan of 16 warehouses and 50 customers: 800 decisions, at most 65 not at 0. */
function network(): Record<string, unknown> {
  const sources = Array.from({ length: 16 }, (_, at) => `w${at + 1}`);
  const customers = Array.from({ length: 50 }, (_, at) => `c${at + 1}`);
  const cost = Object.fromEntries(
    sources.map((w, i) => [
      w,
      Object.fromEntries(customers.map((c, j) => [c, 1 + ((7 * i + 11 * j) % 23) + i / 16])),
    ]),
  );
  return {
    format_version: "0.2",
    meta: { name: "Network" },
    domain: "optimization",
    sets: { o: sources, d: customers },
    tables: { cost: { over: ["o", "d"], values: cost } },
    variables: [{ id: "ship", type: "continuous", lower: 0, over: ["o", "d"] }],
    objective: {
      sense: "minimize",
      terms: [{ variable: "ship", coefficient: { $table: "cost" } }],
    },
    constraints: [
      { id: "supply", for: ["o"], terms: [{ variable: "ship" }], op: "<=", rhs: 400 },
      { id: "demand", for: ["d"], terms: [{ variable: "ship" }], op: ">=", rhs: 100.125 },
    ],
  };
}

test("a plan of 800 decisions is read on a short page (issue 693)", async ({ page, service }) => {
  await openProject(page, service, "Network", network());
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toHaveText(
    /^The best plan reaches a goal of [\d,.]+; no other plan within these limits does better, for the rules as entered\.$/,
  );
  // Every customer takes the same, so those left out are not smaller.
  await expect(
    page.getByText(/^Drawn: 16 of the largest decisions\. Left out: \d+ no larger and \d+ at 0\.$/),
  ).toBeVisible();
  // It was 26,189 px for as many decisions; each table now holds a page of rows.
  const height = await page
    .locator(".results-screen")
    .evaluate((screen) => screen.getBoundingClientRect().height);
  expect(height).toBeLessThan(3_200);

  await page.getByRole("button", { name: "Show all 800" }).click();
  await page.getByRole("searchbox", { name: "Filter decisions" }).fill("w16,");
  await expect(page.getByRole("rowheader", { name: "ship[w16,c1]", exact: true })).toBeVisible();
  await expect(page.getByText("1 to 25 of 50 decisions match")).toBeVisible();
  await page.getByRole("button", { name: "Next decisions" }).click();
  await expect(page.getByRole("rowheader", { name: "ship[w16,c50]" })).toBeVisible();
  // The charts' cards are the raised level on the page's canvas (design system "Elevation").
  await expect(page.locator(".result-chart")).not.toHaveCSS("box-shadow", "none");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("a plan of a trade-off is chosen by its point or its row (issue 1026)", async ({
  page,
  service,
}) => {
  const model = example("examples", "walkthrough", "trade-off", "model.json");
  await openProject(page, service, "Two goals", model);
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  const plan = page.getByRole("heading", { name: /for the main goal$|of the trade-off$/ });
  await expect(plan).toHaveText("The best plan for the main goal");
  // The front's worst main goal comes first: 3 of x and no y.
  await page.getByRole("button", { name: "Plan 1", exact: true }).click();
  await expect(plan).toHaveText("Plan 1 of the trade-off");
  await expect(page.getByRole("row", { name: /^x 3$/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /^second Yes 0/ })).toBeVisible();
  // Its last point is at the chart's top left: no x and 2 of y.
  const chart = page.getByRole("img", { name: /^The plans of the front/ });
  await chart.hover({ position: { x: 60, y: 40 } });
  await chart.click({ position: { x: 60, y: 40 } });
  await expect(plan).toHaveText("Plan 5 of the trade-off");
  await expect(page.getByRole("row", { name: /^y 2$/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /^first Yes 0/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /^second No 3/ })).toBeVisible();
  const axe = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(axe.violations).toEqual([]);
});

test("the headline is there while the tables are still read (issue 679)", async ({
  page,
  service,
}) => {
  let letGo = (): void => {};
  const held = new Promise<void>((resolve) => {
    letGo = resolve;
  });
  await page.route("**/tables/**", async (route) => {
    await held;
    await route.continue();
  });
  await openProject(page, service, "Shop", example("examples", "coffee_shop.json"));
  await run(page);
  await done(page);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toBeVisible();
  const wait = page.getByRole("rowheader", { name: "till: average wait" });
  await expect(wait).toBeVisible();
  await expect(page.getByText("Reading the repeat runs…")).toBeVisible();
  const before = await wait.boundingBox();
  letGo();
  await expect(page.getByRole("button", { name: /^Show all [\d,]+ values$/ })).toBeVisible();
  await expect(page.getByRole("img", { name: /^Over time/ })).toBeVisible();
  expect(await wait.boundingBox()).toEqual(before);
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

/** A dose between two steps of 1/4 d (W212), and one more unit of a station than its shift has
 * (W206): each run ends with a warning in its summary. */
function warned(): [string, Record<string, unknown>][] {
  const dose = "if_then_else(time < 1.3, 0, if_then_else(time < 1.35, 100, 0))";
  const pulse = {
    format_version: "0.17",
    meta: { name: "Dose" },
    domain: "system_dynamics",
    time_unit: "d",
    components: [
      { id: "level", type: "stock", params: { initial: "1" } },
      { id: "fill", type: "flow", params: { from: null, to: "level", rate: dose } },
    ],
    experiments: [{ id: "base", length: "3 d", time_step: "0.25 d" }],
  };
  const spare = example("examples", "coffee_shop.json") as {
    components: { id: string; type: string; params: Record<string, unknown> }[];
    experiments: Record<string, unknown>[];
  };
  const till = spare.components.find(({ type }) => type === "server");
  if (till === undefined) throw new Error("the coffee shop has no server");
  till.params.capacity = 2;
  spare.components.push({
    id: "shifts",
    type: "schedule",
    params: { target: till.id, period: "8 h", shifts: [{ start: "0 h", end: "8 h", capacity: 1 }] },
  });
  spare.experiments = [{ id: "base", length: "8 h", warmup: "0 s", replications: 2 }];
  return [
    ["W212", pulse],
    ["W206", spare],
  ];
}

for (const [code, model] of warned()) {
  test(`every warning of a run is on Results and in the side panel: ${code}`, async ({
    page,
    service,
  }) => {
    const pid = await openProject(page, service, code, model);
    const rid = await run(page);
    await done(page);
    const { summary } = (await service.api("GET", `/v1/runs/${rid}/summary`)).body as {
      summary: { warnings: { code: string; message: string }[] };
    };
    expect(summary.warnings.map((warning) => warning.code)).toContain(code);
    await page.getByRole("button", { name: "See the results" }).click();
    const warnings = page.getByRole("region", { name: "Warnings of this run" });
    for (const { message } of summary.warnings) await expect(warnings).toContainText(message);
    await expect(page.locator(".headline-card")).toContainText(
      code === "W212" ? "this run gives no answer yet" : /./,
    );
    const scan = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(scan.violations).toEqual([]);
    await page.evaluate((hash) => {
      window.location.hash = hash;
    }, `#/canvas/${pid}`);
    await showModel(page);
    const about = page.locator(".model-about");
    for (const { message } of summary.warnings) await expect(about).toContainText(message);
  });
}
