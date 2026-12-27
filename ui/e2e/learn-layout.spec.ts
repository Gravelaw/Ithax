/**
 * The step card's buttons stay in view (#90, Reviewer B finding 1): at the designed size,
 * 1,280 × 800 (design-system.md "Layout"), every step of every gallery template's lesson shows Back,
 * Next or "Run the exercise", and "Exit lesson" whole, without scrolling the card, as
 * `wireframes/01b-canvas-learn.svg` draws them. Before #90 they followed the step's text and
 * the exercise's choices inside a card capped at 60% of the column, so a long step pushed
 * them below its fold. The exercise also shows two of its choices (#697).
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { galleryTitles } from "./gallery";

/** The step's controls, each wholly inside the window and not clipped by the card. */
async function inView(page: Page, controls: Locator[]): Promise<void> {
  for (const control of controls) await expect(control).toBeInViewport({ ratio: 1 });
  // Seen through the card: the card's own scroll would clip a control it holds.
  const card = await page.locator(".step-card").boundingBox();
  if (card === null) throw new Error("no step card");
  for (const control of controls) {
    const box = await control.boundingBox();
    if (box === null) throw new Error("a control has no box");
    expect(box.y).toBeGreaterThanOrEqual(card.y);
    expect(box.y + box.height).toBeLessThanOrEqual(card.y + card.height + 0.5);
  }
}

/** The setting that the step of `lesson.md` names is a field of the panel, and is in view (#598). */
async function settingShown(page: Page, title: string, heading: string): Promise<void> {
  const text = LESSONS.find((lesson) => lesson.startsWith(`# ${title}\n`)) ?? "";
  const step = text.split(/^## /m).find((part) => part.startsWith(`${heading}\n`)) ?? "";
  const [, name] = /^Setting: `\/([^/`]+)/m.exec(step) ?? [];
  if (name === undefined) return;
  const field = page.locator(`[data-setting="${name}"] > *`).first();
  await expect(field, `${title}: ${heading}`).toBeInViewport();
  // However many lines the card's words take, the settings below it keep their room.
  const room = (await page.locator(".side-panel").boundingBox())?.height ?? 0;
  expect(room, `${title}: ${heading}`).toBeGreaterThanOrEqual(44);
}

/** At least two of the exercise's choices are whole without scrolling the card (#697). */
async function twoChoices(card: Locator, title: string): Promise<void> {
  const whole = await card.locator(".step-body").evaluate((body) => {
    const bottom = Math.min(body.getBoundingClientRect().bottom, window.innerHeight);
    return [...body.querySelectorAll(".choice")].filter(
      (choice) => choice.getBoundingClientRect().bottom <= bottom + 0.5,
    ).length;
  });
  expect.soft(whole, `choices of "${title}" in view`).toBeGreaterThanOrEqual(2);
}

const TEMPLATES = join(import.meta.dirname, "..", "..", "templates");
const LESSONS = readdirSync(TEMPLATES)
  .filter((id) => existsSync(join(TEMPLATES, id, "lesson.md")))
  .map((id) => readFileSync(join(TEMPLATES, id, "lesson.md"), "utf8"));

test.setTimeout(300_000);

/** The lessons are shared among this many tests, since each one's model is run (#598). */
const PARTS = 3;

for (let part = 0; part < PARTS; part += 1) {
  test(`every lesson step shows its buttons whole at 1,280 × 800, part ${part + 1} of ${PARTS}`, async ({
    page,
    service,
  }) => {
    // The gallery's templates: those the interface can open (issue 537).
    const titles = await galleryTitles(service);
    await steps(
      page,
      service.url,
      titles.filter((_, index) => index % PARTS === part),
    );
  });
}

/** Walks each lesson of `titles` to its exercise. */
async function steps(page: Page, url: string, titles: string[]): Promise<void> {
  await page.goto(url);
  await page
    .getByRole("dialog", { name: "Welcome" })
    .getByRole("button", { name: "Continue" })
    .click();
  for (const title of titles) {
    await page.getByRole("button", { name: "Home", exact: true }).click();
    await page.getByRole("button", { name: `Start the lesson ${title}` }).click();
    const card = page.locator(".step-card");
    await expect(card).toBeVisible();
    for (;;) {
      const back = card.getByRole("button", { name: "Back" });
      const next = card.getByRole("button", { name: "Next" });
      const run = card.getByRole("button", { name: "Run the exercise" });
      const exit = card.getByRole("button", { name: "Exit lesson" });
      await expect(back).toBeVisible();
      await settingShown(page, title, (await card.locator("#step-heading").textContent()) ?? "");
      const last = (await run.count()) > 0;
      await inView(page, [back, last ? run : next, exit]);
      if (last) {
        await twoChoices(card, title);
        break;
      }
      const label = await card.locator(".step-label").textContent();
      // "Run it" keeps Next until there is an answer, and its buttons stay in view with it (#598).
      const first = card.getByRole("button", { name: "Run the model" });
      if ((await first.count()) > 0) {
        await first.click();
        await expect(card.getByRole("status")).toHaveText(/^Your run: /, { timeout: 120_000 });
        await inView(page, [back, next, exit]);
      }
      await next.click();
      await expect(card.locator(".step-label")).not.toHaveText(label ?? "");
    }
  }
}

/** At 200% text the card and the settings below it scroll as one, each step from its start. */
test("a lesson is read whole at 200% text", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", {
    interface: { text_size: 200, first_start_seen: true },
  });
  await page.goto(service.url);
  await page.getByRole("button", { name: "Start the lesson Machine breakdowns" }).click();
  const card = page.locator(".step-card");
  const heading = card.locator("#step-heading");
  for (const button of ["Next", "Exit lesson"]) {
    await expect(heading).toBeInViewport({ ratio: 1 });
    // Nothing of the card is cut: it is as high as its words and buttons.
    const cut = await card.evaluate((it) => {
      const body = it.querySelector(".step-body");
      return body === null ? null : body.scrollHeight - body.clientHeight;
    });
    expect(cut).toBeLessThanOrEqual(1);
    const last = card.getByRole("button", { name: button });
    await last.scrollIntoViewIfNeeded();
    await expect(last).toBeInViewport({ ratio: 1 });
    if (button === "Next") await last.click();
  }
  const setting = page.locator('[data-setting="service"] > *').first();
  await setting.scrollIntoViewIfNeeded();
  await expect(setting).toBeInViewport();
});
