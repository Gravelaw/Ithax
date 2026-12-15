/**
 * The Data screen against a real service (AKS-120).
 *
 * On a coffee shop project, a CSV file is imported through the file picker, its number
 * column is given its unit (minutes), the column is fitted, the histogram is drawn with the
 * best candidate's curve and shown as a table, and the best candidate is used for the
 * till's service time after the waiting question; the column itself is then used, as it
 * is, for the arrivals' interarrival time. The saved model holds exactly what the service's
 * fit returned and the `empirical` `data` reference, and validates with no issues. Only
 * documented routes are used, and the screen meets WCAG 2.2 AA.
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { python } from "./service";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const coffeeShop = JSON.parse(
  readFileSync(join(REPOSITORY, "examples", "coffee_shop.json"), "utf8"),
) as Record<string, unknown>;

/** 200 service times in minutes: the quantiles of an exponential of mean 1.5 (no randomness). */
function serviceTimes(): string {
  const rows = ["day,service_min"];
  for (let index = 0; index < 200; index += 1) {
    const quantile = -1.5 * Math.log(1 - (index + 0.5) / 200);
    rows.push(`${index % 5 === 0 ? "Mon" : "Tue"},${quantile.toFixed(4)}`);
  }
  return `${rows.join("\n")}\n`;
}

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
}

interface Distribution {
  dist: string;
  [field: string]: unknown;
}

test("a CSV column is imported, fitted and used for a setting", async ({ page, service, sent }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Coffee shop" });
  const pid = (made.body as { id: string }).id;
  await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    edits: [
      { edit: "set_parameter", id: "tills", value: 1, type: "integer", min: 1, max: 5 },
      ...(coffeeShop.components as { id: string; type: string; params: unknown }[]).map(
        (component) => ({ edit: "add_component", ...component }),
      ),
      ...(coffeeShop.connections as { from: string; to: string }[]).map((connection) => ({
        edit: "connect",
        ...connection,
      })),
    ],
  });
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Coffee shop").click();
  await settled(page);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Data" })
    .click();
  await expect(page.getByText("No files imported yet.")).toBeVisible();
  const before = sent.length;

  // Import: the file picker, then the columns and the first rows.
  await page.locator("input[type=file]").setInputFiles({
    name: "service_times.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(serviceTimes()),
  });
  await expect(page.getByRole("heading", { name: "service_times.csv" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "service_min" })).toBeVisible();
  await expect(page.locator(".data-main tbody tr")).toHaveCount(2 + 10);
  // The unit: changed in the column index, the file not imported again.
  await page.getByRole("combobox", { name: "Unit of service_min" }).selectOption("min");
  await expect(page.getByRole("combobox", { name: "Unit of service_min" })).toHaveValue("min");
  const listed = (await service.api("GET", `/v1/projects/${pid}/data`)).body as {
    columns: { name: string; unit: string | null }[];
  }[];
  expect(listed[0]?.columns.find((item) => item.name === "service_min")?.unit).toBe("min");

  // Fit: the candidates best first, the histogram and its table.
  await page.getByRole("button", { name: "Fit a distribution" }).click();
  const fitted = (
    await service.api("POST", `/v1/projects/${pid}/data/service_times.csv/fit`, {
      column: "service_min",
    })
  ).body as {
    candidates: { distribution: Distribution }[];
    histogram: { counts: number[] };
  };
  const best = fitted.candidates[0]?.distribution as Distribution;
  await expect(page.getByRole("rowheader", { name: best.dist, exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /^Histogram of service_min/ })).toBeVisible();
  await expect(page.locator(".chart svg path").first()).toBeAttached();
  await page.getByRole("button", { name: "Show as table" }).click();
  await expect(page.locator(".fit-panel table").nth(1).locator("tbody tr")).toHaveCount(
    fitted.histogram.counts.length,
  );
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // Use for the till's service time: the waiting question first.
  const target = page.getByRole("combobox", { name: "Block setting" });
  await target.selectOption({ label: "till · service (a service or process time)" });
  await expect(page.getByText("Does this column include time spent waiting?")).toBeVisible();
  await expect(page.getByRole("button", { name: "Use it" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  await page.getByRole("radio", { name: "Not sure" }).check();
  await expect(page.getByRole("alert")).toContainText("counts the wait twice");
  await page.getByRole("radio", { name: "No", exact: true }).check();
  await page.getByRole("button", { name: "Use it", exact: true }).click();
  await settled(page);
  const afterFit = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: { components: { id: string; params: Record<string, unknown> }[] };
  };
  expect(afterFit.model.components.find((item) => item.id === "till")?.params.service).toEqual(
    best,
  );

  // The column as it is, for the arrivals: no question for an interarrival time.
  await target.selectOption({ label: "arrivals · interarrival" });
  await expect(page.getByText("Does this column include time spent waiting?")).toHaveCount(0);
  await page.getByRole("radio", { name: /Use the data as it is/ }).check();
  await page.getByRole("button", { name: "Use it", exact: true }).click();
  await settled(page);
  const afterData = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: { components: { id: string; params: Record<string, unknown> }[] };
  };
  expect(
    afterData.model.components.find((item) => item.id === "arrivals")?.params.interarrival,
  ).toEqual({ dist: "empirical", data: { file: "service_times.csv", column: "service_min" } });
  const checked = await service.api("POST", `/v1/projects/${pid}/validate`);
  expect((checked.body as { issues: unknown[] }).issues).toEqual([]);

  // Only the documented routes: the data routes, model edits and validation. The unit was
  // changed in the column index, the file imported once (issue 261).
  const data = `/v1/projects/${pid}/data`;
  const routes = sent.slice(before).map((request) => `${request.method} ${request.path}`);
  expect(routes.filter((request) => request === `POST ${data}`)).toHaveLength(1);
  expect(routes).toContain(`PATCH ${data}/service_times.csv`);
  for (const request of sent.slice(before)) {
    expect([
      `GET ${data}`,
      `POST ${data}`,
      `PATCH ${data}/service_times.csv`,
      `POST ${data}/service_times.csv/fit`,
      `POST /v1/projects/${pid}/model/edits`,
      `POST /v1/projects/${pid}/validate`,
      `GET /v1/projects/${pid}/model`,
    ]).toContain(`${request.method} ${request.path}`);
  }
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("the service's refusal of a file is shown as its issue", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await service.api("POST", "/v1/projects", { name: "Shop" });
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Shop").click();
  await settled(page);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Data" })
    .click();
  await page.locator("input[type=file]").setInputFiles({
    name: "bad.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("a,b\n1,2,3\n"),
  });
  await expect(page.getByRole("alert")).toContainText("E189");
  await expect(page.getByText("No files imported yet.")).toBeVisible();
});

test("a CSV saved by Excel on Windows is read after its encoding is chosen", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Café" });
  const pid = (made.body as { id: string }).id;
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Café").click();
  await settled(page);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Data" })
    .click();
  await expect(page.getByText("No files imported yet.")).toBeVisible();

  // Windows-1252, split at semicolons: not UTF-8, so the service asks for the encoding.
  const text = "café;minutes\nthé;1.5\ncrème;2\nthé;0.5\n";
  await page.locator("input[type=file]").setInputFiles({
    name: "orders.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(text, "latin1"),
  });
  await expect(page.getByRole("alert")).toContainText("E189");
  const choice = page.getByRole("group", { name: "Read orders.csv as" });
  await choice.getByRole("combobox", { name: "Encoding" }).selectOption("windows-1252");

  // Read again: the letters are right, and the semicolon was found.
  await expect(page.getByRole("heading", { name: "orders.csv" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "café" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "crème" })).toBeVisible();
  const readAs = page.getByRole("group", { name: "Read as" });
  await expect(readAs.getByRole("combobox", { name: "Encoding" })).toHaveValue("windows-1252");
  await expect(readAs.getByRole("combobox", { name: "Delimiter" })).toHaveValue(";");

  // A unit change keeps the encoding and the delimiter.
  await page.getByRole("combobox", { name: "Unit of minutes" }).selectOption("min");
  await expect(page.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("min");
  const listed = (await service.api("GET", `/v1/projects/${pid}/data`)).body as {
    encoding: string | null;
    delimiter: string | null;
    columns: { name: string; unit: string | null }[];
  }[];
  expect([listed[0]?.encoding, listed[0]?.delimiter]).toEqual(["windows-1252", ";"]);
  expect(listed[0]?.columns.find((item) => item.name === "minutes")?.unit).toBe("min");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

/** A workbook of two worksheets, "Notes" first, made by openpyxl as Excel would save it. */
function twoSheets(): Buffer {
  const script = [
    "import base64, io, sys",
    "from openpyxl import Workbook",
    "book = Workbook()",
    "notes = book.active",
    "notes.title = 'Notes'",
    "notes.append(['note'])",
    "notes.append(['measured at the till'])",
    "log = book.create_sheet('Log')",
    "log.append(['minutes'])",
    "for value in (1.5, 2, 0.5): log.append([value])",
    "out = io.BytesIO()",
    "book.save(out)",
    "sys.stdout.write(base64.b64encode(out.getvalue()).decode())",
  ].join("\n");
  return Buffer.from(execFileSync(python(), ["-c", script], { encoding: "utf8" }), "base64");
}

test("a workbook is read again from the worksheet chosen (issue 260)", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Till log" });
  const pid = (made.body as { id: string }).id;
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Till log").click();
  await settled(page);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Data" })
    .click();
  await expect(page.getByText("No files imported yet.")).toBeVisible();
  await page.locator("input[type=file]").setInputFiles({
    name: "till.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: twoSheets(),
  });

  // The first worksheet is read; the others are offered.
  await expect(page.getByRole("heading", { name: "till.xlsx" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "note" })).toBeVisible();
  const sheet = page.getByRole("group", { name: "Read from" }).getByRole("combobox", {
    name: "Worksheet",
  });
  await expect(sheet).toHaveValue("Notes");
  await sheet.selectOption("Log");

  await expect(page.getByRole("rowheader", { name: "minutes" })).toBeVisible();
  await expect(sheet).toHaveValue("Log");
  const listed = (await service.api("GET", `/v1/projects/${pid}/data`)).body as {
    sheet: string | null;
    rows: number;
  }[];
  expect([listed[0]?.sheet, listed[0]?.rows]).toEqual(["Log", 3]);
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("a second window lists a file imported in the first without reloading", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await service.api("POST", "/v1/projects", { name: "Shared" });
  const open = async (window: Page) => {
    await window.goto(service.url);
    await window.getByRole("region", { name: "Recent projects" }).getByText("Shared").click();
    await settled(window);
    await window
      .getByRole("navigation", { name: "Screens" })
      .getByRole("button", { name: "Data" })
      .click();
    await expect(window.getByText("No files imported yet.")).toBeVisible();
  };
  const second = await page.context().newPage();
  await open(page);
  await open(second);

  await page.locator("input[type=file]").setInputFiles({
    name: "gaps.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("gap\n1.5\n2\n"),
  });
  await expect(page.getByRole("heading", { name: "gaps.csv" })).toBeVisible();
  // The second window was not reloaded: the data event brought the file.
  await expect(second.getByRole("heading", { name: "gaps.csv" })).toBeVisible();
  await page.getByRole("button", { name: "Remove gaps.csv" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(second.getByText("No files imported yet.")).toBeVisible();
  await second.close();
});
