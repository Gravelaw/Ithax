/**
 * The small layout faults the journeys found (issue 799), each held at 1280 x 800, where they
 * were seen, against a real service: a long name in its card, an error under Details inside the
 * window, whole words in the Blocks table, the Plan's lists in the screen's font, Undo in its
 * place while the texts beside it change, words beside an empty plan's warning, and the page's
 * own icon.
 */
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const NAME = "simulated_call_centre_with_a_name_that_is_long.csv";

async function open(page: Page, service: Service, body: Record<string, unknown>, screen: string) {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", ...body });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((to) => {
    window.location.hash = to;
  }, `#/${screen}/${pid}`);
  await expect(page.locator(".save-state")).toHaveText("Saved");
}

/** That no text or box in `card` is drawn past its sides, but in a table that scrolls. */
async function holds(card: Locator) {
  const past = await card.evaluate((box) => {
    const { left, right } = box.getBoundingClientRect();
    return [...box.querySelectorAll("*")]
      .filter((each) => each.closest(".table-wrap, .visually-hidden, .file-input") === null)
      .filter((each) => {
        const range = document.createRange();
        range.selectNodeContents(each);
        return [each.getBoundingClientRect(), range.getBoundingClientRect()].some(
          (at) => at.width > 0 && (at.left < left - 0.5 || at.right > right + 0.5),
        );
      })
      .map((each) => each.textContent);
  });
  expect(past).toEqual([]);
}

test("a long file name wraps inside its cards, and the page names its icon", async ({
  page,
  service,
}) => {
  const refused: string[] = [];
  page.on("response", (response) => {
    if (response.status() >= 400) refused.push(`${response.status()} ${response.url()}`);
  });
  await open(page, service, {}, "data");
  await page
    .locator("input.file-input")
    .setInputFiles({ name: NAME, mimeType: "text/csv", buffer: Buffer.from("minutes\n1\n2\n") });
  await expect(page.getByRole("heading", { name: NAME })).toBeVisible();
  await holds(page.locator(".screen-list"));
  await holds(page.locator(".data-main"));
  const icon = await page
    .locator('link[rel="icon"]')
    .evaluate((link: HTMLLinkElement) => link.href);
  expect(icon).toContain("/v1/ui/");
  const sent = await fetch(icon);
  expect([sent.status, sent.headers.get("content-type")]).toEqual([200, "image/png"]);
  expect(refused).toEqual([]);
});

test("Details holds its errors, its table keeps words whole, and Undo keeps its place", async ({
  page,
  service,
}) => {
  await open(page, service, { template: "coffee_shop" }, "canvas");
  const panel = page.locator(".side-panel");
  // A word is on one line: its text is one line high.
  const words = await panel.locator(".blocks-table .link, .blocks-table th:not(:last-child)").all();
  expect(words.length).toBeGreaterThan(5);
  for (const word of words) {
    const lines = await word.evaluate((each) => {
      const range = document.createRange();
      range.selectNodeContents(each);
      return new Set([...range.getClientRects()].map((box) => Math.round(box.top))).size;
    });
    expect(lines, (await word.textContent()) ?? "").toBe(1);
  }
  await holds(panel);
  const undo = page.getByRole("button", { name: /^Undo/ });
  const before = await undo.boundingBox();
  await page.locator('.react-flow__node[data-id="till"]').click();
  await page.getByRole("combobox", { name: "Distribution" }).first().selectOption("weibull");
  await expect(page.locator("#run-reason")).toContainText("2 settings to fill in");
  for (const [name, text] of [
    ["Scale", "2"],
    ["Shape", "abc"],
  ] as const) {
    await panel.getByRole("textbox", { name }).first().fill(text);
    await page.keyboard.press("Enter");
    await expect(page.locator(".save-state")).toHaveText("Saved");
  }
  await expect(page.locator("#run-reason")).toHaveText("1 error. Fix it to run.");
  await expect(panel.locator(".field-issue").first()).toBeVisible();
  await holds(panel.locator(".field-issues").first());
  expect((await undo.boundingBox())?.x).toBeCloseTo(before?.x ?? 0, 0);
});

test("an empty plan has a guide, and its lists the screen's font", async ({ page, service }) => {
  await open(page, service, { domain: "optimization" }, "canvas");
  await expect(page.getByRole("note", { name: "An empty plan" })).toBeVisible();
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await page.getByRole("button", { name: "Add decision" }).click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  const fonts = await page
    .locator("body, .plan-main :is(select, input):not(.mono)")
    .evaluateAll((all) => [...new Set(all.map((each) => getComputedStyle(each).fontFamily))]);
  expect(fonts).toHaveLength(1);
});

test("a plan's Experiment screen keeps its heading and its button on one line", async ({
  page,
  service,
}) => {
  await open(page, service, { domain: "optimization" }, "experiment");
  const screen = page.locator(".plan-experiment");
  for (const part of [
    screen.getByRole("heading", { name: "Study" }),
    screen.getByRole("button", { name: "Go to the model" }),
  ]) {
    const lines = await part.evaluate((each) => {
      const range = document.createRange();
      range.selectNodeContents(each);
      return new Set([...range.getClientRects()].map(({ top }) => Math.round(top))).size;
    });
    expect(lines).toBe(1);
  }
});
