/**
 * A model file broken by hand never makes the Canvas fail (issue 751): the service names what
 * is wrong (E100), and the Canvas draws the parts it can read and lists the problems.
 *
 * Each case is a file of `test/brokenModels.ts`. It is opened; and it is written by another
 * program while the good one is open, then emptied by it, so that the review draws its changes
 * and its removed blocks. Each time the broken block and another are selected, which shows
 * their settings. Reject or Reject all, in turn, is pressed on the change written, after which
 * the Canvas must take an edit.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Model, Project } from "../api/types";
import { ScreenBoundary } from "../app/ErrorBoundary";
import { SettingsProvider } from "../settings/SettingsContext";
import { ALL, broken, cases, DRAWN, E100, MODELS, plant } from "../test/brokenModels";
import { ModelService, PID } from "../test/fakeModel";
import { FakeService, SETTINGS } from "../test/fakes";
import { CanvasScreen } from "./CanvasScreen";

const PROJECT: Project = {
  id: PID,
  name: "Shop",
  created: "2026-11-08T10:00:00Z",
  layout_version: 1,
  model_revision: 3,
  path: "/p1",
  available: true,
  opened: null,
  template: null,
  lesson_step: null,
  edited: null,
  problem: null,
};

/** Opens the Canvas on `model`; the service has a problem with it. Gives what
 * writes another model from another program, and how many writes the Canvas has sent. */
function open(model: Model) {
  const fake = new FakeService();
  const service = new ModelService(fake, {
    model,
    revision: 1,
    validate: () => [E100],
  });
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <ScreenBoundary name="Canvas" screenKey="canvas" attempt={0} onReload={() => {}}>
        <CanvasScreen client={client} project={PROJECT} toolbar={toolbar} onGo={() => {}} />
      </ScreenBoundary>
    </SettingsProvider>,
  );
  const write = (next: Model) => {
    service.model = structuredClone(next);
    service.revision += 1;
    act(() =>
      fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "script" }),
    );
    return service.revision;
  };
  const sent = () => fake.requested("POST", `/v1/projects/${PID}/model/edits`).length;
  return { write, sent };
}

/** What the screen says when it has failed, or `null`. */
function said(): string | null {
  return document.querySelector(".screen-failed")?.textContent ?? null;
}

/** Waits until `revision` is shown, then selects block number `block` and the second listed;
 * what the screen says when it has failed, or `null`. */
async function failure(revision: number, block: number | null): Promise<string | null> {
  await waitFor(() => {
    if (said() === null) screen.getByTitle(`Revision ${revision}`);
  });
  const listed = [...document.querySelectorAll(".blocks-table button")].map((button) =>
    button.getAttribute("aria-label"),
  );
  // An outline's rows, each with its details beside them.
  for (const row of document.querySelectorAll(".outline-name")) fireEvent.click(row);
  // The second names a parameter and others' ids, and its panel lists every block's ports.
  for (const name of new Set([listed[block ?? 1], listed[1] ?? listed[0]])) {
    const buttons = [...document.querySelectorAll(".blocks-table button")];
    const button = buttons.find((item) => item.getAttribute("aria-label") === name);
    if (button !== undefined) fireEvent.click(button);
    if (said() !== null) return `${name}: ${said()}`;
    const area = document.querySelector('[aria-label="Canvas"]');
    if (area !== null) fireEvent.keyDown(area, { key: "Escape" });
  }
  return said();
}

const REJECT = /^Reject the change/;
const REJECT_ALL = /^Reject all$/;

/** The first button named so; read off the page, as a query by role is slow on a Canvas. */
function named(name: RegExp): HTMLButtonElement | undefined {
  return [...document.querySelectorAll("button")].find((button) =>
    name.test(button.getAttribute("aria-label") ?? button.textContent?.trim() ?? ""),
  );
}

/** Presses `name`, where the review has it, then makes an edit; what is wrong when the Canvas
 * keeps waiting after either or does not send the edit, or `null`. */
async function rejected(name: RegExp, sent: () => number): Promise<string | null> {
  const button = named(name);
  if (button === undefined) return null; // The file differs in nothing the review marks.
  const idle = () =>
    waitFor(() => {
      if (said() === null) expect(document.querySelector('[aria-busy="true"]')).toBeNull();
    });
  fireEvent.click(button);
  try {
    await idle();
  } catch {
    return `${name} left the Canvas waiting`;
  }
  if (said() !== null) return `${name}: ${said()}`;
  // An outline makes no edit of its own.
  if (document.querySelector(".outline-screen") !== null) return null;
  const before = sent();
  const options = screen.queryByRole("button", { name: /^Run options/ });
  if (options?.getAttribute("aria-expanded") === "false") fireEvent.click(options);
  const fidelity = screen.queryByLabelText<HTMLSelectElement>("Fidelity");
  if (fidelity !== null) {
    const value = fidelity.value === "sketch" ? "standard" : "sketch";
    fireEvent.change(fidelity, { target: { value } });
  } else {
    const item = document.querySelector(".palette-item");
    if (item !== null) fireEvent.keyDown(item, { key: "Enter" });
    else fireEvent.click(screen.getByText("Add decision"));
  }
  if (sent() === before) return `${name}: the edit after it was not sent`;
  await idle();
  return said();
}

afterEach(() => vi.restoreAllMocks());

describe("a model file broken by hand", () => {
  it.each(MODELS)(
    "opens a Canvas that lists the problems: %s",
    async (_name, good) => {
      vi.spyOn(console, "error").mockImplementation(() => {}); // React's own report of a failure
      const failed: string[] = [];
      const check = async (name: string, revision: number, block: number | null) => {
        const why = await failure(revision, block);
        if (why !== null) failed.push(`${name}: ${why}`);
      };
      for (const [at, { name, block, file }] of cases(good, DRAWN).entries()) {
        open(file);
        await check(`${name}, opened`, 1, block);
        if (said() === null) await screen.findByText(E100.message);
        cleanup();
        const { write, sent } = open(good);
        await check(`${name}, before it is written`, 1, block);
        await check(`${name}, written`, write(file), block);
        const why = await rejected(at % 2 === 0 ? REJECT : REJECT_ALL, sent);
        if (why !== null) {
          failed.push(`${name}, ${why}`);
          cleanup();
          continue; // The Canvas takes no further step of this case.
        }
        const emptied = write({ ...file, components: [], connections: [], parameters: {} });
        await check(`${name}, emptied`, emptied, block);
        cleanup();
      }
      expect(failed).toEqual([]);
    },
    ALL ? 10_800_000 : 60_000,
  );

  it.each([
    ["Reject", REJECT],
    ["Reject all", REJECT_ALL],
  ])("takes an edit after %s of a broken list of blocks", async (_name, button) => {
    const good = plant();
    const blocks = good.components ?? [];
    const { write, sent } = open(good);
    await waitFor(() => screen.getByTitle("Revision 1"));
    for (const list of [[...blocks, null], [null, ...blocks.slice(1)], {}, "text"]) {
      const revision = write(broken(good, ["components"], list));
      await waitFor(() => screen.getByTitle(`Revision ${revision}`));
      expect(named(button)).toBeDefined();
      expect(await rejected(button, sent)).toBeNull();
      expect(screen.getByTitle(`Revision ${revision + 2}`)).toBeInTheDocument();
    }
  });
});
