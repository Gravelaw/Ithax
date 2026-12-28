import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import renameCases from "../../../tests/fixtures/rename_cases.json";
import type { Edit, Model } from "../api/types";
import componentTypes from "../test/component-types.json";
import { applyEdit, coffeeShop, ModelService, PID } from "../test/fakeModel";
import { FakeService } from "../test/fakes";
import { adopt, changesBetween, missingBlocks, type RenameTypes } from "./review";
import { CanvasSession, clientsOf, MOVE_BURST_MS, RETRY_MS, VALIDATE_MS } from "./session";

/** The process types the schema serves, which the review reads a rename from. */
const TYPES: RenameTypes = componentTypes;
const CASES = renameCases.cases as unknown as { name: string; before: Model; after: Model }[];
const CASE_TYPES = renameCases.types as unknown as RenameTypes;

const MODEL = `/v1/projects/${PID}/model`;
const EDITS = `/v1/projects/${PID}/model/edits`;
const VALIDATE = `/v1/projects/${PID}/validate`;

function setup(limit = 100) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model: coffeeShop(), revision: 3 });
  const session = new CanvasSession(fake.client(), PID, { undoLimit: limit });
  return { fake, service, session };
}

const label = (id: string, text: string): Edit => ({ edit: "set_label", id, label: text });

function write(session: CanvasSession, edits: Edit[], name = "change") {
  return session.write(() => ({ kind: "edits", label: name, edits }));
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("the canvas's session with the service", () => {
  it("loads the model, opens the project's events and validates at once", async () => {
    const { fake, service, session } = setup();
    service.validateIssues = () => [
      {
        code: "W201",
        severity: "warning",
        component: "till",
        path: "/components/1",
        message: "x",
        hint: null,
      },
    ];
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState()).toMatchObject({ status: "ready", revision: 3, checking: false });
    expect(session.getState().model?.components).toHaveLength(3);
    expect(fake.sockets[0]?.url).toBe(`ws://127.0.0.1:8765/v1/projects/${PID}/events`);
    expect(fake.requested("POST", VALIDATE)).toHaveLength(1);
    expect(session.getState().issues.map((issue) => issue.code)).toEqual(["W201"]);
    session.stop();
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.sockets[0]?.closedWith).toBe(1000);
  });

  it("says why the model cannot be loaded, as the service said it", async () => {
    const fake = new FakeService();
    const session = new CanvasSession(fake.client(), "gone", { undoLimit: 100 });
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    const state = session.getState();
    expect(state.status).toBe("unavailable");
    expect(state.loadProblem).toMatchObject({ kind: "refused", error: { code: "E185" } });
    expect(fake.sockets).toHaveLength(0);
  });

  it("takes one write at a time: a change asked while one awaits its answer is refused", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(session.canWrite()).toBe(true);
    const first = write(session, [label("till", "Till")]);
    expect(session.getState()).toMatchObject({ saving: true, busy: true });
    expect(session.canWrite()).toBe(false);
    expect(await write(session, [label("exit", "Door")])).toBeNull();
    expect(await session.undo()).toBeNull();
    expect(await session.redo()).toBeNull();
    expect(await session.move(new Map([["exit", { x: 0, y: 0 }]]))).toBeNull();
    await first;
    expect(session.getState()).toMatchObject({ saving: false, busy: false, revision: 4 });
    await write(session, [label("exit", "Door")]);
    expect(fake.requested("POST", EDITS).map((request) => request.body)).toEqual([
      { edits: [label("till", "Till")], base_revision: 3 },
      { edits: [label("exit", "Door")], base_revision: 4 },
    ]);
    expect(session.getState().model?.components?.map((item) => item.label)).toEqual([
      undefined,
      "Till",
      "Door",
    ]);
  });

  it("builds a write from the model shown, and sends nothing for a plan of nothing", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    await write(session, [label("till", "A")]);
    const seen: (string | undefined)[] = [];
    expect(
      await session.write((model: Model) => {
        seen.push(model.components?.[1]?.label);
        return null;
      }),
    ).toBeNull();
    expect(seen).toEqual(["A"]);
    expect(session.getState().busy).toBe(false);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
  });

  it("validates half a second after the last write and drops older answers", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("POST", VALIDATE)).toHaveLength(1);
    await write(session, [label("till", "A")]);
    await vi.advanceTimersByTimeAsync(VALIDATE_MS - 100);
    await write(session, [label("till", "B")]);
    expect(session.getState().checking).toBe(true);
    await vi.advanceTimersByTimeAsync(VALIDATE_MS - 1);
    expect(fake.requested("POST", VALIDATE)).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(fake.requested("POST", VALIDATE)).toHaveLength(2);
    expect(session.getState().checking).toBe(false);
  });

  it("asks again when the answer is for another revision, or when there was none", async () => {
    const { fake, service, session } = setup();
    let calls = 0;
    fake.on(`POST ${VALIDATE}`, () => {
      calls += 1;
      if (calls === 1) return { status: 200, body: { revision: 2, issues: [] } };
      if (calls === 2) return "unreachable";
      return { status: 200, body: { revision: service.revision, issues: [] } };
    });
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState().checking).toBe(true);
    await vi.advanceTimersByTimeAsync(VALIDATE_MS);
    expect(calls).toBe(2);
    expect(session.getState().checking).toBe(true);
    await vi.advanceTimersByTimeAsync(RETRY_MS);
    expect(calls).toBe(3);
    expect(session.getState().checking).toBe(false);
  });

  it("shows a validation refusal's issues", async () => {
    const { fake, session } = setup();
    fake.answer(
      `POST ${VALIDATE}`,
      {
        error: { code: "E186", message: "No." },
        issues: [
          {
            code: "E100",
            severity: "error",
            component: null,
            path: "/x",
            message: "m",
            hint: null,
          },
        ],
      },
      400,
    );
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState().issues.map((issue) => issue.code)).toEqual(["E100"]);
  });

  it("undoes and redoes by writing whole models with base_revision", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    const before = structuredClone(service.model);
    await write(session, [label("till", "Till")], "label till");
    const after = structuredClone(service.model);
    expect(session.getState().undoLabel).toBe("label till");
    await session.undo();
    const undo = fake.requested("PUT", MODEL)[0];
    expect(undo?.search).toBe("?base_revision=4");
    expect(undo?.body).toEqual(before);
    expect(session.getState()).toMatchObject({
      undoLabel: null,
      redoLabel: "label till",
      revision: 5,
    });
    await session.redo();
    const redo = fake.requested("PUT", MODEL)[1];
    expect(redo?.search).toBe("?base_revision=5");
    expect(redo?.body).toEqual(after);
    expect(session.getState()).toMatchObject({ undoLabel: "label till", redoLabel: null });
    // A new action clears the redo steps.
    await session.undo();
    await write(session, [label("exit", "Door")], "label exit");
    expect(session.getState()).toMatchObject({ undoLabel: "label exit", redoLabel: null });
    expect(await session.redo()).toBeNull();
  });

  it("keeps as many steps as Settings says", async () => {
    const { session } = setup(2);
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    for (const text of ["a", "b", "c"]) await write(session, [label("till", text)], text);
    await session.undo();
    await session.undo();
    expect(session.getState().undoLabel).toBeNull();
    expect(await session.undo()).toBeNull();
    // A smaller limit keeps the nearest steps.
    session.setUndoLimit(1);
    expect(session.getState().redoLabel).toBe("b");
    await session.redo();
    expect(await session.redo()).toBeNull();
  });

  it("keeps the model and its steps when the service refuses an edit", async () => {
    const { session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    const result = await write(session, [{ edit: "rename_component", id: "till", new_id: "exit" }]);
    expect(result).toMatchObject({ kind: "refused", error: { code: "E180" } });
    const state = session.getState();
    expect(state.refusal).toBe(result);
    expect(state.revision).toBe(3);
    expect(state.undoLabel).toBeNull();
    await write(session, [label("till", "T")]);
    expect(session.getState().refusal).toBeNull();
  });

  it("is read-only while a write gets no answer, and sends it again every 2 seconds", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    service.unreachable = true;
    const pending = write(session, [label("till", "T")]);
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState().failing).toBe(true);
    expect(await write(session, [label("exit", "E")])).toBeNull();
    expect(await session.undo()).toBeNull();
    await vi.advanceTimersByTimeAsync(RETRY_MS);
    expect(fake.requested("POST", EDITS)).toHaveLength(2);
    service.unreachable = false;
    await vi.advanceTimersByTimeAsync(RETRY_MS);
    expect((await pending)?.kind).toBe("ok");
    const sent = fake.requested("POST", EDITS).map((request) => request.body);
    expect(sent).toEqual([
      { edits: [label("till", "T")], base_revision: 3 },
      { edits: [label("till", "T")], base_revision: 3 },
      { edits: [label("till", "T")], base_revision: 3 },
    ]);
    expect(session.getState()).toMatchObject({ failing: false, revision: 4 });
  });

  it("counts a data event and validates again, with no reload of the model (issue 266)", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(VALIDATE_MS);
    const checks = fake.requested("POST", VALIDATE).length;
    fake.sockets[0]?.emit({ type: "data", file: "a.csv", change: "imported", client: "ui" });
    await vi.advanceTimersByTimeAsync(VALIDATE_MS);
    expect(session.getState().dataChanges).toBe(1);
    expect(fake.requested("POST", VALIDATE).length).toBe(checks + 1);
    expect(fake.requested("GET", MODEL)).toHaveLength(1);
  });

  it("validates only once a write has its answer (issue 589)", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(VALIDATE_MS);
    const checks = fake.requested("POST", VALIDATE).length;
    const release = fake.holdWrites();
    const pending = write(session, [label("till", "T")]);
    fake.sockets[0]?.emit({ type: "data", file: "a.csv", change: "imported", client: "ui" });
    await vi.advanceTimersByTimeAsync(4 * VALIDATE_MS);
    expect(fake.requested("POST", VALIDATE)).toHaveLength(checks);
    release();
    await pending;
    await vi.advanceTimersByTimeAsync(4 * VALIDATE_MS);
    expect(fake.requested("POST", VALIDATE).length).toBeGreaterThan(checks);
  });

  it("reloads and clears undo on a revision it did not write, and ignores its own", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    const socket = fake.sockets[0];
    socket?.emit({ type: "model", revision: 3, client: null });
    // An event for the canvas's own write, even one arriving before the answer.
    const own = write(session, [label("till", "T")]);
    socket?.emit({ type: "model", revision: 4, client: "ui" });
    socket?.emit({ type: "run", run_id: "r", state: "queued" });
    await own;
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("GET", MODEL)).toHaveLength(1);
    expect(session.getState()).toMatchObject({ reloads: 0, undoLabel: "change" });

    service.outsideWrite((model) => {
      model.components?.pop();
    });
    socket?.emit({ type: "model", revision: 5, client: "mcp" });
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("GET", MODEL)).toHaveLength(2);
    expect(session.getState()).toMatchObject({ reloads: 1, revision: 5, undoLabel: null });
    expect(session.getState().model?.components).toHaveLength(2);
  });

  it("judges another client's revision, announced during a write, once the write answers", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    const own = write(session, [label("till", "T")]);
    service.outsideWrite(() => undefined);
    fake.sockets[0]?.emit({ type: "model", revision: 5, client: "mcp" });
    expect(fake.requested("GET", MODEL)).toHaveLength(1);
    await own;
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("GET", MODEL)).toHaveLength(2);
    expect(session.getState()).toMatchObject({ reloads: 1, busy: false, undoLabel: null });
  });

  it("reloads once for a revision the service does not have, then trusts the service", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    fake.sockets[0]?.emit({ type: "model", revision: 99, client: "mcp" });
    await vi.advanceTimersByTimeAsync(RETRY_MS);
    expect(fake.requested("GET", MODEL)).toHaveLength(2);
    expect(session.getState()).toMatchObject({ busy: false, revision: 3, reloads: 1 });
  });

  it("reads again when a newer revision is announced while a reload is under way", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    let reads = 0;
    fake.on(`GET ${MODEL}`, () => {
      reads += 1;
      const answer = { model: structuredClone(service.model), revision: service.revision };
      if (reads === 1) {
        // Another write lands, and is announced, after this read was answered.
        service.outsideWrite((model) => {
          model.components?.pop();
        });
        fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" });
      }
      return { status: 200, body: answer };
    });
    service.outsideWrite(() => undefined);
    fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" });
    await vi.advanceTimersByTimeAsync(0);
    expect(reads).toBe(2);
    expect(session.getState()).toMatchObject({ revision: 5, busy: false, reloads: 2 });
    expect(session.getState().model?.components).toHaveLength(2);
  });

  it("reloads and clears undo when its write raced another (409 E181)", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    await write(session, [label("till", "T")]);
    service.outsideWrite(() => undefined);
    const result = await write(session, [label("exit", "E")]);
    expect(result).toMatchObject({ kind: "refused", error: { code: "E181" } });
    expect(fake.requested("GET", MODEL)).toHaveLength(2);
    expect(session.getState()).toMatchObject({ revision: 5, undoLabel: null, refusal: result });
  });

  it("sends each move at once; moves of the same blocks close together are one undo step", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    const before = structuredClone(service.model);
    await session.move(new Map([["exit", { x: 488, y: 0 }]]), true);
    await vi.advanceTimersByTimeAsync(MOVE_BURST_MS - 100);
    await session.move(new Map([["exit", { x: 496, y: 0 }]]), true);
    expect(fake.requested("POST", EDITS).map((request) => request.body)).toEqual([
      { edits: [{ edit: "set_ui", id: "exit", ui: { x: 488, y: 0 } }], base_revision: 3 },
      { edits: [{ edit: "set_ui", id: "exit", ui: { x: 496, y: 0 } }], base_revision: 4 },
    ]);
    expect(session.getState().undoLabel).toBe("move exit");
    await session.undo();
    expect(fake.requested("PUT", MODEL)[0]?.body).toEqual(before);
    expect(session.getState()).toMatchObject({ undoLabel: null, redoLabel: "move exit" });
  });

  it("makes separate steps of moves apart in time, of other blocks, or with a write between", async () => {
    const { session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    await session.move(new Map([["exit", { x: 1, y: 0 }]]), true);
    await vi.advanceTimersByTimeAsync(MOVE_BURST_MS);
    await session.move(new Map([["exit", { x: 2, y: 0 }]]), true);
    await session.move(new Map([["till", { x: 3, y: 0 }]]), true);
    await write(session, [label("till", "T")]);
    await session.move(new Map([["till", { x: 4, y: 0 }]]), true);
    await session.move(new Map([["till", { x: 5, y: 0 }]]));
    let undone = 0;
    while (session.getState().undoLabel !== null && undone < 10) {
      await session.undo();
      undone += 1;
    }
    // exit 1; exit 2 (apart in time); till 3 (another block); the write; till 4 (after a
    // write); till 5 (a drag's end, never part of a burst).
    expect(undone).toBe(6);
    expect(await session.move(new Map())).toBeNull();
  });

  it("retries a move while the service does not answer, as any write", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    service.unreachable = true;
    const move = session.move(new Map([["exit", { x: 8, y: 8 }]]), true);
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState()).toMatchObject({ failing: true, busy: true });
    expect(await session.move(new Map([["exit", { x: 16, y: 8 }]]), true)).toBeNull();
    await vi.advanceTimersByTimeAsync(RETRY_MS);
    service.unreachable = false;
    await vi.advanceTimersByTimeAsync(RETRY_MS);
    expect((await move)?.kind).toBe("ok");
    expect(service.component("exit")?.ui).toEqual({ x: 8, y: 8 });
    expect(fake.requested("POST", EDITS)).toHaveLength(3);
    expect(session.getState()).toMatchObject({
      failing: false,
      busy: false,
      undoLabel: "move exit",
    });
  });

  it("answers the write in flight when it stops, then closes", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    void write(session, [label("till", "T")]);
    session.stop();
    session.stop();
    expect(await write(session, [label("arrivals", "A")])).toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    expect(service.revision).toBe(4);
    expect(fake.sockets[0]?.closedWith).toBe(1000);
  });

  it("does not retry a write with no answer once stopped", async () => {
    const { fake, service, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    service.unreachable = true;
    void write(session, [label("till", "T")]);
    session.stop();
    await vi.advanceTimersByTimeAsync(RETRY_MS * 3);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    fake.sockets[0]?.emit({ type: "model", revision: 9, client: "mcp" });
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("GET", MODEL)).toHaveLength(1);
  });

  it("says when the project's events stop", async () => {
    const { fake, session } = setup();
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    fake.sockets[0]?.serverClose(1011, "gone");
    expect(session.getState().eventsClosed).toBe("gone");
  });
});

describe("the review of an outside change (AKS-137)", () => {
  async function opened() {
    const parts = setup();
    parts.session.start();
    await vi.advanceTimersByTimeAsync(0);
    return parts;
  }

  function outside(
    fake: FakeService,
    service: ModelService,
    change: (model: Model) => void,
    client: string | null = "mcp",
  ) {
    service.outsideWrite(change);
    fake.sockets[0]?.emit({ type: "model", revision: service.revision, client });
  }

  const capacity =
    (value = 2) =>
    (model: Model) => {
      const till = model.components?.find((item) => item.id === "till");
      if (till) till.params.capacity = value;
    };

  const renamed = (from: string, to: string) => (model: Model) => {
    const found = model.components?.find((item) => item.id === from);
    if (found) found.id = to;
    for (const connection of model.connections ?? []) {
      if (connection.from.startsWith(`${from}.`))
        connection.from = to + connection.from.slice(from.length);
      if (connection.to.startsWith(`${from}.`))
        connection.to = to + connection.to.slice(from.length);
    }
  };

  it("marks what another client changed and names the client, keeping its own writes out", async () => {
    const { fake, service, session } = await opened();
    const own = write(session, [label("till", "T")]);
    fake.sockets[0]?.emit({ type: "model", revision: 4, client: "ui" });
    await own;
    outside(fake, service, capacity(), "script");
    await vi.advanceTimersByTimeAsync(0);
    const state = session.getState();
    expect(state.outside).toMatchObject({ from: 4, to: 5, conflict: false });
    expect(clientsOf(state)).toEqual(["script"]);
    expect(session.marks().map((item) => item.key)).toEqual(["list:components:till"]);
    expect(state.undoLabel).toBeNull();
  });

  it("takes a 409 E181 as an outside change, with the client of the event", async () => {
    const { fake, service, session } = await opened();
    service.outsideWrite(capacity());
    await write(session, [label("till", "T")]);
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState().outside).toMatchObject({ from: 3, to: 4, conflict: true });
    expect(clientsOf(session.getState())).toEqual([]);
    fake.sockets[0]?.emit({ type: "model", revision: 4, client: "mcp" });
    expect(clientsOf(session.getState())).toEqual(["mcp"]);
    expect(session.marks()).toHaveLength(1);
  });

  it("accepts into the baseline without writing, and refuses while a write awaits its answer", async () => {
    const { fake, service, session } = await opened();
    outside(fake, service, (model) => {
      capacity()(model);
      model.meta = { name: "Cafe" };
    });
    await vi.advanceTimersByTimeAsync(0);
    const [first, second] = session.marks();
    const release = fake.holdWrites();
    const pending = write(session, [label("exit", "E")]);
    expect(session.accept(first?.key ?? "")).toBe(false);
    expect(session.acceptAll()).toBe(false);
    expect(session.marks()).toHaveLength(2);
    release();
    await pending;
    const writes = fake.requests.length;
    expect(session.accept(first?.key ?? "")).toBe(true);
    expect(session.marks().map((item) => item.key)).toEqual([second?.key]);
    expect(session.acceptAll()).toBe(true);
    expect(session.marks()).toEqual([]);
    expect(session.getState().baseline).toBeNull();
    expect(fake.requests.length).toBe(writes);
  });

  it("rejects one item with a whole-model write and base_revision, as one undo step", async () => {
    const { fake, service, session } = await opened();
    outside(fake, service, (model) => {
      capacity()(model);
      model.components?.push({ id: "queue_1", type: "queue", params: {} });
    });
    await vi.advanceTimersByTimeAsync(0);
    await session.reject("list:components:till");
    const put = fake.requested("PUT", MODEL).at(-1);
    expect(put?.search).toBe("?base_revision=4");
    expect(service.component("till")?.params.capacity).toEqual({ $param: "tills" });
    expect(service.component("queue_1")).toBeDefined();
    expect(session.marks().map((item) => item.key)).toEqual(["list:components:queue_1"]);
    expect(session.getState().undoLabel).toBe("reject the change to block till");
    // Reject all writes the baseline.
    await session.rejectAll();
    expect(fake.requested("PUT", MODEL).at(-1)?.body).toEqual(coffeeShop());
    expect(service.model).toEqual(coffeeShop());
    expect(session.marks()).toEqual([]);
  });

  it("folds the user's own writes into the baseline, ending the mark of an item it changes", async () => {
    const { fake, service, session } = await opened();
    outside(fake, service, (model) => {
      capacity()(model);
      model.meta = { name: "Cafe" };
    });
    await vi.advanceTimersByTimeAsync(0);
    await write(session, [label("till", "Mine")]);
    await write(session, [label("exit", "Door")]);
    expect(session.marks().map((item) => item.key)).toEqual(["top:meta"]);
    // Reject all keeps the user's own changes: only the outside change goes.
    await session.rejectAll();
    expect(service.model.meta).toEqual({ name: "Shop" });
    expect(service.component("exit")?.label).toBe("Door");
    expect(service.component("till")?.label).toBe("Mine");
  });

  it("compares later outside changes with the same baseline, so they compose", async () => {
    const { fake, service, session } = await opened();
    outside(fake, service, capacity(2));
    await vi.advanceTimersByTimeAsync(0);
    outside(
      fake,
      service,
      (model) => {
        capacity(3)(model);
        model.meta = { name: "Cafe" };
      },
      "ui",
    );
    await vi.advanceTimersByTimeAsync(0);
    expect(session.getState().outside).toMatchObject({ from: 4, to: 5 });
    expect(clientsOf(session.getState())).toEqual(["ui"]);
    expect(session.marks().map((item) => item.key)).toEqual(["top:meta", "list:components:till"]);
    await session.reject("list:components:till");
    expect(service.component("till")?.params.capacity).toEqual({ $param: "tills" });
    // A change the other client puts back is no longer marked.
    outside(fake, service, (model) => {
      model.meta = { name: "Shop" };
    });
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks()).toEqual([]);
    expect(session.getState().baseline).toBeNull();
  });

  /** A write of `edits` by another client, whose event says what it `renames`. */
  function outsideEdits(service: ModelService, edits: Edit[]) {
    const renames = edits.flatMap((edit) => {
      if (edit.edit !== "rename_component" && edit.edit !== "rename_parameter") return [];
      const kind = edit.edit === "rename_component" ? "component" : "parameter";
      return [{ kind, from: edit.id, to: edit.new_id } as const];
    });
    service.outsideWrite((model) => {
      for (const edit of edits) expect(applyEdit(model, edit)).toBeNull();
    });
    return { type: "model", revision: service.revision, client: "mcp", renames } as const;
  }
  const RENAMED: Edit[] = [
    { edit: "rename_component", id: "till", new_id: "counter" },
    { edit: "set_setting", id: "counter", path: "/capacity", value: 5 },
  ];

  it("shows a rename told of with what else its write changed, and Reject undoes both (issue 507)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const before = session.getState().model;
    fake.sockets[0]?.emit(outsideEdits(service, RENAMED));
    await vi.advanceTimersByTimeAsync(0);
    const [mark, ...others] = session.marks();
    expect(others).toEqual([]);
    expect(mark?.renamed).toEqual({ kind: "component", from: "till", to: "counter" });
    // A second write composes with it.
    const again: Edit[] = [{ edit: "rename_component", id: "counter", new_id: "desk" }];
    fake.sockets[0]?.emit(outsideEdits(service, again));
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().map((item) => item.key)).toEqual(["rename:components:till"]);
    expect((await session.reject("rename:components:till"))?.kind).toBe("ok");
    expect(changesBetween(before as Model, session.getState().model as Model)).toEqual([]);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    expect(session.getState().baseline).toBeNull();
    await session.undo();
    expect(session.marks().map((item) => item.key)).toEqual(["rename:components:till"]);
    session.stop();
  });

  it("goes by the comparison alone where a write was not announced (issue 506)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outsideEdits(service, RENAMED);
    fake.sockets[0]?.emit(outsideEdits(service, [label("exit", "Door")]));
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().some((item) => item.renamed)).toBe(false);
    session.stop();
  });

  it("takes the renames of an event that comes after its change was read (issue 506)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const event = outsideEdits(service, RENAMED);
    await write(session, [label("exit", "Door")]);
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().some((item) => item.renamed)).toBe(false);
    fake.sockets[0]?.emit(event);
    fake.sockets[0]?.emit(event);
    expect(session.marks().map((item) => item.key)).toEqual(["rename:components:till"]);
    session.stop();
  });

  it("takes a renamed parameter in with a change that uses it, and an undo marks it again (issue 508)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const uses = [
      { edit: "set_parameter", id: "tills", type: "integer", value: 7 },
      { edit: "set_setting", id: "till", path: "/capacity", value: { $param: "tills" } },
    ] as Edit[];
    expect((await write(session, uses))?.kind).toBe("ok");
    const before = session.getState().model as Model;
    const renamedTo: Edit = { edit: "rename_parameter", id: "tills", new_id: "counters" };
    fake.sockets[0]?.emit(outsideEdits(service, [renamedTo]));
    await vi.advanceTimersByTimeAsync(0);
    const key = "rename:parameters:tills";
    expect(session.marks().map((item) => item.key)).toEqual([key]);
    expect((await write(session, [label("till", "Till")]))?.kind).toBe("ok");
    expect(session.marks()).toEqual([]);
    expect(session.getState().reviewNotice?.text).toBe(
      "Your change uses the renamed parameter, so the rename tills → counters was accepted. To review it again, undo your change.",
    );
    await session.undo();
    expect(session.marks().map((item) => item.key)).toEqual([key]);
    expect((await session.reject(key))?.kind).toBe("ok");
    expect(fake.requested("POST", EDITS).at(-1)?.body).toMatchObject({
      edits: [{ edit: "rename_parameter", id: "counters", new_id: "tills" }],
    });
    expect(changesBetween(before, session.getState().model as Model)).toEqual([]);
    session.stop();
  });

  const keys = (session: { marks(): { key: string }[] }) =>
    session
      .marks()
      .map((one) => one.key)
      .sort();

  it("leaves what else changed in a renamed item marked when an own change takes the rename in (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const uses = [
      { edit: "set_parameter", id: "tills", type: "integer", value: 7 },
      { edit: "set_setting", id: "till", path: "/capacity", value: { $param: "tills" } },
    ] as Edit[];
    await write(session, uses);
    const outside = [
      { edit: "rename_parameter", id: "tills", new_id: "counters" },
      { edit: "set_parameter", id: "counters", value: 4 },
      { edit: "rename_component", id: "exit", new_id: "door" },
      { edit: "set_label", id: "door", label: "Door" },
    ] as Edit[];
    fake.sockets[0]?.emit(outsideEdits(service, outside));
    await vi.advanceTimersByTimeAsync(0);
    expect(keys(session)).toEqual(["rename:components:exit", "rename:parameters:tills"]);
    await write(session, [label("till", "Till")]);
    await write(session, [{ edit: "disconnect", from: "till.out" }]);
    expect(keys(session)).toEqual(["list:components:door", "map:parameters:counters"]);
    expect((await session.reject("map:parameters:counters"))?.kind).toBe("ok");
    expect(service.model.parameters?.counters).toMatchObject({ value: 7 });
    session.stop();
  });

  it("refuses a Reject that would name a parameter by its old name (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const uses = [
      { edit: "set_parameter", id: "tills", type: "integer", value: 7 },
      { edit: "set_setting", id: "till", path: "/capacity", value: { $param: "tills" } },
    ] as Edit[];
    await write(session, uses);
    const outside: Edit[] = [
      { edit: "rename_parameter", id: "tills", new_id: "counters" },
      label("till", "Other"),
    ];
    fake.sockets[0]?.emit(outsideEdits(service, outside));
    await vi.advanceTimersByTimeAsync(0);
    expect(await session.reject("list:components:till")).toBeNull();
    expect(session.getState().reviewNotice?.text).toBe(
      "This change names tills, which is now counters. Reject the rename of tills → counters first, or reject all.",
    );
    session.stop();
  });

  it("restores a rename that no edit can set back through its other renames (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const uses = [
      { edit: "set_parameter", id: "tills", type: "integer", value: 7 },
      { edit: "set_setting", id: "till", path: "/capacity", value: { $param: "tills" } },
    ] as Edit[];
    await write(session, uses);
    const before = session.getState().model as Model;
    const outside = [
      { edit: "rename_component", id: "till", new_id: "counter" },
      { edit: "rename_parameter", id: "tills", new_id: "counters" },
      { edit: "set_ui", id: "counter", ui: { x: 1, y: 2 } },
    ] as Edit[];
    fake.sockets[0]?.emit(outsideEdits(service, outside));
    await vi.advanceTimersByTimeAsync(0);
    expect((await session.reject("rename:components:till"))?.kind).toBe("ok");
    const till = service.model.components?.find((one) => one.id === "till");
    expect(till?.params?.capacity).toEqual({ $param: "counters" });
    expect(keys(session)).toEqual(["rename:parameters:tills"]);
    expect((await session.reject("rename:parameters:tills"))?.kind).toBe("ok");
    expect(changesBetween(before, session.getState().model as Model)).toEqual([]);
    session.stop();
  });

  it("joins no rename to one accepted before it (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const first: Edit[] = [
      { edit: "rename_component", id: "till", new_id: "b" },
      label("exit", "Door"),
    ];
    fake.sockets[0]?.emit(outsideEdits(service, first));
    await vi.advanceTimersByTimeAsync(0);
    expect(session.accept("rename:components:till")).toBe(true);
    const second: Edit[] = [
      { edit: "rename_component", id: "b", new_id: "c" },
      { edit: "set_setting", id: "c", path: "/capacity", value: 4 },
    ];
    fake.sockets[0]?.emit(outsideEdits(service, second));
    await vi.advanceTimersByTimeAsync(0);
    expect(keys(session)).toEqual(["list:components:exit", "rename:components:b"]);
    session.stop();
  });

  it("keeps the renames told before a write whose event comes late (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    fake.sockets[0]?.emit(outsideEdits(service, RENAMED));
    await vi.advanceTimersByTimeAsync(0);
    const late = outsideEdits(service, [
      { edit: "rename_component", id: "counter", new_id: "desk" },
    ]);
    const later = outsideEdits(service, [label("exit", "Door")]);
    await write(session, [label("exit", "Way out")]);
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().some((one) => one.renamed)).toBe(false);
    fake.sockets[0]?.emit(later);
    fake.sockets[0]?.emit(late);
    expect(keys(session)).toEqual(["list:components:exit", "rename:components:till"]);
    session.stop();
  });

  it("does not take another parameter's rename for a part of a block's (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    await write(session, [{ edit: "set_parameter", id: "crew", type: "integer", value: 7 }]);
    const outside: Edit[] = [
      { edit: "rename_component", id: "exit", new_id: "door" },
      { edit: "rename_parameter", id: "crew", new_id: "staff" },
    ];
    fake.sockets[0]?.emit(outsideEdits(service, outside));
    await vi.advanceTimersByTimeAsync(0);
    expect(keys(session)).toEqual(["rename:components:exit", "rename:parameters:crew"]);
    session.stop();
  });

  it("forgets a rename told of once the user decided on one of its names (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    await write(session, [
      { edit: "set_parameter", id: "tills", type: "integer", value: 7 },
      { edit: "set_parameter", id: "spare", type: "integer", value: 1 },
    ]);
    const outside: Edit[] = [
      { edit: "rename_parameter", id: "tills", new_id: "q" },
      { edit: "rename_parameter", id: "spare", new_id: "tills" },
      label("exit", "Door"),
    ];
    fake.sockets[0]?.emit(outsideEdits(service, outside));
    await vi.advanceTimersByTimeAsync(0);
    expect(session.accept("map:parameters:tills")).toBe(true);
    const again: Edit[] = [{ edit: "rename_parameter", id: "tills", new_id: "z" }];
    fake.sockets[0]?.emit(outsideEdits(service, again));
    await vi.advanceTimersByTimeAsync(0);
    const renames = session.marks().flatMap(({ renamed }) => renamed ?? []);
    expect(renames).toEqual([{ kind: "parameter", from: "tills", to: "z" }]);
    session.stop();
  });

  it("takes in an added parameter that an own change uses (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const added = [{ edit: "set_parameter", id: "extra", type: "integer", value: 7 }] as Edit[];
    fake.sockets[0]?.emit(outsideEdits(service, added));
    await vi.advanceTimersByTimeAsync(0);
    const use = { edit: "set_setting", id: "till", path: "/capacity", value: { $param: "extra" } };
    await write(session, [use as Edit]);
    expect(session.marks()).toEqual([]);
    expect(session.getState().reviewNotice?.text).toBe(
      "Your change uses the added parameter extra, so its addition was accepted. To take it back, remove the parameter.",
    );
    session.stop();
  });

  it("takes a name removed, given again and renamed for no rename of the first (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    fake.sockets[0]?.emit(outsideEdits(service, [{ edit: "remove_component", id: "till" }]));
    await vi.advanceTimersByTimeAsync(0);
    const again = [
      { edit: "add_component", id: "till", type: "sink", params: {} },
      { edit: "rename_component", id: "till", new_id: "desk" },
    ] as unknown as Edit[];
    fake.sockets[0]?.emit(outsideEdits(service, again));
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().some(({ renamed }) => renamed)).toBe(false);
    session.stop();
  });

  it("redoes a Reject all to a sound baseline after a rename was accepted between (review)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const outside: Edit[] = [
      { edit: "rename_component", id: "exit", new_id: "d" },
      label("d", "Door"),
      { edit: "rename_component", id: "till", new_id: "a" },
      label("a", "Desk"),
    ];
    fake.sockets[0]?.emit(outsideEdits(service, outside));
    await vi.advanceTimersByTimeAsync(0);
    await session.rejectAll();
    await session.undo();
    expect(session.accept("rename:components:exit")).toBe(true);
    expect(keys(session)).toEqual(["rename:components:till"]);
    await session.redo();
    const { baseline } = session.getState();
    expect(baseline === null ? [] : missingBlocks(baseline, TYPES)).toEqual([]);
    session.stop();
  });

  it("shows renames a to b to c as one rename of a to c, and Reject all restores a", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outside(fake, service, renamed("till", "b"));
    await vi.advanceTimersByTimeAsync(0);
    outside(fake, service, renamed("b", "c"));
    await vi.advanceTimersByTimeAsync(0);
    // One mark (issue 263): the block's rename with the connections it changed.
    const [mark] = session.marks();
    expect(session.marks().map((item) => item.key)).toEqual(["rename:components:till"]);
    expect(mark?.renamed).toEqual({ kind: "component", from: "till", to: "c" });
    expect(mark?.parts).toHaveLength(5);
    await session.rejectAll();
    expect(service.model).toEqual(coffeeShop());
    expect(session.marks()).toEqual([]);
  });

  it("rejects a rename with its references as one write and one undo step (issue 263)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outside(fake, service, renamed("till", "counter"));
    await vi.advanceTimersByTimeAsync(0);
    await session.reject("rename:components:till");
    expect(service.model).toEqual(coffeeShop());
    expect(session.marks()).toEqual([]);
    expect(session.getState().undoLabel).toBe("reject the rename of till to counter");
    // The service's own rename takes it back, with base_revision; no whole-model write.
    expect(fake.requested("POST", `/v1/projects/${PID}/model/edits`).at(-1)?.body).toEqual({
      edits: [{ edit: "rename_component", id: "counter", new_id: "till" }],
      base_revision: 4,
    });
    expect(fake.requested("PUT", `/v1/projects/${PID}/model`)).toHaveLength(0);
  });

  it("keeps another outside change marked when it rejects a rename that rewrote it (review of PR #505)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    // One outside write: the rename, and a new connection into the renamed block.
    outside(fake, service, (model) => {
      renamed("till", "counter")(model);
      model.connections?.push({ from: "exit.out", to: "counter.in" });
    });
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().map((mark) => mark.key)).toEqual([
      "rename:components:till",
      "list:connections:exit.out",
    ]);
    await session.reject("rename:components:till");
    // The service's rename back rewrote the new connection's end; it is still an outside
    // change, so it stays marked, and only Accept takes it in.
    expect(service.model.connections).toContainEqual({ from: "exit.out", to: "till.in" });
    expect(session.marks().map((mark) => mark.key)).toEqual(["list:connections:exit.out"]);
  });

  describe("undo of a Reject marks the outside change again (issue 511)", () => {
    it("after a Reject of one item, and redo rejects it again", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        capacity()(model);
        model.components?.push({ id: "queue_1", type: "queue", params: {} });
      });
      await vi.advanceTimersByTimeAsync(0);
      const before = session.marks().map((item) => item.key);
      await session.reject("list:components:till");
      expect(session.marks().map((item) => item.key)).toEqual(["list:components:queue_1"]);
      await session.undo();
      expect(service.component("till")?.params.capacity).toBe(2);
      expect(session.marks().map((item) => item.key)).toEqual(before);
      await session.redo();
      expect(session.marks().map((item) => item.key)).toEqual(["list:components:queue_1"]);
      await session.undo();
      expect(session.marks().map((item) => item.key)).toEqual(before);
    });

    it("after a Reject of the last item, when nothing was left marked", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, capacity());
      await vi.advanceTimersByTimeAsync(0);
      await session.reject("list:components:till");
      expect(session.getState().baseline).toBeNull();
      await session.undo();
      expect(session.marks().map((item) => item.key)).toEqual(["list:components:till"]);
    });

    it("after a Reject of a rename, with the connection it rewrote", async () => {
      const { fake, service, session } = await opened();
      session.setTypes(TYPES);
      outside(fake, service, (model) => {
        renamed("till", "counter")(model);
        model.connections?.push({ from: "exit.out", to: "counter.in" });
      });
      await vi.advanceTimersByTimeAsync(0);
      const before = session.marks();
      await session.reject("rename:components:till");
      await session.undo();
      expect(service.component("counter")).toBeDefined();
      expect(session.marks()).toEqual(before);
      // Redo takes the rename back again; the connection it rewrote stays an outside change.
      await session.redo();
      expect(session.marks().map((mark) => mark.key)).toEqual(["list:connections:exit.out"]);
    });

    it("after Reject all, keeping an item accepted since", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        capacity()(model);
        model.meta = { name: "Cafe" };
      });
      await vi.advanceTimersByTimeAsync(0);
      const before = session.marks().map((item) => item.key);
      await session.rejectAll();
      expect(session.marks()).toEqual([]);
      await session.undo();
      expect(session.marks().map((item) => item.key)).toEqual(before);
      // An Accept after a Reject of the other item stays accepted when the Reject is undone.
      await session.reject("list:components:till");
      expect(session.accept("top:meta")).toBe(true);
      await session.undo();
      expect(session.marks().map((item) => item.key)).toEqual(["list:components:till"]);
    });

    // Review r639a: the review marks are restored on undo and redo, never inferred.
    const keys = (session: CanvasSession) => session.marks().map((item) => item.key);
    const capacityEdit = (value: number): Edit => ({
      edit: "set_setting",
      id: "till",
      path: "/capacity",
      value,
    });

    it("keeps an item accepted between an undo and a redo of its Reject", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        capacity()(model);
        model.meta = { name: "Cafe" };
      });
      await vi.advanceTimersByTimeAsync(0);
      await session.reject("list:components:till");
      await session.undo();
      expect(session.accept("list:components:till")).toBe(true);
      // Review r639b: the redo is then the user's own write of till, never marked.
      await session.redo();
      expect(keys(session)).toEqual(["top:meta"]);
      await session.undo();
      expect(keys(session)).toEqual(["top:meta"]);
      await session.redo();
      expect(keys(session)).toEqual(["top:meta"]);
    });

    it("keeps an item accepted between two undos and a redo two steps deep", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        capacity()(model);
        model.meta = { name: "Cafe" };
      });
      await vi.advanceTimersByTimeAsync(0);
      await session.reject("list:components:till");
      await session.reject("top:meta");
      await session.undo();
      await session.undo();
      expect(keys(session).sort()).toEqual(["list:components:till", "top:meta"]);
      expect(session.accept("list:components:till")).toBe(true);
      await session.redo();
      expect(keys(session)).toEqual(["top:meta"]);
    });

    it("leaves an outside change marked when an own label is undone", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        model.meta = { name: "Cafe" };
      });
      await vi.advanceTimersByTimeAsync(0);
      await write(session, [label("till", "T")]);
      await session.undo();
      expect(keys(session)).toEqual(["top:meta"]);
    });

    it("marks again a block changed from outside when a burst of its moves is undone", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        const exit = model.components?.find((item) => item.id === "exit");
        if (exit) exit.label = "Out";
        model.meta = { name: "Cafe" };
      });
      await vi.advanceTimersByTimeAsync(0);
      const before = keys(session).sort();
      expect(before).toEqual(["list:components:exit", "top:meta"]);
      // Two moves within the burst are one step, whose baseline is the burst's last.
      await session.move(new Map([["exit", { x: 488, y: 0 }]]), true);
      await vi.advanceTimersByTimeAsync(MOVE_BURST_MS - 100);
      await session.move(new Map([["exit", { x: 496, y: 0 }]]), true);
      expect(keys(session)).toEqual(["top:meta"]);
      await session.undo();
      expect(keys(session).sort()).toEqual(before);
    });

    it("marks an outside rename again when the write that took it in is undone", async () => {
      const { fake, service, session } = await opened();
      session.setTypes(TYPES);
      outside(fake, service, renamed("till", "counter"));
      await vi.advanceTimersByTimeAsync(0);
      const before = session.marks();
      expect(before.map((mark) => mark.key)).toEqual(["rename:components:till"]);
      await write(session, [label("counter", "C")], "mine");
      expect(session.marks()).toEqual([]);
      await session.undo();
      expect(session.marks()).toEqual(before);
    });

    it("keeps an outside change marked when the user's own edit of it is undone", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, (model) => {
        capacity()(model);
        model.meta = { name: "Cafe" };
      });
      await vi.advanceTimersByTimeAsync(0);
      await write(session, [capacityEdit(3)]);
      await session.reject("top:meta");
      await session.undo();
      await session.undo();
      expect(service.component("till")?.params.capacity).toBe(2);
      expect(keys(session).sort()).toEqual(["list:components:till", "top:meta"]);
    });

    /** A small seeded generator, so a failing sequence can be run again. */
    function random(seed: number): () => number {
      let state = seed >>> 0;
      return () => {
        state = (state + 0x6d2b79f5) >>> 0;
        let t = state;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
      };
    }

    /**
     * The baseline with its lists in id order: an undo restores the baseline's items, not their
     * list order (`docs/decisions/2026-12-20-undo-restores-items-not-list-order.md`).
     */
    function byId(model: Model | null): Model | null {
      if (model === null) return null;
      const key = (item: { id?: string; from?: string }) => item.id ?? item.from ?? "";
      const sorted = <T extends { id?: string; from?: string }>(list: T[] | undefined) =>
        list && [...list].sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
      return {
        ...model,
        components: sorted(model.components),
        connections: sorted(model.connections),
      };
    }

    /**
     * What undo and redo must give back: the model and the marks exactly, and the baseline's
     * items (review r645a; a Reject puts its item back at its place in the model's list).
     */
    function review(session: CanvasSession): string {
      const { model, baseline } = session.getState();
      const marks = session.marks().map(({ key, before, after }) => ({ key, before, after }));
      return JSON.stringify({ model, baseline: byId(baseline ?? model), marks });
    }

    it("restores the exact state on undo, in random sequences", async () => {
      // Reviews r639a and r639b: an action then undo gives back the model, baseline and
      // marks from before the action exactly; undo then redo, and redo then undo, round
      // trip; and an Accept may come between an undo and its redo, steps deep.
      for (let seed = 1; seed <= 200; seed += 1) {
        vi.useFakeTimers();
        const { fake, service, session } = await opened();
        const next = random(seed);
        const pick = <T>(items: readonly T[]): T | undefined =>
          items[Math.floor(next() * items.length)];
        const where = (turn: number, what: string) => `seed ${seed}, turn ${turn}: ${what}`;
        for (let turn = 0; turn < 16; turn += 1) {
          const choice = Math.floor(next() * 10);
          if (choice === 0) {
            const value = 1 + Math.floor(next() * 4);
            const name = pick(["Cafe", "Bar", "Shop"]) ?? "Cafe";
            const text = pick(["Out", "Door", "Gate"]) ?? "Out";
            const which = next();
            outside(fake, service, (model) => {
              if (which < 0.34) capacity(value)(model);
              else if (which < 0.67) model.meta = { name };
              else {
                const exit = model.components?.find((item) => item.id === "exit");
                if (exit) exit.label = text;
              }
            });
            await vi.advanceTimersByTimeAsync(0);
          } else if (choice === 1 || choice === 2) {
            const item = pick(session.marks());
            if (item) session.accept(item.key);
          } else if (choice === 3 || choice === 4) {
            // A write or a Reject, and half the time its undo at once.
            const was = review(session);
            const item = pick(session.marks());
            if (choice === 3 && item) await session.reject(item.key);
            else {
              // The user's own edits: a setting, a label, and a connect or a disconnect, so a
              // step changes connections in the baseline too (review r645a).
              const kind = next();
              const from = pick(["arrivals", "till", "exit"]) ?? "till";
              const to = pick(["arrivals", "till", "exit"]) ?? "exit";
              await write(session, [
                kind < 0.3
                  ? capacityEdit(1 + Math.floor(next() * 4))
                  : kind < 0.6
                    ? label(pick(["till", "exit"]) ?? "till", pick(["T", "U", "V"]) ?? "T")
                    : kind < 0.8
                      ? { edit: "connect", from: `${from}.out`, to: `${to}.in` }
                      : { edit: "disconnect", from: `${from}.out` },
              ]);
            }
            if (next() < 0.5 && session.getState().undoLabel !== null) {
              await session.undo();
              expect(review(session), where(turn, "an action then undo")).toBe(was);
            }
          } else if (choice === 5 && session.getState().undoLabel !== null) {
            await session.undo();
          } else if (choice === 6 && session.getState().redoLabel !== null) {
            await session.redo();
          } else if (choice === 7 && session.getState().undoLabel !== null) {
            const was = review(session);
            await session.undo();
            await session.redo();
            expect(review(session), where(turn, "undo then redo")).toBe(was);
          } else if (choice === 8 && session.getState().redoLabel !== null) {
            const was = review(session);
            await session.redo();
            await session.undo();
            expect(review(session), where(turn, "redo then undo")).toBe(was);
          } else if (choice === 9) {
            const ends = ["arrivals", "till", "exit"];
            const from = pick(ends) ?? "till";
            const to = pick(ends) ?? "exit";
            const drop = next() < 0.5;
            outside(fake, service, (model) => {
              const kept = (model.connections ?? []).filter((item) => item.from !== `${from}.out`);
              model.connections = drop ? kept : [...kept, { from: `${from}.out`, to: `${to}.in` }];
            });
            await vi.advanceTimersByTimeAsync(0);
          }
        }
        session.stop();
        vi.useRealTimers();
      }
    });
  });

  // What the baseline takes in after a write (reviews of PR #505): each kind of item, crossed
  // with each kind of Reject. Own and accepted items follow the write, so they are never
  // marked; an outside change not accepted stays marked until it is rejected or accepted.
  // Every kind of item crossed with where it names the renamed block, generated so the next
  // place is not missed (third review of PR #505): the rename back moves the key of a
  // connection out of the block (`counter.out` to `till.out`), not of one into it.
  describe("the baseline after a rename's Reject, by where an item names the block", () => {
    const failure = {
      id: "breakdown",
      type: "failure",
      params: { target: "counter", time_to_failure: "8 h", time_to_repair: "10 min" },
    };
    const PLACES = {
      "a connection into it": {
        outside: (model: Model) => model.connections?.push({ from: "x.out", to: "counter.in" }),
        own: [{ edit: "connect", from: "x.out", to: "counter.in" }] as Edit[],
        before: "list:connections:x.out",
        after: "list:connections:x.out",
      },
      "a connection out of it": {
        outside: (model: Model) => {
          const out = model.connections?.find((item) => item.from === "counter.out");
          if (out) out.to = "arrivals.in";
        },
        own: [{ edit: "connect", from: "counter.out", to: "arrivals.in" }] as Edit[],
        before: "list:connections:counter.out",
        after: "list:connections:till.out",
      },
      "another block's setting": {
        outside: (model: Model) => model.components?.push(structuredClone(failure)),
        own: [{ edit: "add_component", ...structuredClone(failure) }] as Edit[],
        before: "list:components:breakdown",
        after: "list:components:breakdown",
      },
    } as const;
    const KINDS = {
      own: "the user's own",
      accepted: "an accepted",
      outside: "an outside",
    } as const;
    const ROWS = (Object.keys(KINDS) as (keyof typeof KINDS)[]).flatMap((kind) =>
      Object.keys(PLACES).map(
        (place) => [KINDS[kind], place as keyof typeof PLACES, kind] as const,
      ),
    );

    it.each(ROWS)("%s change in %s", async (_name, place, kind) => {
      const at = PLACES[place];
      const { fake, service, session } = await opened();
      session.setTypes(TYPES);
      outside(fake, service, (model) => {
        renamed("till", "counter")(model);
        if (kind !== "own") at.outside(model);
      });
      await vi.advanceTimersByTimeAsync(0);
      if (kind === "accepted") {
        // It names counter, which the baseline does not have until the rename is accepted, so
        // the Accept is refused (judge's third ruling) and the item stays marked.
        expect(session.accept(at.before)).toBe(true);
        expect(session.getState().reviewNotice?.text).toBe(
          "This change names counter, the new name of till. Accept the rename of till → counter first, or accept all.",
        );
        expect(session.marks().map((mark) => mark.key)).toContain(at.before);
        return;
      }
      if (kind === "own") {
        // The user's own write builds on the renamed block, so the rename is taken in with
        // it, and said so (judge's decision, option B limited to the rename).
        await write(session, [...at.own], "mine");
        expect(session.marks()).toEqual([]);
        expect(session.getState().reviewNotice?.text).toBe(
          "Your change builds on the renamed block, so the rename till → counter was accepted. To take it back, rename the block.",
        );
        return;
      }
      expect(session.marks().map((mark) => mark.key)).toContain("rename:components:till");
      await session.reject("rename:components:till");
      const keys = session.marks().map((mark) => mark.key);
      expect(keys.some((key) => key.startsWith("rename:"))).toBe(false);
      // Own and accepted changes are never marked; an outside change stays marked.
      expect(keys.includes(at.after)).toBe(kind === "outside");
    });
  });

  describe("the baseline after a Reject", () => {
    /** An outside rename of till to counter, an outside connection into counter, an
     * outside name change, an accepted outside connection and the user's own connection
     * (both to exit: the first's Accept would be refused, the second would build on the
     * rename). */
    async function reviewed() {
      const parts = await opened();
      const { fake, service, session } = parts;
      session.setTypes(TYPES);
      outside(fake, service, (model) => {
        renamed("till", "counter")(model);
        model.connections?.push({ from: "u.out", to: "counter.in" });
        model.connections?.push({ from: "a.out", to: "exit.in" });
        model.meta = { name: "Elsewhere" };
      });
      await vi.advanceTimersByTimeAsync(0);
      expect(session.accept("list:connections:a.out")).toBe(true);
      await write(session, [{ edit: "connect", from: "q.out", to: "exit.in" }], "mine");
      expect(
        session
          .marks()
          .map((mark) => mark.key)
          .sort(),
      ).toEqual(["list:connections:u.out", "rename:components:till", "top:meta"]);
      return parts;
    }

    it.each([
      ["a rename's Reject", "rename:components:till", ["list:connections:u.out", "top:meta"]],
      ["an item's Reject", "top:meta", ["list:connections:u.out", "rename:components:till"]],
    ])(
      "after %s, own and accepted items are unmarked and the others stay marked",
      async (_what, key, left) => {
        const { session } = await reviewed();
        await session.reject(key);
        expect(
          session
            .marks()
            .map((mark) => mark.key)
            .sort(),
        ).toEqual(left);
      },
    );

    it("after Reject all, nothing is marked", async () => {
      const { service, session } = await reviewed();
      await session.rejectAll();
      expect(session.marks()).toEqual([]);
      expect(service.model.meta).toEqual(coffeeShop().meta);
    });
  });

  describe("an item Reject that would name a missing block (judge's decision C)", () => {
    async function refused(change: (model: Model) => void, text: string) {
      const { fake, service, session } = await opened();
      session.setTypes(TYPES);
      outside(fake, service, change);
      await vi.advanceTimersByTimeAsync(0);
      const marks = session.marks();
      const { undoLabel, baseline } = session.getState();
      const writes = fake.requests.filter((request) => request.method !== "GET").length;
      expect(await session.reject("list:connections:arrivals.out")).toBeNull();
      await vi.advanceTimersByTimeAsync(0);
      // Refused: nothing written, no undo step, the marks as they were.
      expect(fake.requests.filter((request) => request.method !== "GET")).toHaveLength(writes);
      expect(session.getState().undoLabel).toBe(undoLabel);
      expect(session.getState().baseline).toEqual(baseline);
      expect(session.marks()).toEqual(marks);
      expect(session.getState().reviewNotice?.text).toBe(text);
    }

    it("is refused with the rename to reject first when a marked rename explains it", async () => {
      await refused((model) => {
        const link = model.connections?.find((item) => item.from === "arrivals.out");
        if (link) link.to = "arrivals.in";
        renamed("till", "r1")(model);
      }, "This change names till, which is now r1. Reject the rename of till → r1 first, or reject all.");
    });

    it("is refused with Reject all when no rename explains it", async () => {
      await refused((model) => {
        const link = model.connections?.find((item) => item.from === "arrivals.out");
        if (link) link.to = "arrivals.in";
        model.components = model.components?.filter((item) => item.id !== "till");
        model.connections = model.connections?.filter((item) => item.from !== "till.out");
      }, "This change names till, which is not in the model. Reject all to restore it.");
    });
  });

  it("keeps an expression the service's rename left as written when B takes the rename in (review r641a)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const equation = (id: string) =>
      (session.getState().baseline?.components ?? []).find((item) => item.id === id)?.params
        .equation;
    outside(fake, service, (model) => {
      model.components?.push(
        { id: "a", type: "auxiliary", params: { equation: "1" } },
        { id: "x", type: "auxiliary", params: { equation: "a +" } },
        { id: "y", type: "auxiliary", params: { equation: "a + 1" } },
      );
    });
    await vi.advanceTimersByTimeAsync(0);
    session.acceptAll();
    // The service renames the expression it parses and leaves the one it cannot as written.
    outside(fake, service, (model) => {
      renamed("a", "c")(model);
      const y = model.components?.find((item) => item.id === "y");
      if (y) y.params.equation = "c + 1";
      model.meta = { name: "Elsewhere" };
    });
    await vi.advanceTimersByTimeAsync(0);
    await write(session, [{ edit: "set_label", id: "c", label: "Constant" }], "mine");
    expect(session.marks().map((mark) => mark.key)).toEqual(["top:meta"]);
    expect(equation("x")).toBe("a +");
    expect(equation("y")).toBe("c + 1");
  });

  it.each([
    ["B's take-in", "removes it"],
    ["B's take-in", "edits it again"],
    ["Accept", "removes it"],
    ["Accept", "edits it again"],
  ] as const)(
    "keeps an expression that does not parse as written, through %s, when the outside write also %s (issue 642)",
    async (how, then) => {
      const { fake, service, session } = await opened();
      session.setTypes(TYPES);
      const x = () => (session.getState().baseline?.components ?? []).find((c) => c.id === "x");
      outside(fake, service, (model) => {
        model.components?.push(
          { id: "a", type: "auxiliary", params: { equation: "1" } },
          { id: "x", type: "auxiliary", params: { equation: "a +" } },
        );
      });
      await vi.advanceTimersByTimeAsync(0);
      session.acceptAll();
      outside(fake, service, (model) => {
        renamed("a", "c")(model);
        if (then === "removes it") model.components = model.components?.filter((c) => c.id !== "x");
        else {
          const item = model.components?.find((c) => c.id === "x");
          if (item) item.params.equation = "a + +";
        }
      });
      await vi.advanceTimersByTimeAsync(0);
      if (how === "Accept") expect(session.accept("rename:components:a")).toBe(true);
      else await write(session, [{ edit: "set_label", id: "c", label: "Constant" }], "mine");
      // Read by the service's own parse: "a +" does not parse, so the rename leaves it.
      expect(x()?.params.equation).toBe("a +");
      expect(session.marks().map((mark) => mark.key)).toEqual(["list:components:x"]);
      await session.reject("list:components:x");
      await vi.advanceTimersByTimeAsync(0);
      expect(service.model.components?.find((c) => c.id === "x")?.params.equation).toBe("a +");
    },
  );

  it("does not count an expression the outside write left unrenamed as the rename's (review r643a)", async () => {
    // The service renames "a * 0.1" to "c * 0.1"; an outside write that kept "a * 0.1"
    // changed it beyond the rename, so f is its own change, before and after the Accept.
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outside(fake, service, (model) => {
      model.components?.push(
        { id: "a", type: "stock", params: { initial: "1" } },
        { id: "b", type: "stock", params: { initial: "0" } },
        { id: "f", type: "flow", params: { from: "a", to: "b", rate: "a * 0.1" } },
      );
    });
    await vi.advanceTimersByTimeAsync(0);
    session.acceptAll();
    outside(fake, service, (model) => {
      renamed("a", "c")(model);
      const f = model.components?.find((item) => item.id === "f");
      if (f) f.params.from = "c";
    });
    await vi.advanceTimersByTimeAsync(0);
    const rename = session.marks().find((mark) => mark.key === "rename:components:a");
    expect(rename?.parts?.map((part) => part.key)).not.toContain("list:components:f");
    expect(session.marks().map((mark) => mark.key)).toContain("list:components:f");
    expect(session.accept("rename:components:a")).toBe(true);
    expect(session.marks().map((mark) => mark.key)).toEqual(["list:components:f"]);
    const f = session.getState().baseline?.components?.find((item) => item.id === "f");
    expect(f?.params).toEqual({ from: "c", to: "b", rate: "c * 0.1" });
  });

  it("finds a chain of renames, a server's then its pool's, before taking them in (review r641b)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const ids = (model: Model | null | undefined) =>
      (model?.components ?? []).map((item) => item.id).sort();
    outside(fake, service, (model) => {
      model.components?.push(
        { id: "b", type: "resource_pool", params: { capacity: 1 } },
        { id: "a", type: "server", params: { capacity: 1, pool: "b" } },
      );
    });
    await vi.advanceTimersByTimeAsync(0);
    session.acceptAll();
    outside(fake, service, renamed("a", "c"));
    await vi.advanceTimersByTimeAsync(0);
    outside(fake, service, (model) => {
      renamed("b", "d")(model);
      const c = model.components?.find((item) => item.id === "c");
      if (c) c.params.pool = "d";
      model.meta = { name: "Elsewhere" };
    });
    await vi.advanceTimersByTimeAsync(0);
    expect(session.marks().map((mark) => mark.key)).toEqual(
      expect.arrayContaining(["rename:components:a", "rename:components:b"]),
    );
    await write(session, [{ edit: "connect", from: "arrivals.out", to: "c.in" }], "mine");
    expect(session.marks().map((mark) => mark.key)).toEqual(["top:meta"]);
    expect(ids(session.getState().baseline)).toEqual(["arrivals", "c", "d", "exit", "till"]);
    await session.rejectAll();
    await vi.advanceTimersByTimeAsync(0);
    expect(ids(service.model)).toEqual(["arrivals", "c", "d", "exit", "till"]);
  });

  it("refuses the Accept of a rename whose block names another rename's new name, until that one is in", async () => {
    // The refusal the judge's decision of 2026-12-20 keeps for a rename's Accept: a→c's
    // group holds c with pool d, the new name of b, whose rename is still marked.
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outside(fake, service, (model) => {
      model.components?.push(
        { id: "b", type: "resource_pool", params: { capacity: 1 } },
        { id: "a", type: "server", params: { capacity: 1, pool: "b" } },
      );
    });
    await vi.advanceTimersByTimeAsync(0);
    session.acceptAll();
    outside(fake, service, (model) => {
      renamed("a", "c")(model);
      renamed("b", "d")(model);
      const c = model.components?.find((item) => item.id === "c");
      if (c) c.params.pool = "d";
    });
    await vi.advanceTimersByTimeAsync(0);
    const marks = session.marks();
    expect(session.accept("rename:components:a")).toBe(true);
    expect(session.marks()).toEqual(marks);
    expect(session.getState().reviewNotice?.text).toBe(
      "This change names d, the new name of b. Accept the rename of b → d first, or accept all.",
    );
    expect(session.accept("rename:components:b")).toBe(true);
    expect(session.accept("rename:components:a")).toBe(true);
    expect(session.marks()).toEqual([]);
  });

  it("takes back in a block an item accepted since names, when an undo takes it out (chains seed 507)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outside(fake, service, (model) => {
      model.components?.push(
        { id: "n2p", type: "resource_pool", params: { capacity: 1 } },
        { id: "n2s", type: "server", params: { capacity: 1, pool: "n2p" } },
        { id: "n2f", type: "failure", params: { target: "n2s" } },
      );
      model.meta = { name: "Elsewhere" };
    });
    await vi.advanceTimersByTimeAsync(0);
    // The connect takes n2s (and its pool) in; n2f, which names n2s, is accepted after.
    await write(session, [{ edit: "connect", from: "n2s.out", to: "exit.in" }], "mine");
    expect(session.accept("list:components:n2f")).toBe(true);
    await session.undo();
    const baseline = session.getState().baseline as Model;
    expect(missingBlocks(baseline, TYPES)).toEqual([]);
    expect(baseline.components?.map((item) => item.id)).toEqual(
      expect.arrayContaining(["n2p", "n2s", "n2f"]),
    );
  });

  it("renames the baseline's other items when B takes a rename in (seed 96, issue 515)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    const step = async (change: (model: Model) => void) => {
      outside(fake, service, change);
      await vi.advanceTimersByTimeAsync(0);
    };
    await step(renamed("arrivals", "r1"));
    await step((model) => {
      model.connections = model.connections?.filter((item) => item.from !== "till.out");
    });
    await session.reject("list:connections:till.out");
    await vi.advanceTimersByTimeAsync(0);
    await step(renamed("till", "r2"));
    // Builds on r1, so B takes arrivals → r1 in; r1.out → r2.in is in neither rename's group,
    // so the baseline's arrivals.out → till.in is renamed r1.out → till.in, not left naming
    // arrivals, and stays marked for the rename of till.
    await write(session, [{ edit: "set_label", id: "r1", label: "In" }], "mine");
    const baseline = structuredClone(session.getState().baseline) as Model;
    expect(baseline.connections).toContainEqual({ from: "r1.out", to: "till.in" });
    expect(baseline.connections?.map((item) => item.from)).not.toContain("arrivals.out");
    expect(session.marks().map((mark) => mark.key)).toEqual(["rename:components:till"]);
    await session.rejectAll();
    await vi.advanceTimersByTimeAsync(0);
    expect(service.model).toEqual(baseline);
    expect(session.marks()).toEqual([]);
    expect(session.getState().reviewNotice?.text).not.toMatch(/names blocks it does not have/);
  });

  it("writes a baseline naming a missing block by Reject all exactly, and says so", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    // An outside write names a block no model has; accepting it puts it in the baseline.
    outside(fake, service, (model) => {
      model.connections?.push({ from: "exit.out", to: "ghost.in" });
      model.meta = { name: "Elsewhere" };
    });
    await vi.advanceTimersByTimeAsync(0);
    expect(session.accept("list:connections:exit.out")).toBe(true);
    const baseline = structuredClone(session.getState().baseline);
    await session.rejectAll();
    await vi.advanceTimersByTimeAsync(0);
    expect(service.model).toEqual(baseline);
    expect(session.marks()).toEqual([]);
    expect(session.getState().reviewNotice?.text).toBe(
      "Reject all restored the model as it was, and it names blocks it does not have: connection exit.out names ghost.",
    );
  });

  describe("the review's notices and refusals (sixth review of pull request 505)", () => {
    async function reviewing(...changes: ((model: Model) => void)[]) {
      const parts = await opened();
      parts.session.setTypes(TYPES);
      for (const change of changes) {
        outside(parts.fake, parts.service, change);
        await vi.advanceTimersByTimeAsync(0);
      }
      return parts;
    }
    const objective = (model: Model) => {
      model.objectives = [{ id: "w", metric: "model.wip.mean", sense: "minimize" }];
    };
    const noObjective = (model: Model) => {
      model.objectives = [];
    };
    const relabel = (model: Model) => {
      model.meta = { name: "Elsewhere" };
    };

    it("lets a Reject put back an objective on model.wip.mean, and Reject all says nothing of it", async () => {
      const { fake, service, session } = await reviewing(objective);
      session.acceptAll();
      outside(fake, service, noObjective);
      await vi.advanceTimersByTimeAsync(0);
      await session.reject("list:objectives:w");
      await vi.advanceTimersByTimeAsync(0);
      expect(session.getState().reviewNotice).toBeNull();
      expect(service.model.objectives).toEqual([
        { id: "w", metric: "model.wip.mean", sense: "minimize" },
      ]);
      outside(fake, service, relabel);
      await vi.advanceTimersByTimeAsync(0);
      await session.rejectAll();
      await vi.advanceTimersByTimeAsync(0);
      expect(session.getState().reviewNotice).toBeNull();
    });

    it("names each rename the user's own write takes in", async () => {
      const { session } = await reviewing(renamed("arrivals", "r2"), renamed("till", "r1"));
      await write(
        session,
        [
          { edit: "set_label", id: "r2", label: "In" },
          { edit: "set_label", id: "r1", label: "Till" },
        ],
        "mine",
      );
      expect(session.marks().filter((mark) => mark.renamed !== undefined)).toEqual([]);
      expect(session.getState().reviewNotice?.text).toBe(
        "Your change builds on the renamed blocks, so the renames arrivals → r2 and till → r1 were accepted. To take them back, rename the blocks.",
      );
    });

    it("takes in an added block the user's own write connects to (issue 512)", async () => {
      const added = (id: string) => (model: Model) => {
        model.components?.push({ id, type: "queue", params: {} });
      };
      const { session } = await reviewing(added("n2"), added("n3"), relabel);
      await write(session, [{ edit: "connect", from: "exit.out", to: "n2.in" }], "mine");
      // n2's addition goes into the baseline with the connection; n3 and the label stay marked.
      const keys = session.marks().map((mark) => mark.key);
      expect(keys).not.toContain("list:components:n2");
      expect(keys).toContain("list:components:n3");
      expect(keys.length).toBe(2);
      const baseline = session.getState().baseline;
      expect(baseline?.components?.some((item) => item.id === "n2")).toBe(true);
      expect(baseline?.connections).toContainEqual({ from: "exit.out", to: "n2.in" });
      expect(session.getState().reviewNotice?.text).toBe(
        "Your change builds on the added block n2, so its addition was accepted. To take it back, remove the block.",
      );
      // Reject all keeps the user's connection and the block it names.
      await session.rejectAll();
      expect(session.getState().model?.components?.some((item) => item.id === "n2")).toBe(true);
      expect(session.getState().model?.components?.some((item) => item.id === "n3")).toBe(false);
    });

    it("marks an added block again when the write that took it in is undone (issues 511, 512)", async () => {
      const added = (id: string) => (model: Model) => {
        model.components?.push({ id, type: "queue", params: {} });
      };
      const { session } = await reviewing(added("n2"), relabel);
      const before = session.marks();
      await write(session, [{ edit: "connect", from: "exit.out", to: "n2.in" }], "mine");
      expect(session.marks().map((mark) => mark.key)).not.toContain("list:components:n2");
      await session.undo();
      expect(session.marks()).toEqual(before);
      await session.redo();
      expect(session.marks().map((mark) => mark.key)).not.toContain("list:components:n2");
    });

    it("names each added block and rename the user's own write takes in", async () => {
      const { session } = await reviewing(renamed("till", "r1"), (model) => {
        model.components?.push({ id: "n2", type: "queue", params: {} });
        model.components?.push({ id: "n3", type: "queue", params: {} });
      });
      await write(
        session,
        [
          { edit: "connect", from: "r1.out", to: "n2.in" },
          { edit: "connect", from: "n2.out", to: "n3.in" },
        ],
        "mine",
      );
      expect(session.marks()).toEqual([]);
      expect(session.getState().reviewNotice?.text).toBe(
        "Your change builds on the renamed block, so the rename till → r1 was accepted. To take it back, rename the block. " +
          "Your change builds on the added blocks n2 and n3, so their additions were accepted. To take them back, remove the blocks.",
      );
    });

    describe("the take-in of an added block (review r640a)", () => {
      const block = (id: string, type: string, params: Record<string, unknown> = {}) =>
        ((model: Model) => {
          model.components?.push({ id, type, params });
        }) as (model: Model) => void;
      const pool = block("p9", "resource_pool", { capacity: 1 });
      const server = block("s9", "server", { capacity: 1, pool: "p9" });
      const failure = block("f9", "failure", { target: "s9" });
      const ids = (model: Model | null | undefined) =>
        (model?.components ?? []).map((item) => item.id);

      it("takes in the blocks an added block names: a server and its pool", async () => {
        const { session } = await reviewing(pool, server, relabel);
        await write(session, [{ edit: "connect", from: "exit.out", to: "s9.in" }], "mine");
        expect(ids(session.getState().baseline)).toEqual(expect.arrayContaining(["p9", "s9"]));
        expect(session.marks().map((mark) => mark.key)).toEqual(["top:meta"]);
        expect(session.getState().reviewNotice?.text).toBe(
          "Your change builds on the added blocks p9 and s9, so their additions were accepted. To take them back, remove the blocks.",
        );
      });

      it("takes in a chain: a failure, the server it targets and that server's pool", async () => {
        const { session } = await reviewing(pool, server, failure);
        await write(session, [{ edit: "set_label", id: "f9", label: "Breaks" }], "mine");
        // Nothing is left to review, so there is no baseline apart from the model.
        expect(session.getState().baseline).toBeNull();
        expect(ids(session.getState().model)).toEqual(expect.arrayContaining(["p9", "s9", "f9"]));
        expect(session.marks()).toEqual([]);
        expect(session.getState().reviewNotice?.text).toBe(
          "Your change builds on the added blocks p9, s9 and f9, so their additions were accepted. To take them back, remove the blocks.",
        );
      });

      it("takes in no outside change to a block the baseline has", async () => {
        const { session } = await reviewing((model) => {
          const till = model.components?.find((item) => item.id === "till");
          if (till) till.params.capacity = 3;
        });
        await write(session, [{ edit: "connect", from: "exit.out", to: "till.in" }], "mine");
        expect(session.marks().map((mark) => mark.key)).toEqual(["list:components:till"]);
        expect(session.getState().reviewNotice).toBeNull();
      });

      it("says nothing of a take-in when the user's own write removes the added block", async () => {
        const { session } = await reviewing(block("n2", "queue"), relabel);
        await write(session, [{ edit: "remove_component", id: "n2" }], "mine");
        expect(ids(session.getState().baseline)).not.toContain("n2");
        expect(session.marks().map((mark) => mark.key)).toEqual(["top:meta"]);
        expect(session.getState().reviewNotice).toBeNull();
      });

      it("shows no new take-in notice when the write is undone or redone", async () => {
        const { session } = await reviewing(block("n2", "queue"));
        await write(session, [{ edit: "connect", from: "exit.out", to: "n2.in" }], "mine");
        const notice = session.getState().reviewNotice;
        expect(notice?.text).toMatch(/^Your change builds on the added block n2/);
        await session.undo();
        await session.redo();
        expect(session.getState().reviewNotice?.seq ?? 0).toBeLessThanOrEqual(notice?.seq ?? 0);
      });

      it("takes in no added block the user's own write disconnects from (review r640c)", async () => {
        const { session } = await reviewing((model) => {
          model.components?.push({ id: "n2", type: "queue", params: {} });
          model.connections = [
            ...(model.connections ?? []).filter((item) => item.to !== "exit.in"),
            { from: "n2.out", to: "exit.in" },
          ];
        }, relabel);
        await write(session, [{ edit: "disconnect", from: "n2.out" }], "mine");
        expect(ids(session.getState().baseline)).not.toContain("n2");
        expect(session.marks().map((mark) => mark.key)).toContain("list:components:n2");
        expect(session.getState().reviewNotice).toBeNull();
        await session.rejectAll();
        expect(ids(session.getState().model)).not.toContain("n2");
      });

      it("takes in the rename whose new name a block taken in names (review r640b)", async () => {
        const { fake, service, session } = await reviewing(block("p1", "resource_pool"));
        session.acceptAll();
        for (const change of [
          renamed("p1", "p2"),
          block("s9", "server", { capacity: 1, pool: "p2" }),
          relabel,
        ]) {
          outside(fake, service, change);
          await vi.advanceTimersByTimeAsync(0);
        }
        await write(session, [{ edit: "connect", from: "exit.out", to: "s9.in" }], "mine");
        const baseline = session.getState().baseline;
        expect(baseline && missingBlocks(baseline, TYPES)).toEqual([]);
        expect(ids(baseline)).toEqual(expect.arrayContaining(["p2", "s9"]));
        expect(session.marks().map((mark) => mark.key)).toEqual(["top:meta"]);
        expect(session.getState().reviewNotice?.text).toBe(
          "Your change builds on the renamed block, so the rename p1 → p2 was accepted. To take it back, rename the block. " +
            "Your change builds on the added block s9, so its addition was accepted. To take it back, remove the block.",
        );
      });
    });

    // A connection to a block whose addition is still marked: its Accept alone would leave the
    // baseline naming a block it lacks, so it is refused (a rename's Accept no longer is when
    // another rename names its block: judge's decision (owner-delegated), 2026-12-20).
    const connectedToAdded = (model: Model) => {
      model.components?.push({ id: "n2", type: "queue", params: {} });
      model.connections = [
        ...(model.connections ?? []).filter((item) => item.from !== "exit.out"),
        { from: "exit.out", to: "n2.in" },
      ];
    };

    it("refuses an Accept with its own words when no marked rename explains it", async () => {
      const { session } = await reviewing(connectedToAdded);
      const marks = session.marks();
      expect(session.accept("list:connections:exit.out")).toBe(true);
      expect(session.marks()).toEqual(marks);
      expect(session.getState().reviewNotice?.text).toBe(
        "This change names n2, which is not in the model. Accept all, or reject all.",
      );
    });

    it("drops a refusal's notice with the next success, and a dismissal on every screen", async () => {
      const { session } = await reviewing(connectedToAdded, relabel);
      session.accept("list:connections:exit.out");
      expect(session.getState().reviewNotice?.refusal).toBe(true);
      expect(session.accept("top:meta")).toBe(true);
      expect(session.getState().reviewNotice).toBeNull();
      session.accept("list:connections:exit.out");
      await write(session, [{ edit: "set_label", id: "arrivals", label: "In" }], "mine");
      expect(session.getState().reviewNotice).toBeNull();
      session.accept("list:connections:exit.out");
      session.dismissReviewNotice();
      expect(session.getState().reviewNotice).toBeNull();
    });

    it("drops a refusal's notice when an outside change changes the marks", async () => {
      const { fake, service, session } = await reviewing(connectedToAdded);
      session.accept("list:connections:exit.out");
      expect(session.getState().reviewNotice?.refusal).toBe(true);
      // The other client points the connection at a block the baseline has.
      outside(fake, service, (model) => {
        model.connections = [
          ...(model.connections ?? []).filter((item) => item.from !== "exit.out"),
          { from: "exit.out", to: "till.in" },
        ];
      });
      await vi.advanceTimersByTimeAsync(0);
      expect(session.getState().reviewNotice).toBeNull();
      expect(session.accept("list:connections:exit.out")).toBe(true);
      expect(session.marks().map((mark) => mark.key)).toEqual(["list:components:n2"]);
    });

    it("lets an Accept through when the baseline already names the missing block", async () => {
      // An accepted outside connection to a block no model has leaves the baseline naming it.
      const { fake, service, session } = await reviewing((model) => {
        model.connections?.push({ from: "exit.out", to: "ghost.in" });
        model.components = model.components?.filter((item) => item.id !== "queue_9");
        model.parameters = { ...model.parameters, extra: { value: 1, type: "integer" } };
      });
      expect(session.accept("list:connections:exit.out")).toBe(true);
      const baseline = session.getState().baseline as Model;
      expect(baseline.connections).toContainEqual({ from: "exit.out", to: "ghost.in" });
      session.dismissReviewNotice();
      // Only the baseline names ghost now: the model shown drops the connection (review r641a).
      outside(fake, service, (model) => {
        relabel(model);
        model.connections = model.connections?.filter((item) => item.from !== "exit.out");
      });
      await vi.advanceTimersByTimeAsync(0);
      expect(missingBlocks(session.getState().model as Model, TYPES)).toEqual([]);
      expect(session.accept("top:meta")).toBe(true);
      expect(session.getState().reviewNotice).toBeNull();
      expect(session.marks().map((mark) => mark.key)).not.toContain("top:meta");
    });
  });

  it("accepts a rename as one change: no marks remain and nothing is written (review of PR #505)", async () => {
    const { fake, service, session } = await opened();
    session.setTypes(TYPES);
    outside(fake, service, renamed("till", "counter"));
    await vi.advanceTimersByTimeAsync(0);
    const writes = fake.requests.length;
    expect(session.accept("rename:components:till")).toBe(true);
    expect(session.marks()).toEqual([]);
    expect(fake.requests.slice(writes).filter((request) => request.method !== "GET")).toEqual([]);
  });

  // Judge's decision (owner-delegated), 2026-12-20, on review r641a's finding 5: Accept of a
  // rename adopts through adoptRename, as B's take-in does.
  describe("Accept of a rename brings its references along", () => {
    const ends = (model: Model | null | undefined) =>
      (model?.connections ?? []).map((item) => `${item.from}>${item.to}`);
    async function twoRenames(extra?: (model: Model) => void) {
      const parts = await opened();
      parts.session.setTypes(TYPES);
      for (const change of [renamed("exit", "r4"), renamed("till", "r3"), extra]) {
        if (change === undefined) continue;
        outside(parts.fake, parts.service, change);
        await vi.advanceTimersByTimeAsync(0);
      }
      return parts;
    }

    it.each(["accept", "reject"] as const)(
      "takes exit → r4 in while till → r3 stays marked, which can then be %sed",
      async (then) => {
        const { fake, service, session } = await twoRenames();
        const writes = fake.requests.filter((request) => request.method !== "GET").length;
        expect(session.accept("rename:components:exit")).toBe(true);
        expect(fake.requests.filter((request) => request.method !== "GET").length).toBe(writes);
        expect(session.getState().undoLabel).toBeNull();
        expect(session.getState().reviewNotice).toBeNull();
        expect(ends(session.getState().baseline)).toContain("till.out>r4.in");
        expect(session.marks().map((mark) => mark.key)).toEqual(["rename:components:till"]);
        if (then === "accept") {
          expect(session.accept("rename:components:till")).toBe(true);
        } else {
          fake.on(`POST /v1/projects/${PID}/model/edits`, () => {
            renamed("r3", "till")(service.model);
            service.revision += 1;
            return {
              status: 200,
              body: {
                model: structuredClone(service.model),
                revision: service.revision,
                issues: [],
              },
            };
          });
          await session.reject("rename:components:till");
          await vi.advanceTimersByTimeAsync(0);
          expect(ends(service.model)).toContain("till.out>r4.in");
        }
        expect(session.marks()).toEqual([]);
      },
    );

    it("leaves Reject all a baseline naming no missing block", async () => {
      const { service, session } = await twoRenames();
      session.accept("rename:components:exit");
      expect(session.marks().map((mark) => mark.key)).toEqual(["rename:components:till"]);
      await session.rejectAll();
      await vi.advanceTimersByTimeAsync(0);
      expect(missingBlocks(service.model, TYPES)).toEqual([]);
      expect(session.getState().reviewNotice?.text ?? "").not.toMatch(
        /names blocks it does not have/,
      );
    });

    it("keeps another outside change to a referring item marked, and its Reject restores it", async () => {
      const { fake, service, session } = await twoRenames((model) => {
        model.connections = model.connections?.filter((item) => item.from !== "r3.out");
      });
      expect(session.accept("rename:components:exit")).toBe(true);
      expect(ends(session.getState().baseline)).toContain("till.out>r4.in");
      expect(session.marks().map((mark) => mark.key)).toEqual([
        "rename:components:till",
        "list:connections:till.out",
      ]);
      // Its Reject names till, which is now r3: the rename's Reject goes first.
      fake.on(`POST /v1/projects/${PID}/model/edits`, () => {
        renamed("r3", "till")(service.model);
        service.revision += 1;
        return {
          status: 200,
          body: { model: structuredClone(service.model), revision: service.revision, issues: [] },
        };
      });
      await session.reject("rename:components:till");
      await vi.advanceTimersByTimeAsync(0);
      await session.reject("list:connections:till.out");
      await vi.advanceTimersByTimeAsync(0);
      expect(ends(service.model)).toContain("till.out>r4.in");
      expect(session.marks()).toEqual([]);
    });

    it("gives back the same marks across an undo and a redo (issue 511; review r641b)", async () => {
      // The outside label keeps a mark, so the baseline is never null and every check below
      // reads a real baseline.
      const { session } = await twoRenames((model) => {
        model.meta = { name: "Elsewhere" };
      });
      const ids = () => (session.getState().baseline?.components ?? []).map((item) => item.id);
      await write(session, [label("r3", "Till")], "mine");
      expect(session.accept("rename:components:exit")).toBe(true);
      const marks = session.marks();
      expect(marks.map((mark) => mark.key)).toEqual(["top:meta"]);
      // The undo takes the label and its take-in of till → r3 back; exit → r4 stays accepted.
      await session.undo();
      expect(session.getState().baseline).not.toBeNull();
      expect(missingBlocks(session.getState().baseline as Model, TYPES)).toEqual([]);
      expect(ids()).toEqual(expect.arrayContaining(["till", "r4"]));
      expect(ids()).not.toContain("exit");
      expect(
        session
          .marks()
          .map((mark) => mark.key)
          .sort(),
      ).toEqual(["rename:components:till", "top:meta"]);
      await session.redo();
      expect(session.getState().baseline).not.toBeNull();
      expect(missingBlocks(session.getState().baseline as Model, TYPES)).toEqual([]);
      expect(session.marks()).toEqual(marks);
    });

    // Every case of the fixture both sides read, through Accept: each other block the rename
    // changes also gets an outside label, so it is not in the rename's group and the Accept
    // must rename it itself, an expression that does not parse left as written.
    it.each(CASES.map((item) => [item.name, item] as const))(
      "follows the service's rename: %s",
      async (_name, item) => {
        const fake = new FakeService();
        const service = new ModelService(fake, { model: item.before, revision: 3 });
        const session = new CanvasSession(fake.client(), PID, { undoLimit: 100 });
        session.setTypes(CASE_TYPES);
        session.start();
        await vi.advanceTimersByTimeAsync(0);
        const old = (item as { old?: string }).old ?? "";
        const made = (item as { new?: string }).new ?? "";
        const was = new Map((item.before.components ?? []).map((c) => [c.id, c]));
        const referring = (item.after.components ?? []).filter(
          (c) => c.id !== made && JSON.stringify(was.get(c.id)) !== JSON.stringify(c),
        );
        outside(fake, service, (model) => {
          Object.assign(model, structuredClone(item.after));
          for (const c of model.components ?? []) {
            if (referring.some((other) => other.id === c.id)) c.label = "outside";
          }
        });
        await vi.advanceTimersByTimeAsync(0);
        expect(session.accept(`rename:components:${old}`)).toBe(true);
        expect(
          session
            .marks()
            .map((mark) => mark.key)
            .sort(),
        ).toEqual(referring.map((c) => `list:components:${c.id}`).sort());
        // The baseline is the service's renamed model, the outside labels apart.
        const baseline = session.getState().baseline ?? (session.getState().model as Model);
        expect(changesBetween(baseline, item.after)).toEqual([]);
      },
    );

    it("adopts an item as shown, as before, when there are no types", async () => {
      const { fake, service, session } = await opened();
      outside(fake, service, renamed("exit", "r4"));
      await vi.advanceTimersByTimeAsync(0);
      const baseline = session.getState().baseline as Model;
      const mark = session.marks().find((item) => item.key === "list:components:r4");
      if (mark === undefined) throw new Error("no addition of r4");
      expect(session.accept(mark.key)).toBe(true);
      expect(session.getState().baseline).toEqual(adopt(baseline, mark));
    });
  });

  it("rejects a rename that an expression refers to through the service's rename (issue 498)", async () => {
    // The fixture both sides read: the service renamed `level` to `tank` everywhere,
    // inside another block's expression too.
    const [item] = CASES.filter((entry) => entry.name.startsWith("an expression naming"));
    if (item === undefined) throw new Error("the fixture has no expression case");
    const fake = new FakeService();
    const service = new ModelService(fake, { model: item.before, revision: 3 });
    const session = new CanvasSession(fake.client(), PID, { undoLimit: 100 });
    session.setTypes(CASE_TYPES);
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    outside(fake, service, (model) => Object.assign(model, structuredClone(item.after)));
    await vi.advanceTimersByTimeAsync(0);
    const marks = session.marks();
    expect(marks.map((mark) => mark.key)).toEqual(["rename:components:level"]);
    expect(marks[0]?.parts?.map((part) => part.key)).toContain("list:components:sum");
    // The service answers the rename back with the model as it was.
    fake.on(`POST /v1/projects/${PID}/model/edits`, () => {
      service.model = structuredClone(item.before);
      service.revision += 1;
      return {
        status: 200,
        body: { model: structuredClone(item.before), revision: service.revision, issues: [] },
      };
    });
    await session.reject("rename:components:level");
    expect(fake.requested("POST", `/v1/projects/${PID}/model/edits`).at(-1)?.body).toEqual({
      edits: [{ edit: "rename_component", id: "tank", new_id: "level" }],
      base_revision: 4,
    });
    expect(session.getState().model).toEqual(item.before);
    expect(session.marks()).toEqual([]);
    // One undo step: Undo puts the rename back.
    await session.undo();
    expect(service.model).toEqual(item.after);
  });

  it("refuses Reject while a write awaits its answer, and for a mark not shown", async () => {
    const { fake, service, session } = await opened();
    outside(fake, service, capacity());
    await vi.advanceTimersByTimeAsync(0);
    const [mark] = session.marks();
    const release = fake.holdWrites();
    const pending = write(session, [label("exit", "E")]);
    expect(await session.reject(mark?.key ?? "")).toBeNull();
    expect(await session.rejectAll()).toBeNull();
    release();
    await pending;
    expect(await session.reject("list:components:nothing")).toBeNull();
    expect(fake.requested("PUT", MODEL)).toHaveLength(0);
  });
});

describe("a whole number too large for the browser (issue 873)", () => {
  /** The coffee shop, whose first experiment has the seed 9007199254740993 in the file. */
  async function opened() {
    const made = setup();
    Object.assign(made.service.model.experiments?.[0] ?? {}, { seed: 9007199254740992 });
    made.fake.sentAs = (json) =>
      json.replaceAll('"seed":9007199254740992', '"seed":9007199254740993');
    made.session.start();
    await vi.advanceTimersByTimeAsync(0);
    return made;
  }
  const why = /^Nothing was changed\. It would write 9007199254740993 back as another number/;

  it("is not rounded by Undo or Redo, which say why", async () => {
    const { fake, session } = await opened();
    expect((await write(session, [label("till", "Desk")]))?.kind).toBe("ok");
    expect(await session.undo()).toBeNull();
    expect(session.getState().reviewNotice?.text).toMatch(why);
    expect(session.getState()).toMatchObject({ busy: false, undoLabel: "change" });
    expect(fake.requested("PUT", MODEL)).toHaveLength(0);
    // The next change that is saved takes the notice away.
    expect((await write(session, [label("till", "Till")]))?.kind).toBe("ok");
    expect(session.getState().reviewNotice).toBeNull();
    session.stop();
  });

  it("is not rounded by an edit that takes it along, and one typed is saved", async () => {
    const { fake, session } = await opened();
    const along: Edit = { edit: "set_path", path: "/meta/x", value: { a: [9007199254740992] } };
    expect(await write(session, [along])).toBeNull();
    expect(session.getState().reviewNotice?.text).toMatch(why);
    const typed = {
      field: { place: "x", words: "X" },
      typed: "5",
      plan: () => ({ kind: "edits" as const, label: "x", edits: [along] }),
      gone: () => null,
    };
    expect(session.commit(typed)).toBe(false);
    expect(session.getState().unsaved[0]?.text).toMatch(/^Not saved: X, "5"\. It would write/);
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    // The number itself, typed, is what the user means.
    const alone: Edit = { edit: "set_path", path: "/meta/x", value: 9007199254740992 };
    // A button's edit has it from the model, as "Use parameter" does when it is unticked.
    expect(await write(session, [alone])).toBeNull();
    const change = { ...typed, plan: () => ({ ...typed.plan(), edits: [alone] }) };
    // Nor is it what was typed here: a state's new name takes its number along.
    expect(session.commit(change)).toBe(false);
    expect(session.commit({ ...change, typed: "9007199254740992" })).toBe(true);
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    session.stop();
  });
});

describe("an error while an answer is handled", () => {
  const idle = { busy: false, saving: false, starting: false, failing: false };

  async function opened() {
    const fake = new FakeService();
    const service = new ModelService(fake, { model: coffeeShop(), revision: 3 });
    const client = fake.client();
    const session = new CanvasSession(client, PID, { undoLimit: 100 });
    session.start();
    await vi.advanceTimersByTimeAsync(0);
    return { fake, service, client, session };
  }
  /** An answer no handler can read: the model is not an object. */
  const unreadable = (revision: number) =>
    ({ kind: "ok", status: 200, data: { model: null, revision, issues: [] } }) as never;

  async function takesAWrite(session: CanvasSession) {
    expect(session.getState()).toMatchObject(idle);
    expect((await write(session, [label("till", "After")]))?.kind).toBe("ok");
  }

  it("frees the canvas after a write, and reads again what the service holds", async () => {
    const { fake, service, client, session } = await opened();
    service.outsideWrite((model) => model.components?.pop());
    fake.sockets[0]?.emit({ type: "model", revision: 4, client: "script" });
    await vi.advanceTimersByTimeAsync(0);
    vi.spyOn(client, "putModel").mockImplementationOnce(async (_pid, model) => {
      service.outsideWrite(() => {
        service.model = structuredClone(model);
      });
      return unreadable(5);
    });
    const failed = expect(session.rejectAll()).rejects.toThrow(TypeError);
    await vi.advanceTimersByTimeAsync(0);
    await failed;
    expect(session.getState()).toMatchObject({ ...idle, revision: 5 });
    expect(session.getState().model).toEqual(service.model);
    await takesAWrite(session);
    session.stop();
  });

  it("frees the canvas after a run's start", async () => {
    const { client, session } = await opened();
    vi.spyOn(client, "startRun").mockRejectedValueOnce(new Error("no answer"));
    await expect(session.startRun(null)).rejects.toThrow("no answer");
    await takesAWrite(session);
    session.stop();
  });

  it("frees the canvas after a refused write whose reload fails, and does not ask for ever", async () => {
    const { service, client, session } = await opened();
    service.outsideWrite((model) => model.components?.pop());
    const read = vi.spyOn(client, "getModel").mockRejectedValue(new Error("no answer"));
    const told = vi.spyOn(console, "error").mockImplementation(() => {});
    const failed = expect(write(session, [label("till", "Mine")])).rejects.toThrow("no answer");
    await vi.advanceTimersByTimeAsync(0);
    await failed;
    expect(read).toHaveBeenCalledTimes(2);
    expect(told).toHaveBeenCalledTimes(1); // The reload that follows the write's own.
    expect(session.getState()).toMatchObject(idle);
    session.stop();
  });
});
