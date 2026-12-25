/**
 * Spec 3 "Performance targets", large models (issues 696, 752): opening a plan of 100,000
 * decisions, one edit of it and its Results, and opening a model of 9,001 parameters with 5,873
 * problems. Started by `tests/perf/test_large_models.py`, which writes the projects, runs the
 * plan, passes their ids and the budgets in `ITHAX_PERF_CASE`, and reads what this writes to
 * `ITHAX_PERF_OUT`; not part of `npm run e2e`.
 *
 * Each time is the page's own: from the moment asked (the address changed, Enter pressed) to the
 * first frame painted with everything the step waits for drawn, the service's answers included.
 * Each step is done `REPEATS` times, an opening in a page of its own from Home, and the largest
 * is held to the budget.
 */
import { writeFileSync } from "node:fs";
import { type Browser, expect, type Page, test } from "@playwright/test";

const ORIGIN = process.env.ITHAX_PERF_ORIGIN ?? "";
const TOKEN = process.env.ITHAX_PERF_TOKEN ?? "";
const OUT = process.env.ITHAX_PERF_OUT ?? "";
const REPEATS = 3;

interface Case {
  plan: string;
  run: string;
  parameters: string;
  problems: string;
  budgets: Record<string, number>;
}
const CASE = JSON.parse(process.env.ITHAX_PERF_CASE ?? "null") as Case | null;

/** What each step waits for, read in the page. */
type Shown = "plan" | "saved" | "results" | "parameters";

/** Installs `window.until(shown, from)`: the time from `from` to the frame painted with it. */
async function watching(page: Page, problems: string): Promise<void> {
  await page.evaluate((counted) => {
    const text = (selector: string) => document.querySelector(selector)?.textContent ?? "";
    const checked = () => text(".problems [role=status]");
    const conditions: Record<string, () => boolean> = {
      plan: () =>
        document.querySelector('[data-path="/variables/0/lower"] input') !== null &&
        checked() === "No problems",
      saved: () => text(".save-state") === "Saved",
      results: () =>
        document.querySelector(".headline-card") !== null &&
        document.querySelector(".paged-table tbody tr") !== null,
      parameters: () =>
        document.querySelector(".parameter") !== null &&
        document.querySelector(".problem-row") !== null &&
        checked() === counted,
    };
    const state = window as unknown as {
      until: (shown: string, from: number) => Promise<number>;
      pressed: number;
    };
    state.until = (shown, from) =>
      new Promise((resolve) => {
        const look = () => {
          if (!conditions[shown]?.()) {
            requestAnimationFrame(look);
            return;
          }
          const channel = new MessageChannel();
          channel.port1.onmessage = () => resolve(performance.now() - from);
          channel.port2.postMessage(0);
        };
        requestAnimationFrame(look);
      });
  }, problems);
}

/** Opens `route` from Home in a page of its own, and gives it with the time it took. */
async function opened(
  browser: Browser,
  route: string,
  shown: Shown,
  problems = "",
): Promise<{ page: Page; ms: number }> {
  const page = await browser.newPage();
  await page.goto(`${ORIGIN}/v1/ui/#token=${TOKEN}`);
  await expect(page.getByRole("heading", { name: "What would you like to do?" })).toBeVisible();
  await watching(page, problems);
  const ms = await page.evaluate(
    ([hash, what]) => {
      const from = performance.now();
      window.location.hash = hash as string;
      return (window as unknown as { until: (s: string, f: number) => Promise<number> }).until(
        what as string,
        from,
      );
    },
    [route, shown],
  );
  return { page, ms };
}

/** Types `value` in the first decision's lower bound, and times Enter to "Saved". */
async function edited(page: Page, value: string): Promise<number> {
  const field = page.locator('[data-path="/variables/0/lower"] input');
  await field.fill(value);
  await page.evaluate(() => {
    const state = window as unknown as {
      until: (s: string, f: number) => Promise<number>;
      saved: Promise<number>;
    };
    state.saved = new Promise((resolve) => {
      document.addEventListener(
        "keydown",
        (event) => {
          // From the next frame on, when the press has been taken and "Saving…" is shown.
          const from = event.timeStamp;
          requestAnimationFrame(() => void state.until("saved", from).then(resolve));
        },
        { capture: true, once: true },
      );
    });
  });
  await field.press("Enter");
  const ms = await page.evaluate(() => (window as unknown as { saved: Promise<number> }).saved);
  await expect(
    page.getByRole("button", { name: "Undo: set the lower bound of ship" }),
  ).toBeEnabled();
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  return ms;
}

const elements = (page: Page) => page.evaluate(() => document.querySelectorAll("*").length);

test("a large plan and many parameters open, save and show within their budgets", async ({
  browser,
}) => {
  test.setTimeout(300_000);
  expect(ORIGIN && TOKEN && OUT && CASE, "the variables test_large_models.py sets").toBeTruthy();
  if (CASE === null) return;
  const times: Record<string, number[]> = {};
  const drawn: Record<string, number> = {};
  const note = (name: string, ms: number) => {
    times[name] = [...(times[name] ?? []), Math.round(ms)];
  };
  for (let turn = 0; turn < REPEATS; turn += 1) {
    const plan = await opened(browser, `#/canvas/${CASE.plan}`, "plan");
    note("open_ms", plan.ms);
    note("edit_ms", await edited(plan.page, String(turn + 1)));
    drawn.plan_elements = await elements(plan.page);
    await plan.page.close();
    const results = await opened(browser, `#/results/${CASE.plan}/${CASE.run}`, "results");
    note("results_ms", results.ms);
    drawn.results_elements = await elements(results.page);
    await results.page.close();
    const many = await opened(browser, `#/canvas/${CASE.parameters}`, "parameters", CASE.problems);
    note("parameters_open_ms", many.ms);
    drawn.parameters_elements = await elements(many.page);
    await many.page.close();
  }
  writeFileSync(
    OUT,
    JSON.stringify({
      ...times,
      ...drawn,
      browser: `${browser.browserType().name()} ${browser.version()}`,
    }),
  );
  for (const [name, budget] of Object.entries(CASE.budgets)) {
    expect(Math.max(...(times[name] ?? [Number.POSITIVE_INFINITY])), name).toBeLessThan(budget);
  }
});
