/**
 * The Calculators screen against a real service and the built interface (issue 783): every
 * calculator the service lists opens on its worked example and answers it; a problem shows at
 * its field; the screen meets WCAG 2.2 AA in both themes.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { made } from "./made";
import type { Service } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function open(page: Page, service: Service, textSize = 100): Promise<void> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: textSize },
  });
  await page.goto(service.url);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Calculators" })
    .click();
  await expect(page.getByRole("heading", { name: "Calculators", level: 1 })).toBeVisible();
}

const choose = (page: Page, title: string) =>
  page
    .getByRole("navigation", { name: "Calculators" })
    .getByRole("button", { name: title, exact: true })
    .click();

test("every calculator answers its published worked example", async ({ page, service }) => {
  test.setTimeout(120_000);
  await open(page, service);
  const { body } = await service.api("GET", "/v1/calculators");
  const calculators = body as { kind: string; title: string }[];
  expect(calculators.length).toBeGreaterThanOrEqual(20);
  for (const { title } of calculators) {
    await choose(page, title);
    await expect(page.getByRole("heading", { name: title, level: 2 })).toBeVisible();
    await page.getByRole("button", { name: "Calculate" }).click();
    // A calculator that wraps an engine has 20 s.
    await expect(page.getByRole("region", { name: "Answer" })).toBeVisible({ timeout: 25_000 });
    await expect(page.getByRole("region", { name: "Source" })).toBeVisible();
  }
});

test("a problem shows at its field, and the corrected form answers", async ({ page, service }) => {
  await open(page, service);
  await choose(page, "Economic order quantity");
  const demand = page.getByRole("textbox", { name: "Demand per period" });
  await demand.fill("a few");
  // One number of the example is varied: its others are put back (issue 1031).
  await page.getByRole("button", { name: "Put them back" }).click();
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(demand).toHaveAccessibleDescription(/must be a number/);
  await demand.fill("1300");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("region", { name: "Answer" })).toContainText("304.047");

  // A row's cell, in a calculator with lists.
  await choose(page, "Fault tree");
  await page.getByRole("button", { name: "Add a row to Basic events" }).click();
  await page.getByRole("button", { name: "Put them back" }).click();
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("textbox", { name: "Name 7" })).toHaveAccessibleDescription(/needs/);
});

test("typed numbers stay apart from the example, outlast a look at Home, and copy with the answer (issue 1031)", async ({
  page,
  service,
}) => {
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await open(page, service);
  await choose(page, "Economic order quantity");
  const demand = page.getByRole("textbox", { name: "Demand per period" });
  const line = page.getByText(/^These are the published worked example's inputs/);
  await expect(line).toBeVisible();
  const at = (await demand.boundingBox())?.y;
  await demand.fill("2600");
  await expect(page.getByText(/other inputs were cleared/)).toBeVisible();
  expect((await demand.boundingBox())?.y).toBe(at);
  await expect(page.getByRole("textbox", { name: "Holding cost" })).toHaveValue("");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Put them back" }).click();
  await page.getByRole("button", { name: "Calculate" }).click();
  await page.getByRole("button", { name: "Copy the answer" }).click();
  await expect(page.getByText("Copied, with its inputs and source.")).toBeVisible();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toMatch(
    /^Economic order quantity\n\nInputs \(the published worked example, changed\)/,
  );
  expect(copied).toMatch(/Demand per period[^\n]*\t2600\n/);
  expect(copied).toContain("\nSource\nFormula\t");
  const screens = page.getByRole("navigation", { name: "Screens" });
  await screens.getByRole("button", { name: "Home" }).click();
  await expect(demand).toHaveCount(0);
  await screens.getByRole("button", { name: "Calculators" }).click();
  await expect(demand).toHaveValue("2600");
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible();
});

test("a problem of a whole row reads across, not one letter to a line", async ({
  page,
  service,
}) => {
  await open(page, service);
  await choose(page, "Reliability block diagram");
  await page.getByRole("textbox", { name: "Reliability 1" }).fill("");
  await page.getByRole("button", { name: "Put them back" }).click();
  await page.getByRole("button", { name: "Calculate" }).click();
  const message = page.getByText("needs a 'reliability', or both");
  await expect(message).toBeVisible();
  expect((await message.boundingBox())?.width).toBeGreaterThan(130);
});

test("groups come from a file, divided by a column, and the answer names them", async ({
  page,
  service,
}) => {
  await open(page, service);
  await choose(page, "Compare groups");
  const rows = Array.from({ length: 24 }, (_, at) =>
    at === 5 ? "old," : `${at % 2 === 0 ? "new" : "old"},${(at % 2 === 0 ? 20 : 30) + (at % 5)}`,
  );
  rows.push(",25"); // no line is named beside it
  await page.getByLabel("CSV, Excel or Parquet file").setInputFiles({
    name: "times.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`line,minutes\n${rows.join("\n")}\n`),
  });
  // How it was split can be changed, though it gave columns.
  await expect(page.getByRole("combobox", { name: "Delimiter" })).toBeVisible();
  await page.getByRole("checkbox", { name: "minutes" }).check();
  await page.getByLabel("Divide it by the column").selectOption("line");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Fill the form" }).click();
  await expect(
    page.getByText(
      "Filled in from 24 rows of times.csv. 1 empty cell and 1 number with no name beside it were left out",
    ),
  ).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Name 1" })).toHaveValue("new");
  await page.getByRole("button", { name: "Calculate" }).click();
  const answer = page.getByRole("region", { name: "Answer" });
  await expect(answer).toBeVisible({ timeout: 25_000 });
  await expect(answer).toContainText("What this does not show");
});

test("a workbook fills a regression by the keyboard, and a row with a gap leaves every list", async ({
  page,
  service,
}) => {
  await open(page, service);
  await choose(page, "Linear regression");
  await page.getByLabel("CSV, Excel or Parquet file").setInputFiles({
    name: "ovens.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: made([
      "from openpyxl import Workbook",
      "book = Workbook()",
      "book.active.append(['a note'])",
      "sheet = book.create_sheet('Log')",
      "sheet.append(['heat', 'speed', 'hardness'])",
      "for n in range(20):",
      "    sheet.append([n, None if n == 7 else n * n % 11, 3 * n + n * n % 7])",
      "book.save(out)",
    ]),
  });
  const worksheet = page.getByRole("combobox", { name: "Worksheet" });
  await worksheet.focus();
  await page.keyboard.press("L");
  await expect(page.getByText("ovens.xlsx: 20 rows in 3 columns")).toBeVisible();
  const outcome = page.getByRole("combobox", { name: "Outcome: the column" });
  await outcome.focus();
  await page.keyboard.press("h");
  await page.keyboard.press("h");
  await expect(outcome.locator("option:checked")).toHaveText("hardness");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Space");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Space");
  await expect(page.getByRole("checkbox", { name: "heat" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "speed" })).toBeChecked();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(
    page.getByText(
      "Filled in from 19 rows of ovens.xlsx. 1 row with an empty cell was left out, and what came after moved up.",
    ),
  ).toBeVisible();
  await page.getByRole("button", { name: "Calculate" }).click();
  const answer = page.getByRole("region", { name: "Answer" });
  await expect(answer).toBeVisible({ timeout: 25_000 });
  await expect(answer.getByRole("row", { name: /^speed/ })).toBeVisible();
});

test("a Parquet file fills a control chart's lists by the pointer", async ({ page, service }) => {
  await open(page, service);
  await choose(page, "Control chart of the share defective (p chart)");
  await page.getByLabel("CSV, Excel or Parquet file").setInputFiles({
    name: "samples.parquet",
    mimeType: "application/vnd.apache.parquet",
    buffer: made([
      "import pyarrow as pa, pyarrow.parquet as pq",
      "bad = [3, 4, None, 5, 2, 25, 4, 3]",
      "pq.write_table(pa.table({'bad': bad, 'checked': [50] * 8}), out)",
    ]),
  });
  await page.getByLabel("Defective pieces in each sample: the column").selectOption("bad");
  await page.getByLabel("Pieces inspected in each sample: the column").selectOption("checked");
  await page.getByRole("button", { name: "Fill the form" }).click();
  await expect(page.getByText("Filled in from 7 rows of samples.parquet. 1 row")).toBeVisible();
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("row", { name: /^Points that signal/ })).toContainText("5");
});

test("a control chart is drawn from a file, with a mark on the point that signals", async ({
  page,
  service,
}) => {
  await open(page, service);
  await choose(page, "Control chart of single measurements");
  const values = Array.from({ length: 30 }, (_, at) => (at === 20 ? 19 : 10 + (at % 3)));
  await page.getByLabel("CSV, Excel or Parquet file").setInputFiles({
    name: "widths.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`width\n${values.join("\n")}\n`),
  });
  await page.getByLabel("Measurements: the column").selectOption("width");
  await page.getByRole("button", { name: "Fill the form" }).click();
  await page.getByRole("button", { name: "Calculate" }).click();
  const chart = page.getByRole("img", { name: /^The chart, drawn/ });
  await expect(chart).toBeVisible();
  await expect(chart.locator("svg")).toContainText("Signals");
  await expect(page.getByRole("region", { name: "Answer" })).toContainText("Points that signal21");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

test("a wide answer meets WCAG 2.2 AA in a small window with large text", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 800, height: 600 });
  await open(page, service, 200);
  await choose(page, "Safety stock in a supply chain (guaranteed service)");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("region", { name: "Answer" })).toBeVisible({ timeout: 25_000 });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
});

for (const scheme of ["light", "dark"] as const) {
  test(`the forms and an answer meet WCAG 2.2 AA, in the ${scheme} theme`, async ({
    page,
    service,
  }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await open(page, service);
    for (const title of [
      "Human error probability (SPAR-H)",
      "Compare groups",
      "Control chart of the share defective (p chart)",
    ]) {
      await choose(page, title);
      await page.getByRole("button", { name: "Calculate" }).click();
      await expect(page.getByRole("region", { name: "Answer" })).toBeVisible({ timeout: 25_000 });
      expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
    }
  });
}
