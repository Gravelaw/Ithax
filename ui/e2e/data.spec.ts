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
import { python, type Service } from "./service";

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
  await page.locator("input.file-input").setInputFiles({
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
  // Pointing at the second bar says it in words and lights its row (issue 713).
  const chart = page.getByRole("img", { name: /^Histogram of service_min/ });
  const bars = chart.locator('svg path[fill]:not([fill="none"]):not([fill="transparent"])');
  const second = page.locator(".fit-panel table").nth(1).locator("tbody tr").nth(1);
  const count = fitted.histogram.counts[1] ?? 0;
  await bars.nth(1).hover();
  await expect(chart).toContainText(`Your data: ${count} value`);
  await expect(second).toHaveAttribute("data-lit", "true");
  await page.getByRole("heading", { name: "service_times.csv" }).hover();
  await expect(second).not.toHaveAttribute("data-lit");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // Use for the till's service time: the waiting question first.
  const target = page.getByRole("combobox", { name: "Block setting" });
  await target.selectOption({ label: "till · service (a service or process time)" });
  await expect(page.getByText("Does this column include time spent waiting?")).toBeVisible();
  // Its answers stand inside its card, under it, at both sizes (issue 797).
  for (const size of [
    { width: 1440, height: 900 },
    { width: 1280, height: 800 },
  ]) {
    await page.setViewportSize(size);
    const card = await page.locator(".waiting-question").boundingBox();
    const question = await page.locator(".waiting-question legend").boundingBox();
    const answers = await page.locator(".waiting-question label").all();
    expect(answers).toHaveLength(3);
    for (const answer of answers) {
      const box = await answer.boundingBox();
      if (card === null || question === null || box === null) throw new Error("not on the screen");
      expect(box.x).toBeGreaterThanOrEqual(card.x);
      expect(box.x + box.width).toBeLessThanOrEqual(card.x + card.width);
      expect(box.y).toBeGreaterThanOrEqual(question.y + question.height);
      expect(box.y + box.height).toBeLessThanOrEqual(card.y + card.height);
    }
  }
  await expect(page.getByRole("button", { name: "Use it" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  await page.getByRole("radio", { name: "Not sure" }).check();
  await expect(page.getByRole("alert")).toContainText("counts the wait twice");
  await page.getByRole("radio", { name: "No", exact: true }).check();
  await page.getByRole("button", { name: "Use it", exact: true }).click();
  await settled(page);
  // What was set is said in view, where Use it was pressed.
  const said = page.getByText(/^Set service of till to /);
  await expect(said).toBeInViewport({ ratio: 1 });
  await expect(said).not.toContainText(/\d\.\d{4}/);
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
  await page.locator("input.file-input").setInputFiles({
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
  await page.locator("input.file-input").setInputFiles({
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

/** The bytes `script` writes to `out`, a `BytesIO`: a file made by the Python the service runs on. */
function made(script: string[]): Buffer {
  const whole = [
    "import base64, io, sys",
    "out = io.BytesIO()",
    ...script,
    "sys.stdout.write(base64.b64encode(out.getvalue()).decode())",
  ].join("\n");
  return Buffer.from(execFileSync(python(), ["-c", whole], { encoding: "utf8" }), "base64");
}

/** A workbook of two worksheets, "Notes" first, made by openpyxl as Excel would save it. */
function twoSheets(): Buffer {
  return made([
    "from openpyxl import Workbook",
    "book = Workbook()",
    "notes = book.active",
    "notes.title = 'Notes'",
    "notes.append(['note'])",
    "notes.append(['measured at the till'])",
    "log = book.create_sheet('Log')",
    "log.append(['minutes'])",
    "for value in (1.5, 2, 0.5): log.append([value])",
    "book.save(out)",
  ]);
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
  await page.locator("input.file-input").setInputFiles({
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

  await page.locator("input.file-input").setInputFiles({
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

/** Opens the Data screen of a new project and gives the project's id. */
async function openData(page: Page, service: Service): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const project = await service.api("POST", "/v1/projects", { name: "Shop" });
  await page.goto(service.url);
  await page.getByRole("region", { name: "Recent projects" }).getByText("Shop").click();
  await settled(page);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Data" })
    .click();
  await expect(page.getByText("No files imported yet.")).toBeVisible();
  return (project.body as { id: string }).id;
}

test("a Parquet file is imported through the file picker and fitted (issue 650)", async ({
  page,
  service,
}) => {
  const pid = await openData(page, service);
  await page.locator("input.file-input").setInputFiles({
    name: "gaps.parquet",
    mimeType: "application/vnd.apache.parquet",
    buffer: made([
      "import pyarrow as pa, pyarrow.parquet as pq",
      "gaps = [0.5 + 0.01 * n for n in range(200)]",
      "pq.write_table(pa.table({'gap': gaps, 'day': ['Mon', 'Tue'] * 100}), out)",
    ]),
  });
  await expect(page.getByRole("heading", { name: "gaps.parquet" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "gap" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Tue" }).first()).toBeVisible();
  const listed = (await service.api("GET", `/v1/projects/${pid}/data`)).body as {
    format: string;
    rows: number;
    columns: { name: string; type: string }[];
  }[];
  expect(listed).toMatchObject([
    {
      format: "parquet",
      rows: 200,
      columns: [
        { name: "gap", type: "number" },
        { name: "day", type: "text" },
      ],
    },
  ]);
  await page.getByRole("combobox", { name: "Unit of gap" }).selectOption("min");
  await page.getByRole("button", { name: "Fit a distribution" }).click();
  await expect(page.getByRole("img", { name: /^Histogram of gap/ })).toBeVisible();
});

test("on a slow link the progress bar moves until the whole file is sent (issue 651)", async ({
  page,
  service,
}) => {
  await openData(page, service);
  // Every state the page draws while it sends, in order: the bar's share, then "Reading …".
  await page.evaluate(() => {
    const seen: string[] = [];
    Object.assign(window, { seen });
    const look = () => {
      const bar = document.querySelector<HTMLProgressElement>(".sending progress");
      const status = [...document.querySelectorAll("[role=status]")];
      const reading = status.find((item) => item.textContent?.startsWith("Reading"));
      const now = bar ? String(bar.position) : (reading?.textContent ?? "");
      if (now !== "" && now !== seen.at(-1)) seen.push(now);
    };
    new MutationObserver(look).observe(document.body, {
      subtree: true,
      childList: true,
      attributes: true,
      characterData: true,
    });
  });
  // 1,000 kB at 1,000 kB/s: about a second.
  const link = await page.context().newCDPSession(page);
  await link.send("Network.enable");
  await link.send("Network.emulateNetworkConditions", {
    offline: false,
    latency: 0,
    downloadThroughput: -1,
    uploadThroughput: 1_000_000,
  });
  await page.locator("input.file-input").setInputFiles({
    name: "notes.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`note\n${`${"x".repeat(9_999)}\n`.repeat(100)}`),
  });
  await expect(page.getByRole("heading", { name: "notes.csv" })).toBeVisible();
  const seen = await page.evaluate(() => (window as unknown as { seen: string[] }).seen);
  // "Reading …" is drawn only once every byte is sent, and it is the last thing drawn.
  expect(seen.at(-1)).toBe("Reading notes.csv…");
  const shares = seen.slice(0, -1).map(Number);
  expect(shares).toEqual([...shares].sort((one, other) => one - other));
  expect(shares.filter((share) => share > 0 && share < 1).length).toBeGreaterThanOrEqual(3);
  await expect(page.locator(".sending")).toHaveCount(0);
});

/** A call centre's file: nine columns, the first of them the call's number (issue 694). */
function calls(): string {
  const rows = [
    "call_id,date,daily_caller,call_started,call_answered,call_ended,wait_length,service_length,meets_standard",
  ];
  for (let index = 0; index < 100; index += 1) {
    const quantile = (mean: number) => Math.round(-mean * Math.log(1 - (index + 0.5) / 100));
    const times = "8:00:20 AM,8:00:50 AM,8:10:12 AM";
    rows.push(
      `${index + 1},2021-12-01,${1 + (index % 9)},${times},${quantile(35)},${quantile(299)},true`,
    );
  }
  return `${rows.join("\n")}\n`;
}

for (const textSize of [100, 200]) {
  test(`the column to fit is chosen in sight, at ${textSize}% text (#694)`, async ({
    page,
    service,
  }) => {
    await service.api("PUT", "/v1/settings", {
      interface: { first_start_seen: true, text_size: textSize },
    });
    const made = await service.api("POST", "/v1/projects", {
      name: "Calls",
      template: "coffee_shop",
    });
    const pid = (made.body as { id: string }).id;
    await page.goto(service.url);
    await expect(page.locator("#home-heading")).toBeVisible();
    await page.evaluate(
      (hash) => {
        window.location.hash = hash;
      },
      `#/data/${encodeURIComponent(pid)}`,
    );
    await page.locator("input.file-input").setInputFiles({
      name: "calls.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(calls()),
    });
    await expect(page.getByRole("heading", { name: "calls.csv" })).toBeVisible();
    // Nothing of the columns table is out of sight, and no label meets its field.
    const table = page.getByRole("table", { name: "Columns" });
    const cut = await table.evaluate(
      (item) => item.scrollWidth - (item.parentElement?.clientWidth ?? 0),
    );
    expect(cut).toBeLessThanOrEqual(0);
    const readAs = page.getByRole("group", { name: "Read as" });
    const gaps = await readAs.evaluate((group) => {
      const card = (group.parentElement as HTMLElement).getBoundingClientRect();
      return [...group.querySelectorAll("select")].map((select) => {
        const label = select.labels[0]?.getBoundingClientRect() as DOMRect;
        const box = select.getBoundingClientRect();
        return { over: box.top - label.bottom, inside: card.right - box.right };
      });
    });
    expect(gaps).toHaveLength(2);
    for (const gap of gaps) {
      expect(gap.over).toBeGreaterThanOrEqual(4);
      expect(gap.inside).toBeGreaterThan(0);
    }
    // The call's number is passed over; a press in a row chooses its column.
    await expect(page.getByRole("radio", { name: "Fit call_id" })).not.toBeChecked();
    await page.getByRole("rowheader", { name: "service_length" }).click();
    await expect(page.getByRole("radio", { name: "Fit service_length" })).toBeChecked();
    // Its unit is asked for where it is missed, and the settings are then offered at once.
    await page.getByRole("button", { name: "Fit a distribution" }).click();
    await page.getByRole("combobox", { name: "What service_length is in" }).selectOption("s");
    const target = page.getByRole("combobox", { name: "Block setting" });
    await expect(target).toBeFocused();
    await target.selectOption({ label: "till · service (a service or process time)" });
    await page.getByRole("radio", { name: "Fit call_id" }).check();
    await expect(page.getByText(/looks like an id/)).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  });
}
