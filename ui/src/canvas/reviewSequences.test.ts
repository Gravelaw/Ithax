/**
 * The review of outside changes under random sequences (fifth review of pull request 505):
 * on the coffee shop, outside renames, additions and removals, the user's own connect,
 * disconnect, label and add, and Accept, Reject and Reject all, in an order drawn from a
 * seeded generator. After every step:
 *
 * (i) the items the user's own write just changed are not marked;
 * (ii) the model the session holds names no missing block, in a connection's end or a
 *      setting that names a block (`pool`, `target`);
 * (iii) Reject all leaves the model equal to the baseline it had, and nothing marked;
 * (iv) no write of the user's own leaves marked a rename it wrote across: one whose renamed
 *      block it changed, or an item naming it (judge's decision, option B limited to the
 *      rename).
 *
 * Outside additions and removals of connections are drawn with the renames. Outside
 * additions and removals of blocks are drawn in a second run: an item Accept or Reject there
 * can leave a connection naming a block the outside write added or removed, with no rename
 * involved. That is issue 512, and its run is expected to fail until it is fixed.
 *
 * The enumerated cases of the earlier reviews each missed the next one; these sequences
 * reach them without naming them. Seeds are fixed, so a failure names its sequence.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Edit, Model } from "../api/types";
import componentTypes from "../test/component-types.json";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { FakeService } from "../test/fakes";
import { changesBetween, type RenameTypes } from "./review";
import { CanvasSession } from "./session";

const TYPES: RenameTypes = componentTypes;
const SEQUENCES = 150;
const STEPS = 10;

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

/** A seeded generator (mulberry32): the same seed, the same sequence. */
function generator(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Random = () => number;
const pick = <T>(random: Random, items: readonly T[]): T | undefined =>
  items[Math.floor(random() * items.length)];

/** A rename of `from` to `to` as the service makes it (the fake's `rename_component`). */
function renameIn(model: Model, from: string, to: string): void {
  const found = model.components?.find((item) => item.id === from);
  if (!found) return;
  found.id = to;
  for (const link of model.connections ?? []) {
    if (link.from.startsWith(`${from}.`)) link.from = to + link.from.slice(from.length);
    if (link.to.startsWith(`${from}.`)) link.to = to + link.to.slice(from.length);
  }
  for (const other of model.components ?? []) {
    for (const key of ["pool", "target"]) {
      if (other.params[key] === from) other.params[key] = to;
    }
  }
}

/** Every name of a missing block the model holds, in an end or a naming setting. */
function dangling(model: Model): string[] {
  const ids = new Set((model.components ?? []).map((item) => item.id));
  const found: string[] = [];
  for (const link of model.connections ?? []) {
    for (const end of [link.from, link.to]) {
      const block = end.split(".")[0] ?? "";
      if (!ids.has(block)) found.push(`connection end ${end}`);
    }
  }
  for (const item of model.components ?? []) {
    for (const key of ["pool", "target"]) {
      const named = item.params[key];
      if (typeof named === "string" && !ids.has(named)) found.push(`${item.id}.${key} ${named}`);
    }
  }
  return found;
}

/** The keys of the marks, a rename's parts included. */
function markedKeys(session: CanvasSession): string[] {
  return session.marks().flatMap((mark) => [mark.key, ...(mark.parts ?? []).map((p) => p.key)]);
}

async function run(seed: number, blocksToo: boolean): Promise<void> {
  const random = generator(seed);
  const fake = new FakeService();
  const service = new ModelService(fake, { model: coffeeShop(), revision: 3 });
  const session = new CanvasSession(fake.client(), PID, { undoLimit: 100 });
  session.setTypes(TYPES);
  session.start();
  await vi.advanceTimersByTimeAsync(0);
  const log: string[] = [];
  let fresh = 0;
  const name = (stem: string) => {
    fresh += 1;
    return `${stem}${fresh}`;
  };
  const blocks = () => (service.model.components ?? []).map((item) => item.id);

  const outside = async (what: string, change: (model: Model) => void) => {
    log.push(`outside ${what}`);
    service.outsideWrite(change);
    fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" });
    await vi.advanceTimersByTimeAsync(0);
  };
  const own = async (what: string, edits: Edit[]) => {
    log.push(`own ${what}`);
    const before = structuredClone(session.getState().model as Model);
    await session.write(() => ({ kind: "edits", label: what, edits }));
    await vi.advanceTimersByTimeAsync(0);
    const after = session.getState().model as Model;
    const changed = changesBetween(before, after).map((item) => item.key);
    const marked = markedKeys(session);
    const wrong = changed.filter((key) => marked.includes(key));
    if (wrong.length > 0) throw new Error(`(i) own change marked: ${wrong.join(", ")}`);
    const written = JSON.stringify(changesBetween(before, after));
    const across = session
      .marks()
      .flatMap((mark) => (mark.renamed === undefined ? [] : [mark.renamed]))
      .filter(({ to }) => written.includes(`"${to}"`) || written.includes(`"${to}.`));
    if (across.length > 0) {
      const names = across.map(({ from, to }) => `${from} to ${to}`);
      throw new Error(`(iv) own write left marked the rename ${names.join(", ")}`);
    }
  };

  try {
    for (let step = 0; step < STEPS; step += 1) {
      await stepOnce();
    }
  } catch (error) {
    throw new Error(`${(error as Error).message}\n  after: ${log.join(" → ")}`);
  } finally {
    session.stop();
  }

  async function stepOnce() {
    const drawn = random();
    // Without blocks, an outside block addition or removal is an outside disconnect instead.
    const choice = !blocksToo && drawn >= 0.23 && drawn < 0.29 ? 0.3 : drawn;
    const ids = blocks();
    const block = pick(random, ids) ?? "till";
    if (choice < 0.15) {
      const to = name("r");
      await outside(`rename ${block} to ${to}`, (model) => renameIn(model, block, to));
    } else if (choice < 0.23) {
      // Between blocks the model has, so no item depends on another the review can split.
      const from = pick(random, ids) ?? "arrivals";
      await outside(`connect ${from}.out to ${block}.in`, (model) => {
        model.connections = (model.connections ?? []).filter((item) => item.from !== `${from}.out`);
        model.connections.push({ from: `${from}.out`, to: `${block}.in` });
      });
    } else if (choice < 0.26) {
      const id = name("n");
      await outside(`add ${id}`, (model) => {
        model.components = [...(model.components ?? []), { id, type: "queue", params: {} }];
      });
    } else if (choice < 0.29) {
      // A block no setting names, so the outside write itself leaves nothing dangling.
      const named = (service.model.components ?? []).flatMap((item) =>
        ["pool", "target"].map((key) => item.params[key]),
      );
      const gone = pick(
        random,
        ids.filter((id) => !named.includes(id)),
      );
      if (gone !== undefined) {
        await outside(`remove ${gone}`, (model) => {
          model.components = (model.components ?? []).filter((item) => item.id !== gone);
          model.connections = (model.connections ?? []).filter(
            (link) => !link.from.startsWith(`${gone}.`) && !link.to.startsWith(`${gone}.`),
          );
        });
      }
    } else if (choice < 0.31) {
      const link = pick(random, service.model.connections ?? []);
      if (link) {
        await outside(`disconnect ${link.from}`, (model) => {
          model.connections = (model.connections ?? []).filter((item) => item.from !== link.from);
        });
      }
    } else if (choice < 0.43) {
      const from = pick(random, ids) ?? "arrivals";
      await own(`connect ${from}.out to ${block}.in`, [
        { edit: "connect", from: `${from}.out`, to: `${block}.in` },
      ]);
    } else if (choice < 0.51) {
      const link = pick(random, service.model.connections ?? []);
      if (link) await own(`disconnect ${link.from}`, [{ edit: "disconnect", from: link.from }]);
    } else if (choice < 0.58) {
      await own(`label ${block}`, [{ edit: "set_label", id: block, label: name("L") }]);
    } else if (choice < 0.63) {
      const id = name("q");
      await own(`add ${id}`, [{ edit: "add_component", id, type: "queue", params: {} }]);
    } else if (choice < 0.74) {
      const mark = pick(random, session.marks());
      if (mark) {
        log.push(`accept ${mark.key}`);
        session.accept(mark.key);
      }
    } else if (choice < 0.9) {
      const mark = pick(random, session.marks());
      if (mark) {
        log.push(`reject ${mark.key}`);
        await session.reject(mark.key);
        await vi.advanceTimersByTimeAsync(0);
      }
    } else {
      log.push("reject all");
      const baseline = structuredClone(session.getState().baseline);
      await session.rejectAll();
      await vi.advanceTimersByTimeAsync(0);
      if (baseline !== null) {
        if (changesBetween(baseline, session.getState().model as Model).length > 0) {
          throw new Error("(iii) Reject all did not write the baseline");
        }
        if (session.marks().length > 0) throw new Error("(iii) marks after Reject all");
      }
    }
    const loose = dangling(session.getState().model as Model);
    if (loose.length > 0) throw new Error(`(ii) names a missing block: ${loose.join(", ")}`);
  }
}

async function failures(blocksToo: boolean): Promise<string[]> {
  const found: string[] = [];
  for (let seed = 1; seed <= SEQUENCES; seed += 1) {
    try {
      await run(seed, blocksToo);
    } catch (error) {
      found.push(`seed ${seed}: ${(error as Error).message}`);
    }
  }
  return found;
}

describe("the review under random sequences (fifth review of pull request 505)", () => {
  it(`keeps its invariants over ${SEQUENCES} seeded sequences of ${STEPS} steps`, async () => {
    expect(await failures(false)).toEqual([]);
  });

  // Issue 512: an item Accept or Reject can leave a connection naming a block an outside
  // write added or removed. A fix makes this pass; then it becomes a plain `it`.
  it.fails("keeps them with outside additions and removals of blocks too (issue 512)", async () => {
    expect(await failures(true)).toEqual([]);
  });
});
