/**
 * A plan with many decisions (#796): its tables scroll in their own boxes with the names and the
 * header in view, the page does not scroll sideways, and the Diagram view cuts no name without
 * giving it and writes no coefficient over another.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { openPlan } from "./plans";

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun"];
const PRODUCTS = [1, 2, 3, 4, 5, 6, 7];

/** Seven products made, held and sold in each of six months, balanced in the last three: a
 * table wider and taller than the window, with no more fields than the test needs. */
function factory() {
  const each = MONTHS.flatMap((month) => PRODUCTS.map((product) => `prod_${product}_${month}`));
  return {
    variables: each.flatMap((name) =>
      ["make", "hold", "sell"].map((verb) => ({
        id: `${verb}_${name}`,
        type: "continuous",
        lower: 0,
      })),
    ),
    objective: {
      sense: "maximize",
      linear: Object.fromEntries(each.map((name) => [`sell_${name}`, 10])),
    },
    constraints: each.slice(-21).map((name) => ({
      id: `balance_${name}`,
      linear: { [`make_${name}`]: 1, [`sell_${name}`]: -1 },
      op: "==",
      rhs: 0,
    })),
  };
}

const INGOTS = ["ingot_1", "ingot_2", "ingot_3", "ingot_4", "alloy_1", "alloy_2", "alloy_3"];
const LONG = "molybdenum_in_the_finished_steel_at_most";
const row = (from: number) =>
  Object.fromEntries([...INGOTS, "scrap"].map((id, at) => [id, from + at / 100]));
const SCRAP = {
  variables: [...INGOTS, "scrap"].map((id) => ({ id, type: "continuous", lower: 0 })),
  objective: { sense: "minimize", linear: row(1750) },
  constraints: ["tons", "carbon", LONG].map((id, at) => ({
    id,
    linear: row(at),
    op: "<=",
    rhs: 25,
  })),
};

/** The parts of the page that scroll sideways, other than a table's or the diagram's box. */
const sideways = (page: Page) =>
  page.evaluate(() =>
    [document.documentElement, ...document.querySelectorAll("body, main, main *")]
      .filter((part) => part.scrollWidth > part.clientWidth + 1 && part.clientWidth > 0)
      .filter((part) => ["auto", "scroll"].includes(getComputedStyle(part).overflowX))
      .map((part) => part.className),
  );

test("a table of 126 decisions scrolls in its box, its names and header in view", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await openPlan(page, service, factory());
  const box = page.locator(".plan-box").nth(1);
  const last = page.getByRole("textbox", { name: "Limit of balance_prod_7_jun" });
  await last.focus();
  await expect(last).toBeInViewport({ ratio: 1 });
  const name = page.getByRole("textbox", { name: "Name of limit 21" });
  await expect(name).toBeInViewport({ ratio: 1 });
  await expect(box.locator("thead th").first()).toBeInViewport({ ratio: 1 });
  await expect(box.getByRole("columnheader", { name: "Limit", exact: true })).toBeInViewport({
    ratio: 1,
  });
  // The whole name can be read in its field, and in its tooltip.
  expect(await name.evaluate((field) => field.scrollWidth - field.clientWidth)).toBe(0);
  await expect(page.locator('[title="balance_prod_7_jun"]')).toHaveCount(1);
  expect(await sideways(page)).toEqual(["plan-box"]);

  // Back along the row: no cell takes the focus under the names.
  const cell = page.getByRole("textbox", {
    name: "Coefficient of hold_prod_1_feb in balance_prod_7_jun",
  });
  await cell.focus();
  const [at, names] = [
    await cell.boundingBox(),
    await name.locator("xpath=ancestor::td").boundingBox(),
  ];
  expect(at?.x).toBeGreaterThanOrEqual((names?.x ?? 0) + (names?.width ?? 0));
});

test("the diagram of eight decisions gives every name and keeps the coefficients apart", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await openPlan(page, service, SCRAP);
  await page.getByRole("button", { name: "Diagram" }).click();
  const labels = await page.locator(".plan-line-label").evaluateAll((all) =>
    all.map((label) => {
      const { left, right, top, bottom } = label.getBoundingClientRect();
      return { left, right, top, bottom };
    }),
  );
  expect(labels).toHaveLength(32);
  const over = labels.flatMap((a, at) =>
    labels
      .slice(at + 1)
      .filter((b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom),
  );
  expect(over).toEqual([]);
  // Each coefficient is inside its label.
  const outside = await page.locator(".plan-line-label").evaluateAll((all) =>
    all.filter((label) => {
      const text = label.nextElementSibling?.getBoundingClientRect().width ?? 0;
      return text > label.getBoundingClientRect().width;
    }),
  );
  expect(outside).toEqual([]);

  // A long name is cut, not the mark before it.
  const marks = await page
    .locator(".plan-card svg")
    .evaluateAll((all) => [...new Set(all.map((mark) => mark.getBoundingClientRect().width))]);
  expect(marks).toHaveLength(1);

  const whole = page.locator(".plan-card-whole");
  const card = page.getByRole("button", { name: new RegExp(`^${LONG}`) });
  await expect(whole).toHaveCount(0);
  await card.focus();
  await expect(whole).toContainText(LONG);
  await expect(whole).toContainText("2.07 × scrap ≤ 25");
  await page.keyboard.press("Escape");
  await expect(whole).toHaveCount(0);
  await page.getByRole("button", { name: /^Goal/ }).hover();
  await expect(whole).toContainText("1750.07 × scrap");
  expect(await sideways(page)).toEqual([]);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

/** Depots that ship to customers: a decision over sets, whose Name cell says more than its name. */
const DEPOTS = {
  sets: { depots: ["north", "south"], customers: ["park", "quay"] },
  variables: [
    { id: "open", type: "binary", over: ["depots"] },
    { id: "ship", type: "continuous", over: ["depots", "customers"], lower: 0 },
  ],
  objective: { sense: "minimize", terms: [{ variable: "ship" }, { variable: "open" }] },
  constraints: [
    { id: "supply", for: ["depots"], terms: [{ variable: "ship" }], op: "<=", rhs: 9 },
    { id: "demand", for: ["customers"], terms: [{ variable: "ship" }], op: ">=", rhs: 1 },
  ],
};

test("at 200% text a field that takes the focus from the keyboard is clear of the names", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await openPlan(page, service, DEPOTS, { text_size: 200 });
  const name = page
    .getByRole("textbox", { name: "Name of decision 2" })
    .locator("xpath=ancestor::td");
  const clear = async (field: Locator) => {
    await expect(field).toBeFocused();
    await expect(field).toBeInViewport({ ratio: 1 });
    // The scroll follows the focus by a frame.
    await expect
      .poll(async () => {
        const [at, names] = [await field.boundingBox(), await name.boundingBox()];
        return (at?.x ?? 0) - (names?.x ?? 0) - (names?.width ?? 0);
      })
      .toBeGreaterThanOrEqual(0);
  };
  await page.getByRole("button", { name: "Remove decision ship" }).focus();
  await page.keyboard.press("Shift+Tab");
  await clear(page.getByRole("checkbox", { name: "ship may also be 0" }));
  await page.keyboard.press("Shift+Tab");
  await clear(page.getByRole("textbox", { name: "Upper bound of ship" }));
  await page.keyboard.press("Shift+Tab");
  await clear(page.getByRole("textbox", { name: "Lower bound of ship" }));
  await page.keyboard.press("Shift+Tab");
  const kind = page.getByRole("combobox", { name: "Kind of ship" });
  await clear(kind);

  // Nor after a press in a field that had the focus, which gave no focus to follow.
  await page.keyboard.press("Tab");
  await page.getByRole("textbox", { name: "Lower bound of ship" }).click();
  await page
    .locator(".plan-box")
    .first()
    .evaluate((box) => {
      box.scrollLeft = box.scrollWidth;
    });
  await page.keyboard.press("Shift+Tab");
  await clear(kind);
});

for (const text_size of [100, 200]) {
  test(`the words a goal's card cuts are all read by keyboard and wheel at ${text_size}% text`, async ({
    page,
    service,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const ids = Array.from({ length: 90 }, (_, at) => `make_product_${at + 1}`);
    await openPlan(
      page,
      service,
      {
        variables: ids.map((id) => ({ id, type: "continuous", lower: 0 })),
        objective: { sense: "maximize", linear: Object.fromEntries(ids.map((id) => [id, 1750])) },
        constraints: [
          { id: "wood", linear: Object.fromEntries(ids.map((id) => [id, 2])), op: "<=", rhs: 400 },
        ],
      },
      { text_size },
    );
    await page.getByRole("button", { name: "Diagram" }).click();
    // Whether the first and the last of the words can be seen, in their box and in the window.
    const seen = () =>
      page.locator(".plan-card-words").evaluate((words) => {
        const text = words.firstChild as Text;
        const box = words.getBoundingClientRect();
        const main = document.querySelector(".plan-main")?.getBoundingClientRect();
        return [0, text.length - 1].map((at) => {
          const range = document.createRange();
          range.setStart(text, at);
          range.setEnd(text, at + 1);
          const { top, bottom } = range.getBoundingClientRect();
          const [from, to] = [
            Math.max(box.top, main?.top ?? 0),
            Math.min(box.bottom, main?.bottom ?? 0),
          ];
          return top >= from - 1 && bottom <= to + 1;
        });
      });
    const goal = page.getByRole("button", { name: /^Goal/ });
    await page.getByRole("button", { name: "Diagram" }).focus();
    // By Tab, as a person comes to it: past the decisions' cards.
    await page.getByRole("button", { name: "make_product_90 decision" }).focus();
    await page.keyboard.press("Tab");
    await expect(goal).toBeFocused();
    await expect.poll(seen).toEqual([true, false]);
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    await page.keyboard.press("End");
    await expect.poll(seen).toEqual([false, true]);
    // A low window leaves the words a few lines.
    await page.setViewportSize({ width: 1280, height: 500 });
    const lines = () =>
      page
        .locator(".plan-card-words")
        .evaluate(
          (words) => words.clientHeight / Number.parseFloat(getComputedStyle(words).fontSize),
        );
    await expect.poll(lines).toBeGreaterThan(3);
    await page.setViewportSize({ width: 1280, height: 400 });
    await page.keyboard.press("End");
    await expect.poll(seen).toEqual([false, true]);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.keyboard.press("Home");
    await expect.poll(seen).toEqual([true, false]);
    for (let press = 0; press < 200; press += 1) await page.keyboard.press("ArrowDown");
    await expect.poll(seen).toEqual([false, true]);

    // The words that scroll are no stop between two cards.
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: /^wood/ })).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(goal).toBeFocused();

    await page.keyboard.press("Escape");
    await expect(page.locator(".plan-card-whole")).toHaveCount(0);
    await page.mouse.move(5, 5);
    await goal.hover();
    await page.locator(".plan-card-words").hover();
    await page.mouse.wheel(0, 9000);
    await expect.poll(seen).toEqual([false, true]);
  });
}
