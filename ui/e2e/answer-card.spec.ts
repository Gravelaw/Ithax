/**
 * The card with the last run's answer over the drawing (issue 1064; spec 3 "Canvas behaviour",
 * After a run) where there is little room: at 200% text, in a small window beside the problems
 * list, and in a lesson, whose panel is open from the start. What it says is in
 * `results.spec.ts` and `src/canvas/AnswerCard.test.tsx`.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { settled } from "./palette";
import type { Service } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** A project of a template, open on the Model screen after a run. */
async function ran(page: Page, service: Service, template: string, lesson?: string) {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  if (lesson !== undefined) {
    await page.getByRole("button", { name: /^Learn/ }).click();
    await page.getByRole("button", { name: `Start the lesson ${lesson}` }).click();
  } else {
    const made = await service.api("POST", "/v1/projects", { name: "Shop", template });
    const { id } = made.body as { id: string };
    await expect(page.locator("#home-heading")).toBeVisible();
    await page.evaluate((pid) => {
      window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
    }, id);
  }
  await settled(page);
  const pid = decodeURIComponent(new URL(page.url()).hash.split("/")[2] ?? "");
  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("navigation").getByRole("button", { name: "Model", exact: true }).click();
  await settled(page);
  return pid;
}

const large = async (page: Page, service: Service) => {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, text_size: 200 },
  });
  await page.reload();
  await settled(page);
};

const accessible = async (page: Page) =>
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

test("the card is whole at 200% text, and stands on a drawing without marks", async ({
  page,
  service,
}) => {
  // template group: one that is drawn without a run's marks on its items.
  await ran(page, service, "drug_infusion");
  await large(page, service);
  const card = page.locator(".answer-card");
  await expect(card.getByRole("heading")).toBeVisible();
  const cut = await card.evaluate((each) => [
    each.scrollWidth - each.clientWidth,
    each.scrollHeight - each.clientHeight,
  ]);
  expect(Math.max(...cut)).toBeLessThanOrEqual(0);
  await accessible(page);
  await card.getByRole("button", { name: "See all results" }).click();
  await expect(page.locator(".headline-card")).toBeVisible();
});

test("in a small window at 200% text the card and a problem share the room", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 1024, height: 640 });
  const pid = await ran(page, service, "coffee_shop");
  const path = `/v1/projects/${encodeURIComponent(pid)}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const edits = [{ edit: "set_parameter", id: "tills", value: 0 }];
  const answer = await service.api("POST", `${path}/edits`, { edits, base_revision: revision });
  expect(answer.status).toBe(200);
  await large(page, service);
  await expect(page.locator(".problem-row").first()).toBeVisible();
  const card = page.locator(".answer-card");
  // The drawing is too low for both: the problems first, and the card once their list is closed.
  await expect(card).toBeHidden();
  await expect(page.locator(".problems")).toBeInViewport({ ratio: 0.99 });
  await page.getByRole("button", { name: "Collapse the problems list" }).click();
  for (const name of ["Hide the run", "See all results"])
    await expect(card.getByRole("button", { name })).toBeInViewport({ ratio: 0.99 });
  for (const pane of [card, page.locator(".problems"), page.locator(".zoom-controls")])
    await expect(pane).toBeInViewport({ ratio: 0.99 });
  await page.screenshot({ path: test.info().outputPath("small.png") });
  await accessible(page);

  // Hidden, the button that keeps the keyboard shows it: nothing cuts its ring off.
  await card.getByRole("button", { name: "Hide the run" }).press("Enter");
  await expect(card.getByRole("button", { name: "Show the last run" })).toBeFocused();
  expect(await card.evaluate((each) => getComputedStyle(each).overflow)).toBe("visible");
});

test("in a lesson no block is left under it", async ({ page, service }) => {
  await ran(page, service, "coffee_shop", "Coffee shop queue");
  await expect(page.locator(".side-sheet")).toBeVisible();
  await expect(page.locator(".answer-card").getByRole("heading")).toBeVisible();
  const under = () =>
    page.evaluate(() => {
      const boxes = [...document.querySelectorAll(".answer-card, .side-sheet")].map((pane) =>
        pane.getBoundingClientRect(),
      );
      return [...document.querySelectorAll<HTMLElement>(".react-flow__node")]
        .filter((node) => {
          const box = node.getBoundingClientRect();
          return boxes.some(
            (pane) =>
              box.left < pane.right - 1 &&
              box.right > pane.left + 1 &&
              box.top < pane.bottom - 1 &&
              box.bottom > pane.top + 1,
          );
        })
        .map((node) => node.dataset.id);
    });
  await expect.poll(under).toEqual([]);
  await page.screenshot({ path: test.info().outputPath("lesson.png") });
});

test("under a plan at 200% text the rows keep their room, and F6 goes on from the card", async ({
  page,
  service,
}) => {
  // template group: the plan.
  const pid = await ran(page, service, "product_mix");
  await page.setViewportSize({ width: 1024, height: 640 });
  const path = `/v1/projects/${encodeURIComponent(pid)}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const edits = [{ edit: "set_path", path: "/variables/0/upper", value: -1 }];
  const answer = await service.api("POST", `${path}/edits`, { edits, base_revision: revision });
  expect(answer.status, JSON.stringify(answer.body)).toBe(200);
  await large(page, service);
  await expect(page.locator(".problem-row").first()).toBeAttached();
  await expect(page.locator(".answer-card").getByRole("heading")).toBeVisible();
  const height = (await page.locator(".plan-main").boundingBox())?.height ?? 0;
  expect(height).toBeGreaterThanOrEqual(440);
  await page.screenshot({ path: test.info().outputPath("plan.png") });
  // All of what stands under the rows is reached.
  const see = page.locator(".answer-card").getByRole("button", { name: "See all results" });
  await see.scrollIntoViewIfNeeded();
  await expect(see).toBeInViewport({ ratio: 0.99 });
  await see.focus();
  await page.keyboard.press("F6");
  await expect(page.locator(":focus")).toHaveAttribute("data-region", "problems");
  await accessible(page);
});
