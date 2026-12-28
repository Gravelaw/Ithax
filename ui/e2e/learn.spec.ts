/**
 * Learn mode end to end (spec 4 "Learn and Build modes"; AKS-124), against a real service
 * and the built interface: one lesson walked by pointer through its exercise, and one from
 * the keyboard alone, each meeting WCAG 2.2 AA, with nothing fetched from outside.
 *
 * - The coffee shop, by pointer: Home's Learn and the gallery's "Start the lesson" make the
 *   project from the template; each step's card names its block, which is ringed and
 *   selected; the exercise shows its change, "Make the change" sends the template's edits,
 *   a prediction is chosen, and its Run runs the template's experiment; Results of that
 *   run show the prediction, that it is right, and the explanation above the headline. The
 *   service's own request log holds only documented routes, none refused.
 * - The product mix, from the keyboard: the plan's rows are ringed step by step in the
 *   Table view, F6 reaches the step card, and the exercise runs as one solve.
 */
import { spawnSync } from "node:child_process";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import { test as base, expect } from "./fixtures";
import { python, REPOSITORY_ROOT, type Service, startService } from "./service";

const logged = base.extend<{ service: Service }>({
  // biome-ignore lint/correctness/noEmptyPattern: Playwright's fixture signature
  service: async ({}, use) => {
    const service = await startService({ requestLog: true });
    try {
      await use(service);
    } finally {
      await service.stop();
    }
  },
});

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function accessible(page: Page): Promise<void> {
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
}

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
}

function card(page: Page): Locator {
  return page.locator(".step-card");
}

function block(page: Page, id: string): Locator {
  return page.locator(`.react-flow__node[data-id="${id}"] .block`);
}

/** Runs the model as it is at "Run it", and reads the answer the card gives. */
async function runIt(page: Page, answer: RegExp): Promise<void> {
  await expect(card(page).getByRole("heading", { name: "Run it" })).toBeVisible();
  await expect(page.locator(".block-learn, .learn-target")).toHaveCount(0);
  const next = card(page).getByRole("button", { name: "Next" });
  await expect(next).toHaveAttribute("aria-disabled", "true");
  await card(page).getByRole("button", { name: "Run the model" }).click();
  await expect(card(page).getByRole("status")).toHaveText(answer, { timeout: 120_000 });
  await expect(next).not.toHaveAttribute("aria-disabled", "true");
}

logged.setTimeout(240_000);

logged(
  "a first lesson is walked through its exercise by pointer, through documented routes only",
  async ({ page, service, sent, outside }) => {
    await page.goto(service.url);
    await page
      .getByRole("dialog", { name: "Welcome" })
      .getByRole("button", { name: "Continue" })
      .click();
    await page.getByRole("button", { name: /^Learn/ }).click();
    await expect(page.getByRole("heading", { name: "Templates" })).toBeFocused();
    // Students first: the coffee shop and the product mix lead the gallery.
    await expect(page.locator(".gallery .card .subheading").first()).toHaveText(
      "Coffee shop queue",
    );
    await page.getByRole("button", { name: "Start the lesson Coffee shop queue" }).click();

    // Step 1: the arrivals.
    await expect(card(page).getByRole("heading", { name: "Customers arrive" })).toBeVisible();
    await expect(card(page)).toContainText("Coffee shop queue · Step 1 of 5");
    await settled(page);
    const pid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
    await expect(page.getByRole("banner")).toContainText("Coffee shop queue");
    await expect(block(page, "arrivals")).toHaveClass(/block-learn/);
    await expect(block(page, "arrivals")).toContainText("Step 1 of 5");
    await expect(page.locator("#block-id")).toHaveValue("arrivals");
    await accessible(page);
    // The whole model is in view beside the panel, so no step moves it.
    const panel = await page.locator(".side-sheet").boundingBox();
    const last = await block(page, "exit").boundingBox();
    expect((last?.x ?? 0) + (last?.width ?? 0)).toBeLessThanOrEqual(panel?.x ?? 0);
    // Nor does a fit the canvas makes after one that was asked for put a block under it.
    const size = page.viewportSize() ?? { width: 1280, height: 720 };
    await page.getByRole("button", { name: "Fit the model in view" }).click();
    await page.setViewportSize({ width: size.width - 40, height: size.height });
    await expect
      .poll(async () => {
        const sheet = await page.locator(".side-sheet").boundingBox();
        const end = await block(page, "exit").boundingBox();
        return (sheet?.x ?? 0) - (end?.x ?? 0) - (end?.width ?? 0);
      })
      .toBeGreaterThanOrEqual(0);
    await page.setViewportSize(size);
    // The panel closes at the first press, and comes back with the lesson in it.
    await page.getByRole("button", { name: "Close the side panel" }).click();
    await expect(page.locator(".side-sheet")).toBeHidden();
    await page.locator(".title-button").click();
    await expect(card(page).getByRole("heading", { name: "Customers arrive" })).toBeVisible();

    // Steps 2 and 3, each ringing its block.
    for (const [heading, id] of [
      ["One till serves them", "till"],
      ["Customers leave", "exit"],
    ] as const) {
      await card(page).getByRole("button", { name: "Next" }).click();
      await expect(card(page).getByRole("heading", { name: heading })).toBeVisible();
      await expect(block(page, id)).toHaveClass(/block-learn/);
      await expect(page.locator("#block-id")).toHaveValue(id);
    }
    // One block is ringed at a time.
    await expect(page.locator(".block-learn")).toHaveCount(1);

    // The model is run as it is before it is changed (#598).
    await card(page).getByRole("button", { name: "Next" }).click();
    await runIt(page, /^Your run: Customers wait 4\.\d+ min on average\.$/);
    await accessible(page);

    // The exercise: the change, the prediction, the run.
    await card(page).getByRole("button", { name: "Next" }).click();
    await expect(
      card(page).getByRole("heading", { name: "Exercise: open a second till" }),
    ).toBeVisible();
    await expect(card(page)).toContainText("Step 5 of 5 · Try it");
    await expect(card(page).getByRole("list", { name: "The change" })).toHaveText("tills: 1 → 2");
    const runExercise = card(page).getByRole("button", { name: "Run the exercise" });
    await expect(runExercise).toHaveAttribute("aria-disabled", "true");
    await accessible(page);
    await card(page).getByRole("button", { name: "Make the change" }).click();
    await settled(page);
    await expect(card(page).getByText("The change is made.")).toBeVisible();
    await card(page)
      .getByRole("radio", { name: /far less than half/ })
      .check();
    await expect(runExercise).not.toHaveAttribute("aria-disabled", "true");
    const model = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: { parameters: { tills: { value: number } }; meta: { template: string } };
    };
    expect(model.model.parameters.tills.value).toBe(2);
    expect(model.model.meta.template).toBe("coffee_shop");
    await runExercise.click();

    await expect(page.getByRole("heading", { name: "Runs", level: 1, exact: true })).toBeVisible();
    const rid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
    await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
    const runBody = (await service.api("GET", `/v1/runs/${rid}`)).body as {
      experiment_id: string;
    };
    expect(runBody.experiment_id).toBe("base");
    await page.getByRole("button", { name: "See the results" }).click();

    // Results: the answer first, then the headline.
    const answer = page.getByRole("region", { name: "Exercise: open a second till" });
    await expect(answer).toContainText(
      "You predicted: The wait falls to about a quarter of a minute, far less than half.",
    );
    await expect(answer).toContainText("That is right.");
    // Before and after, side by side, from the two runs (#598).
    await expect(answer.getByRole("definition")).toHaveText([
      /^Customers wait 4\.\d+ min on average\.$/,
      /^Customers wait 14\.\d s on average\.$/,
      /^-4\.\d+ min$/,
    ]);
    await expect(answer).toContainText("Two tills are each busy 37.5% of the time");
    await expect(page.locator(".headline-card")).toBeVisible();
    await accessible(page);
    // The lesson leads on (#598): to the next one.
    await answer.getByRole("button", { name: "Next lesson: How many machines?" }).click();
    await expect(card(page).getByText("How many machines? · Step 1 of 5")).toBeVisible();
    await card(page).getByRole("button", { name: "Exit lesson" }).click();
    await expect(card(page)).toHaveCount(0);
    await page.getByRole("button", { name: "Home", exact: true }).click();
    // The finished lesson's place was let go of: its project, now changed, is the user's own, and
    // the lesson starts in a new one (issue 1140).
    await page.getByRole("button", { name: "Start the lesson Coffee shop queue" }).click();
    await expect(card(page).getByText("Coffee shop queue · Step 1 of 5")).toBeVisible();
    await settled(page);
    expect(decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "")).not.toBe(pid);
    await page.getByRole("button", { name: "Home", exact: true }).click();
    // Under way, it is offered three ways (#598).
    await expect(
      page.getByRole("button", { name: /^Start again the lesson Coffee shop/ }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Resume the lesson Coffee shop queue" }).click();
    await expect(card(page).getByText("Coffee shop queue · Step 1 of 5")).toBeVisible();
    await page.getByRole("button", { name: "Home", exact: true }).click();
    await page.getByRole("button", { name: "Open without the lesson Coffee shop queue" }).click();
    await expect(page.locator('.react-flow__node[data-id="till"]')).toBeVisible();
    await expect(card(page)).toHaveCount(0);

    await page.close();
    const checked = spawnSync(
      python(),
      [join(REPOSITORY_ROOT, "tests", "service", "request_log.py"), service.requestLog ?? ""],
      { encoding: "utf8" },
    );
    const found = JSON.parse(checked.stdout) as {
      routes: Record<string, number>;
      problems: string[];
    };
    console.log(`request log: ${JSON.stringify(found)}`);
    expect(found.problems).toEqual([]);
    expect(checked.status).toBe(0);
    for (const route of [
      "GET /v1/templates",
      "GET /v1/templates/{tid}",
      "POST /v1/projects",
      "POST /v1/projects/{pid}/model/edits",
      "POST /v1/projects/{pid}/runs",
      "GET /v1/runs/{rid}/summary",
    ]) {
      expect(Object.keys(found.routes)).toContain(route);
    }
    expect(sent.every((request) => request.headers["x-client"] === "ui")).toBe(true);
    expect(outside).toEqual([]);
  },
);

/** The lessons of the models that run by a fixed step (issue 587): each part a step names is
 * highlighted, and the exercise changes a parameter. `label` names a flow or a transition. */
const STEPPED = [
  {
    title: "Drug infusion",
    steps: [
      ["The infusion bag", "bag"],
      ["The drug in the body", "body"],
      ["The body clears it", "elimination_flow"],
      ["Exercise: double the drip", "infusion"],
    ],
    change: "infusion_rate: 10 → 20",
    right: /settles at about 100 mg/,
    before: /^Your run: The body holds .* mg of the drug at the end\.$/,
    answer: "The body settles where clearing matches the drip.",
  },
  {
    title: "Epidemic among people",
    steps: [
      ["The people", "people"],
      ["Catching it", "infection"],
      ["Recovering", "recovery"],
      ["Exercise: fewer contacts", "infection"],
    ],
    change: "beta: 0.5 1/d → 0.375 1/d",
    right: /About twice as many escape it/,
    before: /^Your run: At the end, .* people were never infected\.$/,
    answer: "With a quarter fewer contacts R0 falls from 2 to 1.5",
  },
] as const;

for (const lesson of STEPPED) {
  base(
    `the ${lesson.title} lesson runs to its result by pointer alone`,
    async ({ page, service }) => {
      base.setTimeout(240_000);
      await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
      await page.goto(service.url);
      await page.getByRole("button", { name: `Start the lesson ${lesson.title}` }).click();
      // The pointer-only rule: this lesson asks for no typing, so no key is pressed.
      await page.evaluate(() => {
        const state = window as unknown as { keys: string[] };
        state.keys = [];
        document.addEventListener("keydown", (event) => state.keys.push(event.key), true);
      });
      const count = lesson.steps.length + 1;
      for (const [place, [heading, id]] of lesson.steps.entries()) {
        if (place > 0) await card(page).getByRole("button", { name: "Next" }).click();
        const isExercise = place === lesson.steps.length - 1;
        if (isExercise) {
          await runIt(page, lesson.before);
          await card(page).getByRole("button", { name: "Next" }).click();
        }
        const index = isExercise ? place + 1 : place;
        await expect(card(page).getByRole("heading", { name: heading })).toBeVisible();
        await expect(card(page)).toContainText(`Step ${index + 1} of ${count}`);
        await settled(page);
        // One part is highlighted, in view, and open in the side panel.
        const lit = page.locator(".block-learn");
        await expect(lit).toHaveCount(1);
        await expect(lit).toBeInViewport();
        await expect(lit).toContainText(id);
        await expect(lit).toContainText(`Step ${index + 1} of ${count}`);
        await expect(page.locator("#block-id")).toHaveValue(id);
        for (const colorScheme of ["dark", "light"] as const) {
          await page.emulateMedia({ colorScheme });
          await accessible(page);
        }
      }
      await expect(card(page).getByRole("list", { name: "The change" })).toHaveText(lesson.change);
      await card(page).getByRole("button", { name: "Make the change" }).click();
      await settled(page);
      await expect(card(page).getByText("The change is made.")).toBeVisible();
      await card(page).getByRole("radio", { name: lesson.right }).check();
      await card(page).getByRole("button", { name: "Run the exercise" }).click();
      await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
      await page.getByRole("button", { name: "See the results" }).click();
      const answer = page.getByRole("region", { name: lesson.steps.at(-1)?.[0] });
      await expect(answer).toContainText("That is right.");
      await expect(answer).toContainText(lesson.answer);
      await expect(page.locator(".headline-card")).toBeVisible();
      await accessible(page);
      expect(await page.evaluate(() => (window as unknown as { keys: string[] }).keys)).toEqual([]);
    },
  );
}

base("the product mix lesson works from the keyboard alone", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await expect(page.getByRole("heading", { name: "What would you like to do?" })).toBeVisible();
  await page.getByRole("button", { name: /^Learn/ }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Templates" })).toBeFocused();
  // Tab from the gallery's heading to the product mix's button.
  const start = page.getByRole("button", { name: "Start the lesson Product mix" });
  for (let press = 0; press < 12; press += 1) {
    if (await start.evaluate((button) => button === document.activeElement)) break;
    await page.keyboard.press("Tab");
  }
  await expect(start).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(card(page)).toContainText("Product mix · Step 1 of 6");
  await settled(page);
  const row = (name: string) => page.getByRole("textbox", { name }).locator("xpath=ancestor::tr");
  await expect(row("Name of decision 1")).toHaveClass(/learn-target/);
  await accessible(page);

  // F6 reaches the step card; Tab moves inside it; Enter presses.
  for (let press = 0; press < 8; press += 1) {
    if (await card(page).evaluate((element) => element === document.activeElement)) break;
    await page.keyboard.press("F6");
  }
  await expect(card(page)).toBeFocused();
  const next = card(page).getByRole("button", { name: "Next" });
  for (let press = 0; press < 6; press += 1) {
    if (await next.evaluate((button) => button === document.activeElement)) break;
    await page.keyboard.press("Tab");
  }
  await expect(next).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".plan-section.learn-target")).toHaveCount(1);
  await expect(next).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(row("Name of limit 1")).toHaveClass(/learn-target/);
  await page.keyboard.press("Enter");
  await expect(row("Name of limit 2")).toHaveClass(/learn-target/);
  await page.keyboard.press("Enter");
  // "Run it": Shift+Tab goes from Next to its Run, past Back.
  await expect(card(page).getByRole("heading", { name: "Run it" })).toBeVisible();
  await expect(next).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(card(page).getByRole("button", { name: "Run the model" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(card(page).getByRole("status")).toHaveText(
    "Your run: The plan earns £2,200 a week.",
    { timeout: 60_000 },
  );
  await next.focus();
  await page.keyboard.press("Enter");
  await expect(card(page)).toContainText("Step 6 of 6 · Try it");
  await expect(row("Name of decision 2")).toHaveClass(/learn-target/);
  await expect(card(page).getByRole("list", { name: "The change" })).toHaveText(
    "objective coefficient of tables: 80 → 100",
  );

  // The exercise: Make the change, a choice, Run, all by keys.
  const make = card(page).getByRole("button", { name: "Make the change" });
  await make.focus();
  await page.keyboard.press("Enter");
  await settled(page);
  await expect(card(page).getByText("The change is made.")).toBeVisible();
  const choice = card(page).getByRole("radio").first();
  await choice.focus();
  await page.keyboard.press("Space");
  await expect(choice).toBeChecked();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  const runExercise = card(page).getByRole("button", { name: "Run the exercise" });
  await expect(runExercise).toBeFocused();
  await expect(runExercise).not.toHaveAttribute("aria-disabled", "true");
  await accessible(page);
  await page.keyboard.press("Enter");
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  const results = page.getByRole("button", { name: "See the results" });
  await results.focus();
  await page.keyboard.press("Enter");
  const answer = page.getByRole("region", { name: /^Exercise/ });
  await expect(answer).toContainText("You predicted:");
  await expect(page.locator(".headline-card")).toBeVisible();
  await accessible(page);
});
