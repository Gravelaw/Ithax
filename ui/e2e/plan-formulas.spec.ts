/**
 * Plans with a typed formula, built from a blank plan on the screen and solved by SCIP (#853):
 * Haverly's first pooling problem (C. A. Haverly, ACM SIGMAP Bulletin 25, 1978; best profit 400)
 * and a paint of eight ingredients, whose cheapest litre (1.2991) SciPy's SLSQP finds too, from
 * six starts for each choice of the optional ingredients.
 */
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { openPlan } from "./plans";

/** A limit: its name, how it must hold, its number, and its coefficients or its formula. */
type Limit = [string, "<=" | ">=" | "==", string, Record<string, string>, string?];

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
}

async function enter(page: Page, name: string, value: string): Promise<void> {
  const field = page.getByRole("textbox", { name, exact: true });
  await field.fill(value);
  await field.press("Tab");
  await expect(page.locator(".save-state")).toHaveText("Saved");
}

async function decisions(page: Page, names: readonly string[], from = 1): Promise<void> {
  for (const [index, name] of names.entries()) {
    await page.getByRole("button", { name: "Add decision" }).click();
    await enter(page, `Name of decision ${from + index}`, name);
  }
}

async function limits(page: Page, all: readonly Limit[]): Promise<void> {
  for (const [index, [name, op, amount, linear, formula]] of all.entries()) {
    await page.getByRole("button", { name: "Add limit" }).click();
    await enter(page, `Name of limit ${index + 1}`, name);
    for (const [decision, number] of Object.entries(linear)) {
      await enter(page, `Coefficient of ${decision} in ${name}`, number);
    }
    if (formula !== undefined) await enter(page, `Formula of ${name}`, formula);
    await page.getByRole("combobox", { name: `How ${name} must hold` }).selectOption(op);
    await enter(page, `Limit of ${name}`, amount);
  }
}

/** Chooses SCIP where the plan offers it, runs, and opens the results. */
async function solved(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Solve with SCIP", exact: true }).click();
  await settled(page);
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
}

const BLANK = { variables: [], objective: { sense: "minimize", linear: {} }, constraints: [] };

test("Haverly's first pooling problem is built from a blank plan and earns 400", async ({
  page,
  service,
}) => {
  test.setTimeout(120_000);
  await openPlan(page, service, BLANK);
  await decisions(page, ["a", "b", "cx", "cy", "px", "py", "sulphur"]);
  await page.getByRole("combobox", { name: "Maximize or minimize" }).selectOption("maximize");
  const profit = { a: "-6", b: "-16", cx: "-1", cy: "5", px: "9", py: "15" };
  for (const [name, number] of Object.entries(profit)) {
    await enter(page, `Coefficient of ${name} in the goal`, number);
  }
  await page.getByRole("button", { name: "Write a formula" }).click();
  await limits(page, [
    ["pool", "==", "0", { a: "1", b: "1", px: "-1", py: "-1" }],
    ["pool_sulphur", "==", "0", { a: "-3", b: "-1" }, "sulphur * (px + py)"],
    ["x_sulphur", "<=", "0", { cx: "-0.5", px: "-2.5" }, "sulphur * px"],
    ["y_sulphur", "<=", "0", { cy: "0.5", py: "-1.5" }, "sulphur * py"],
    ["x_sold", "<=", "100", { cx: "1", px: "1" }],
    ["y_sold", "<=", "200", { cy: "1", py: "1" }],
  ]);
  await solved(page);
  await expect(page.locator("main")).toContainText("400");
});

test("the cheapest litre of an eight-ingredient paint, with what is wrong in a formula shown", async ({
  page,
  service,
}) => {
  test.setTimeout(180_000);
  await openPlan(page, service, BLANK);
  const used = ["use_talc", "use_glycol", "use_thickener", "use_chalk"];
  await decisions(page, [
    ...["water", "latex", "titania", "chalk", "talc", "glycol", "thickener", "dispersant"],
    ...used,
  ]);
  for (const name of used) {
    await page.getByRole("combobox", { name: `Kind of ${name}` }).selectOption("binary");
  }
  const litres =
    "(1 * water + 0.95 * latex + 0.25 * titania + 0.37 * chalk + 0.36 * talc + 0.96 * glycol + 0.8 * thickener + 0.9 * dispersant)";
  const pigment = "0.25 * titania + 0.37 * chalk + 0.36 * talc";
  const thickness =
    "4.6 * latex + 6 * latex * glycol + 130 * thickener - 3 * dispersant + 9 * (titania + chalk + talc) ^ 2";
  await page.getByRole("button", { name: "Write a formula" }).click();
  await page.getByRole("textbox", { name: "Formula of the goal" }).fill("2 * laytex");
  await page.getByRole("textbox", { name: "Formula of the goal" }).press("Tab");
  await expect(page.getByText(/^Character 5: /)).toBeVisible();
  await enter(
    page,
    "Formula of the goal",
    `(0.01 * water + 1.6 * latex + 2.9 * titania + 0.2 * chalk + 0.45 * talc + 1.9 * glycol + 6 * thickener + 2.4 * dispersant) / ${litres}`,
  );
  const optional = (name: string, least: number, most: number): Limit[] => [
    [`${name}_least`, ">=", "0", { [name]: "1", [`use_${name}`]: String(-least) }],
    [`${name}_most`, "<=", "0", { [name]: "1", [`use_${name}`]: String(-most) }],
  ];
  const grinding = { dispersant: "1", titania: "-0.01", chalk: "-0.006", talc: "-0.012" };
  await limits(page, [
    [
      "whole",
      "==",
      "1",
      {},
      "water + latex + titania + chalk + talc + glycol + thickener + dispersant",
    ],
    ["hiding", ">=", "0.16", {}, `titania * (1 - 0.8 * (chalk + talc)) / ${litres}`],
    ["pigment_volume", "<=", "0.55", {}, `(${pigment}) / (${pigment} + 0.45 * latex)`],
    ["solids", ">=", "0.34", {}, `(${pigment} + 0.45 * latex) / ${litres}`],
    ["solvent", "<=", "0.03", {}, `glycol / ${litres}`],
    ["thickness_least", ">=", "3.2", {}, thickness],
    ["thickness_most", "<=", "4.2", {}, thickness],
    ["film", "<=", "0.9", {}, "exp(-40 * glycol) + 1.5 * latex"],
    ["grinding", ">=", "0", grinding],
    ...optional("talc", 0.03, 0.15),
    ...optional("glycol", 0.01, 0.05),
    ...optional("thickener", 0.002, 0.02),
    ...optional("chalk", 0.05, 0.3),
  ]);
  // A limit's formula stays in view while its numbers scroll sideways.
  await page.getByRole("textbox", { name: "Limit of film" }).focus();
  await expect(page.getByRole("textbox", { name: "Formula of film" })).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: test.info().outputPath("paint-plan.png"), fullPage: true });
  await solved(page);
  await expect(page.locator("main")).toContainText("1.299");
});

test("two goals with formulas give the plans between them, known by hand", async ({
  page,
  service,
}) => {
  test.setTimeout(120_000);
  // x^2 against (x - 2)^2: every x from 0 to 2 is a plan between the two. Held to five steps of
  // the second goal, 0 to 4, x is 2 less its root: 2, 1, 0.59, 0.27 and 0.
  await openPlan(page, service, BLANK);
  await decisions(page, ["x"]);
  await page.getByRole("button", { name: "Write a formula" }).click();
  await enter(page, "Formula of the goal", "x^2");
  await page.getByRole("button", { name: "Add another goal" }).click();
  await enter(page, "Name of goal 2", "near_two");
  await enter(page, "Formula of near_two", "(x - 2)^2");
  await enter(page, "Steps along each goal", "5");
  await solved(page);
  const table = page.getByRole("region", { name: "The trade-off" });
  await expect(table).toContainText("near_two");
  await expect(page.locator("main")).toContainText("5 plans");
});
