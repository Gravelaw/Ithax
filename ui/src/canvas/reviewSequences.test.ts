/**
 * The review of outside changes under random sequences (fifth review of pull request 505):
 * on the coffee shop, outside renames, additions and removals, the user's own connect,
 * disconnect, label and add, and Accept, Reject and Reject all, in an order drawn from a
 * seeded generator. After every step:
 *
 * (i) the items the user's own write just changed are not marked;
 * (ii) neither the model the session holds nor its baseline names a missing block, in a
 *      connection's end or a setting that names a block (`pool`, `target`), read by this
 *      test's own oracle, not the product's `missingBlocks`;
 * (iii) Reject all leaves the model equal to the baseline it had, and nothing marked, and
 *       its notice says the baseline names a missing block exactly when the oracle does;
 * (iv) no write of the user's own leaves marked a rename it wrote across: one whose renamed
 *      block it changed, or an item naming it (judge's decision, option B limited to the
 *      rename);
 * (v) a refused Accept or Reject (judge's decisions C and its extension to Accept) changes
 *     no model, baseline or revision, and Reject all then succeeds;
 * (vi) a block an outside write renamed, alone or through renames since, is never marked
 *      as a removal while its new name is marked as an addition: the review reads the
 *      rename as a rename (review r641b).
 *
 * Undo and redo are drawn too, and every invariant holds after them (review r641b).
 *
 * Outside additions and removals of connections are drawn with the renames. Outside
 * additions and removals of blocks are drawn in a third run: there an item Accept or Reject
 * could leave a connection naming a block the outside write added or removed (issue 512),
 * which the refusals and the take-in of an added block the user's own write builds on now
 * prevent. A fourth run makes every outside step but a rename an addition of blocks that name
 * each other (a server and its pool, a failure and its server), favours those blocks in its
 * renames and connects, and lets a server name a pool the model has: the take-in brings what
 * an item taken in names, an added block or a rename's new name (reviews r640a and r640b).
 *
 * The enumerated cases of the earlier reviews each missed the next one; these sequences
 * reach them without naming them. Seeds are fixed, so a failure names its sequence.
 */
import { isDeepStrictEqual } from "node:util";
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
  for (const goal of metricHolders(model)) {
    if (goal.metric?.startsWith(`${from}.`)) goal.metric = to + goal.metric.slice(from.length);
  }
}

/** The model's objectives and constraints, each with its `metric`. */
function metricHolders(model: Model): { metric?: string }[] {
  return [model.objectives, model.constraints].flatMap((list) =>
    Array.isArray(list) ? (list as { metric?: string }[]) : [],
  );
}

/** Every name of a missing block the model holds, in an end or a naming setting. */
function dangling(model: Model): string[] {
  return named(model).map(({ text }) => text);
}

/** Each name of a missing block the model holds, with the words (ii) reports it in. */
function named(model: Model): { text: string; block: string }[] {
  const ids = new Set((model.components ?? []).map((item) => item.id));
  const found: { text: string; block: string }[] = [];
  const add = (text: string, block: string) => {
    if (!ids.has(block)) found.push({ text, block });
  };
  for (const link of model.connections ?? []) {
    for (const end of [link.from, link.to]) add(`connection end ${end}`, end.split(".")[0] ?? "");
  }
  const goals = [model.objectives, model.constraints].flatMap((list) =>
    Array.isArray(list) ? (list as { metric?: string }[]) : [],
  );
  for (const item of goals) {
    const block = String(item.metric ?? "").split(".")[0] ?? "";
    // `model.<measure>` is the whole process model's metric (spec 2), not a block's.
    if (block !== "model") add(`metric ${item.metric}`, block);
  }
  for (const item of model.components ?? []) {
    for (const key of ["pool", "target"]) {
      const named = item.params[key];
      if (typeof named === "string") add(`${item.id}.${key} ${named}`, named);
    }
  }
  return found;
}

/** The keys of the marks, a rename's parts included. */
function markedKeys(session: CanvasSession): string[] {
  return session.marks().flatMap((mark) => [mark.key, ...(mark.parts ?? []).map((p) => p.key)]);
}

/** What a run draws and checks: outside block additions and removals; the baseline half of (ii). */
interface Run {
  blocksToo: boolean;
  baselineToo: boolean;
  /** Every outside step but a rename adds blocks that name each other (review r640a). */
  chains?: boolean;
}

async function run(seed: number, { blocksToo, baselineToo, chains = false }: Run): Promise<void> {
  const random = generator(seed);
  const fake = new FakeService();
  // An objective on the whole model's metric, `model.<measure>`, which names no block.
  // The chains run also has a constraint on a block's metric, which a rename takes along
  // (review r641a).
  const start = {
    ...coffeeShop(),
    objectives: [{ id: "w", metric: "model.wip.mean" }],
    ...(chains ? { constraints: [{ id: "busy", metric: "till.utilization", max: 0.9 }] } : {}),
  };
  const service = new ModelService(fake, { model: start, revision: 3 });
  const session = new CanvasSession(fake.client(), PID, { undoLimit: 100 });
  session.setTypes(TYPES);
  session.start();
  await vi.advanceTimersByTimeAsync(0);
  const log: string[] = [];
  /** Each block an outside write renamed, by its old name, with its name now. */
  const renamedTo = new Map<string, string>();
  const rename = (from: string, to: string) => {
    for (const [old, now] of renamedTo) if (now === from) renamedTo.set(old, to);
    renamedTo.set(from, to);
  };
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
    for (let step = 0; step < (chains ? 2 * STEPS : STEPS); step += 1) {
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
    // With chains, every outside step but a rename is an outside addition of a chain.
    const choice = chains
      ? drawn >= 0.15 && drawn < 0.31
        ? 0.24
        : drawn
      : !blocksToo && drawn >= 0.23 && drawn < 0.29
        ? 0.3
        : drawn;
    const ids = blocks();
    // The chains run favours a pool or a server it added, so that one is renamed, then named
    // by a server added after, then connected to (review r640b).
    const favoured = (service.model.components ?? []).filter(
      (item) => item.type === "resource_pool" || /^n\d+s$/.test(item.id),
    );
    const block =
      (chains && random() < 0.5 ? pick(random, favoured)?.id : undefined) ??
      pick(random, ids) ??
      "till";
    if (choice < 0.15) {
      const to = name("r");
      rename(block, to);
      await outside(`rename ${block} to ${to}`, (model) => renameIn(model, block, to));
      // The chains run then renames, half the time, the block the renamed one names (its
      // pool or target), so a rename is seen only through another (review r641b).
      const params = service.model.components?.find((item) => item.id === to)?.params ?? {};
      const named = [params.pool, params.target].find(
        (value): value is string => typeof value === "string" && blocks().includes(value),
      );
      if (chains && named !== undefined && random() < 0.5) {
        const next = name("r");
        rename(named, next);
        await outside(`rename ${named} to ${next}`, (model) => renameIn(model, named, next));
      }
    } else if (choice < 0.23) {
      // Between blocks the model has, so no item depends on another the review can split.
      // Only when both blocks exist: with every block removed, the fallback names would make
      // the outside write itself name missing blocks (blocks seed 6749, M21 stabilisation).
      const from = pick(random, ids) ?? "arrivals";
      if (ids.includes(from) && ids.includes(block)) {
        await outside(`connect ${from}.out to ${block}.in`, (model) => {
          model.connections = (model.connections ?? []).filter(
            (item) => item.from !== `${from}.out`,
          );
          model.connections.push({ from: `${from}.out`, to: `${block}.in` });
        });
      }
    } else if (choice < 0.26) {
      // Only the chains run draws the shape, so the other runs keep their sequences: a
      // server and the pool it names, or a failure naming that server too (review r640a).
      // Half its servers name a pool the model has, which may be marked as renamed or added
      // (review r640b).
      const shape = chains ? 0.5 + random() / 2 : 0;
      const pools = (service.model.components ?? []).filter((i) => i.type === "resource_pool");
      const reused = chains && random() < 0.5 ? pick(random, pools)?.id : undefined;
      const id = name("n");
      const added =
        shape < 0.5
          ? [{ id, type: "queue", params: {} }]
          : [
              ...(reused === undefined
                ? [{ id: `${id}p`, type: "resource_pool", params: { capacity: 1 } }]
                : []),
              {
                id: `${id}s`,
                type: "server",
                params: { capacity: 1, pool: reused ?? `${id}p` },
              },
              ...(shape < 0.75
                ? []
                : [{ id: `${id}f`, type: "failure", params: { target: `${id}s` } }]),
            ];
      await outside(`add ${added.map((item) => item.id).join(", ")}`, (model) => {
        model.components = [...(model.components ?? []), ...added];
      });
    } else if (choice < 0.29) {
      // A block no setting names, so the outside write itself leaves nothing dangling.
      const named = [
        ...(service.model.components ?? []).flatMap((item) =>
          ["pool", "target"].map((key) => item.params[key]),
        ),
        ...metricHolders(service.model).map((goal) => goal.metric?.split(".")[0]),
      ];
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
    } else if (choice < 0.9) {
      const mark = pick(random, session.marks());
      if (mark) {
        const accepting = choice < 0.74;
        log.push(`${accepting ? "accept" : "reject"} ${mark.key}`);
        // Only what (v) compares: the state also holds the component types, slow to copy.
        const { model, baseline, revision, reviewNotice } = session.getState();
        const was = structuredClone({ model, baseline, revision, reviewNotice });
        if (accepting) session.accept(mark.key);
        else await session.reject(mark.key);
        await vi.advanceTimersByTimeAsync(0);
        const now = session.getState();
        if ((now.reviewNotice?.seq ?? 0) !== (was.reviewNotice?.seq ?? 0)) {
          if (
            changesBetween(was.model as Model, now.model as Model).length > 0 ||
            !isDeepStrictEqual(was.baseline, now.baseline) ||
            was.revision !== now.revision
          ) {
            throw new Error("(v) a refusal changed the model, the baseline or the revision");
          }
          await rejectAll("(v) ");
        }
      }
    } else if (choice < 0.94 && session.getState().undoLabel !== null) {
      // Undo and redo, so the invariants hold after a take-in or an Accept is followed by one
      // (review r641b).
      log.push("undo");
      await session.undo();
      await vi.advanceTimersByTimeAsync(0);
    } else if (choice < 0.97 && session.getState().redoLabel !== null) {
      log.push("redo");
      await session.redo();
      await vi.advanceTimersByTimeAsync(0);
    } else {
      await rejectAll("");
    }
    // A name back in the model, or a new name gone from it, is no longer a rename to check.
    for (const [old, now] of renamedTo) {
      if (blocks().includes(old) || !blocks().includes(now)) renamedTo.delete(old);
    }
    const keys = new Set(session.marks().map((mark) => mark.key));
    // Checked only where the rename alone explains the change and nothing else could match:
    // the baseline's old block, renamed through the renames the harness made, is the block
    // shown; and it is the only marked removal, and the new one the only marked addition,
    // of its type (spec 3: a block also changed otherwise, or one of two alike, stays a
    // removal and an addition).
    const base = session.getState().baseline?.components ?? [];
    const shown = service.model.components ?? [];
    const marked = (list: typeof shown, type: string) =>
      list.filter((item) => item.type === type && keys.has(`list:components:${item.id}`));
    const through = (params: Record<string, unknown>) =>
      Object.fromEntries(
        Object.entries(params).map(([key, value]) => [
          key,
          typeof value === "string" ? (renamedTo.get(value) ?? value) : value,
        ]),
      );
    for (const [old, now] of renamedTo) {
      const was = base.find((item) => item.id === old);
      const is = shown.find((item) => item.id === now);
      if (was === undefined || is === undefined || was.type !== is.type) continue;
      if (!isDeepStrictEqual(through(was.params), is.params)) continue;
      const unique = (type: string) =>
        marked(base, type).length <= 1 && marked(shown, type).length <= 1;
      if (!unique(was.type)) continue;
      // A block it names that was renamed must be unique too, or the chain is ambiguous.
      const named = Object.values(was.params).flatMap((value) => {
        const block = typeof value === "string" && renamedTo.has(value) ? value : undefined;
        return base.filter((item) => item.id === block);
      });
      if (!named.every((item) => unique(item.type))) continue;
      // A named block whose new name the baseline already has (accepted as an addition) makes
      // the change more than the rename (review r641c).
      if (named.some((item) => base.some((other) => other.id === renamedTo.get(item.id)))) continue;
      if (keys.has(`list:components:${old}`) && keys.has(`list:components:${now}`))
        throw new Error(
          `(vi) the rename of ${old} to ${now} is marked as a removal and an addition`,
        );
    }
    const { model, baseline } = session.getState();
    const loose = dangling(model as Model);
    if (loose.length > 0) throw new Error(`(ii) names a missing block: ${loose.join(", ")}`);
    const based = baseline === null ? [] : dangling(baseline);
    if (baselineToo && based.length > 0)
      throw new Error(`(ii) the baseline names a missing block: ${based.join(", ")}`);
  }

  async function rejectAll(why: string) {
    log.push("reject all");
    const baseline = structuredClone(session.getState().baseline);
    await session.rejectAll();
    await vi.advanceTimersByTimeAsync(0);
    if (baseline !== null) {
      if (changesBetween(baseline, session.getState().model as Model).length > 0) {
        throw new Error(`${why}(iii) Reject all did not write the baseline`);
      }
      if (session.marks().length > 0) throw new Error(`${why}(iii) marks after Reject all`);
      // Its notice says the baseline names a missing block exactly when the oracle does.
      const said = session.getState().reviewNotice?.text.startsWith("Reject all restored") ?? false;
      if (said !== dangling(baseline).length > 0) {
        throw new Error(`${why}(iii) Reject all's notice disagrees with the oracle`);
      }
    }
  }
}

/** The `seeds` whose run fails, with why. */
async function failures(options: Run, seeds: readonly number[]): Promise<string[]> {
  const found: string[] = [];
  for (const seed of seeds) {
    try {
      await run(seed, options);
    } catch (error) {
      found.push(`seed ${seed}: ${(error as Error).message}`);
    }
  }
  return found;
}

const SEEDS = Array.from({ length: SEQUENCES }, (_, index) => index + 1);
/**
 * The chains run is cheap and its cases are rare, so it runs four times the seeds (r640b),
 * and the seeds past them that found a bug, so CI keeps reaching each case: a rename seen
 * only once another mark is taken in (review r641a; 3210, 7269 and 11026 failed on main),
 * and an undo past a rename's Accept (review r641c, 11268).
 */
const CHAIN_SEEDS = [
  ...Array.from({ length: 4 * SEQUENCES }, (_, index) => index + 1),
  3210,
  5764,
  7269,
  11026,
  18409,
  11268,
];
const MAIN: Run = { blocksToo: false, baselineToo: false };
const BASELINE: Run = { blocksToo: false, baselineToo: true };
const BLOCKS: Run = { blocksToo: true, baselineToo: true };
const CHAINS: Run = { blocksToo: true, baselineToo: true, chains: true };
/** What each run is and keeps, its sequences and their steps. */
const RUNS = [
  ["main", "(i), (ii) for the model, (iii), (iv) and (v)", MAIN, SEEDS, STEPS],
  ["baseline", "(ii) for the baseline too", BASELINE, SEEDS, STEPS],
  ["blocks", "all of them, with outside additions and removals of blocks", BLOCKS, SEEDS, STEPS],
  ["chains", "all of them, with blocks that name each other", CHAINS, CHAIN_SEEDS, 2 * STEPS],
] as const;

/**
 * Each run is split into tests of at most this many sequences, so each has the time limit to
 * itself: the 606 of the chains run in one test took 3.2 s of its 5 s on an idle machine, and
 * passed it on a busy one (issue 672).
 */
const PART = 50;
const parts = (seeds: readonly number[]): (readonly number[])[] =>
  Array.from({ length: Math.ceil(seeds.length / PART) }, (_, index) =>
    seeds.slice(index * PART, (index + 1) * PART),
  );

describe("the review under random sequences (fifth review of pull request 505)", () => {
  it("runs 150 sequences of each run and 606 of the chains, each once", () => {
    const counts = RUNS.map(([name, _what, _options, seeds]) => {
      expect(parts(seeds).flat()).toEqual(seeds);
      return [name, new Set(seeds).size];
    });
    expect(counts).toEqual([
      ["main", 150],
      ["baseline", 150],
      ["blocks", 150],
      ["chains", 606],
    ]);
  });

  describe.each(RUNS)("%s: keeps %s", (_name, _what, options, seeds, steps) => {
    it.each(parts(seeds).map((part, index) => [index + 1, part.length, part] as const))(
      `part %i: over %i sequences of ${steps} steps`,
      async (_part, _sequences, part) => {
        expect(await failures(options, part)).toEqual([]);
      },
    );
  });
});
