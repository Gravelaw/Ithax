/**
 * A model file broken by hand never makes the Canvas fail (issue 751): the service names what
 * is wrong (E100), and the Canvas draws the parts it can read and lists the problems.
 *
 * Each case is a good model with one place removed or set to a value of another kind, as
 * `tests/properties/documents.py` breaks files for the service: any place of the document, so
 * that a part the Canvas comes to read is broken here too. The file is opened; and it is
 * written by another program while the good one is open, then emptied by it, so that the
 * review draws its changes and its removed blocks. Each time the broken block
 * and another are selected, which shows their settings. Reject or Reject all, in turn, is
 * pressed on the change written, after which the Canvas must take an edit. An ordinary run
 * draws some cases by a fixed seed; `ITHAX_BROKEN_CASES=all` runs every one.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import drug from "../../../templates/drug_infusion/model.json";
import epidemic from "../../../templates/epidemic_agents/model.json";
import mix from "../../../templates/product_mix/model.json";
import transport from "../../../templates/transport_plan/model.json";
import type { Component, Issue, Model, Project } from "../api/types";
import { ScreenBoundary } from "../app/ErrorBoundary";
import { SettingsProvider } from "../settings/SettingsContext";
import { emptyModel, ModelService, PID } from "../test/fakeModel";
import { FakeService, SETTINGS } from "../test/fakes";
import { CanvasScreen } from "./CanvasScreen";

const ALL = process.env.ITHAX_BROKEN_CASES === "all";
/** The cases an ordinary run draws of each model. */
const DRAWN = 8;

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
};

const E100: Issue = {
  code: "E100",
  severity: "error",
  component: null,
  path: "/components/1",
  message: "The file does not match the schema.",
  hint: null,
};

function block(id: string, type: string, params: Record<string, unknown>, at: number): Component {
  return { id, type, params, label: `The ${id}`, ui: { x: (at % 4) * 240, y: at * 40 } };
}

/** A process model with a block of every type and a connection of every kind of port. */
function plant(): Model {
  const service = { dist: "triangular", min: "1 min", mode: "2 min", max: "4 min" };
  const blocks: [string, string, Record<string, unknown>][] = [
    ["goods", "source", { interarrival: { dist: "exponential", mean: "2 min" }, attributes: {} }],
    ["till", "server", { capacity: { $param: "tills" }, service, pool: "staff", units: 1 }],
    ["wait", "delay", { time: "3 min" }],
    ["split", "branch", { rule: "probability", routes: ["left", "right"], weights: [0.5, 0.5] }],
    ["line", "queue", { capacity: 5, discipline: "fifo" }],
    ["pack", "batch", { size: 4 }],
    ["open", "unbatch", { size: 4 }],
    ["join", "assemble", { parts: { body: 1, lid: 2 } }],
    ["shelf", "store", { initial: 3, capacity: 10 }],
    ["staff", "resource_pool", { capacity: 2 }],
    ["hours", "schedule", { target: "till", shifts: [{ start: "0 h", capacity: 1 }] }],
    ["breaks", "failure", { target: "till", time_to_failure: service, time_to_repair: service }],
    ["exit", "sink", {}],
  ];
  return {
    ...emptyModel(),
    parameters: { tills: { value: 1, type: "integer", min: 1, max: 5, description: "Tills" } },
    components: blocks.map(([id, type, params], at) => block(id, type, params, at)),
    connections: [
      { from: "goods.out", to: "till.in" },
      { from: "till.out", to: "split.in" },
      { from: "split.left", to: "join.body" },
      { from: "split.right", to: "exit.in" },
    ],
    objectives: [{ id: "speed", metric: "till.wait.mean", sense: "minimize" }],
    constraints: [{ id: "limit", metric: "till.queue.mean", op: "<=", value: 3 }],
    experiments: [
      {
        id: "base",
        length: "8 h",
        warmup: "0 s",
        replications: 30,
        scenarios: [{ id: "more", set: { tills: 2 } }],
      },
    ],
  };
}

const MODELS: readonly [string, Model][] = [
  ["process", plant()],
  ["plan", mix as unknown as Model],
  ["plan over sets", transport as unknown as Model],
  ["system dynamics", drug as unknown as Model],
  ["agents", epidemic as unknown as Model],
];

type Place = readonly (string | number)[];
const REMOVED = Symbol("removed");
/** A value of each JSON kind, and those that a check of one kind lets through. */
const VALUES: readonly unknown[] = [
  REMOVED,
  null,
  true,
  -1.5,
  "",
  "x.y",
  "constructor",
  [],
  [null],
  [[]],
  ["a", 1],
  {},
  { id: 7 },
  { $param: null },
  { dist: 3 },
  { from: "till.out" },
];

/** Every place in `value` but the whole, a list's or an object's own place before its parts. */
function places(value: unknown, at: Place = []): Place[] {
  if (typeof value !== "object" || value === null) return [];
  const keys = Array.isArray(value) ? value.map((_, index) => index) : Object.keys(value);
  return keys.flatMap((key) => [
    [...at, key],
    ...places((value as Record<string | number, unknown>)[key], [...at, key]),
  ]);
}

/** A copy of `model` with `value` at `place`, or without it. */
function broken(model: Model, place: Place, value: unknown): Model {
  const copy = structuredClone(model);
  let holder = copy as unknown as Record<string | number, unknown>;
  for (const key of place.slice(0, -1)) holder = holder[key] as Record<string | number, unknown>;
  const last = place.at(-1) as string | number;
  if (value !== REMOVED) holder[last] = structuredClone(value);
  else if (Array.isArray(holder)) holder.splice(last as number, 1);
  else delete holder[last];
  return copy;
}

interface Case {
  name: string;
  /** The number of the block the broken place is in, or `null`. */
  block: number | null;
  file: Model;
}

function cases(good: Model, drawn: number): Case[] {
  const every = places(good).flatMap((place) => VALUES.map((value) => ({ place, value }) as const));
  let state = 751;
  const chosen = ALL
    ? every
    : Array.from({ length: drawn }, () => {
        state = (state * 48_271) % 2_147_483_647; // Lehmer's generator, so each run is the same
        return every[state % every.length] as (typeof every)[number];
      });
  return chosen.map(({ place, value }) => ({
    name: `/${place.join("/")} ${value === REMOVED ? "removed" : JSON.stringify(value)}`,
    block: place[0] === "components" && typeof place[1] === "number" ? place[1] : null,
    file: broken(good, place, value),
  }));
}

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
  const before = sent();
  const fidelity = screen.queryByLabelText<HTMLSelectElement>("Fidelity");
  if (fidelity !== null) {
    const value = fidelity.value === "sketch" ? "standard" : "sketch";
    fireEvent.change(fidelity, { target: { value } });
  } else fireEvent.click(screen.getByText("Add decision"));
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
