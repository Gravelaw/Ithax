/** The run chip of the top bar (issue 845), against a fake service and fake sockets. */
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Run } from "../api/types";
import { FakeService } from "../test/fakes";
import { aRun, RID } from "../test/runs";
import { chipOf, RunChip, startedRuns } from "./RunChip";
import { HOME, type Route } from "./router";

const NEXT = "20261108T110000-BBBBBB";
const SEEN = new Set([RID, NEXT]);

describe("what the chip says", () => {
  it.each<[string, Run[], string | undefined, string | undefined]>([
    ["no run", [], undefined, undefined],
    ["a run that waits", [aRun({ state: "queued" })], "Run waiting to start", RID],
    ["a run that runs", [aRun(), aRun({ run_id: NEXT, state: "running" })], "Running", NEXT],
    [
      "two that go on",
      [aRun({ state: "running" }), aRun({ run_id: NEXT, state: "queued" })],
      "2 runs going on",
      NEXT,
    ],
    ["the last one done", [aRun()], "Run done", RID],
    ["the last one failed", [aRun({ state: "failed" })], "Run failed", RID],
    ["the last one cancelled", [aRun({ state: "cancelled" })], undefined, undefined],
  ])("of %s", (_, runs, text, rid) => {
    const chip = chipOf(runs, SEEN);
    expect(chip?.text).toBe(text);
    expect(chip?.run.run_id).toBe(rid);
  });

  it("tells the newest that was watched, not one cancelled or never watched", () => {
    const runs = [aRun({ state: "failed" }), aRun({ run_id: NEXT, state: "cancelled" })];
    expect(chipOf(runs, SEEN)).toMatchObject({ text: "Run failed", run: { run_id: RID } });
    const both = [aRun({ state: "failed" }), aRun({ run_id: NEXT })];
    expect(chipOf(both, new Set([RID]))?.text).toBe("Run failed");
  });

  it("takes a chain as one run", () => {
    const chain = { members: [{ id: "one", run_id: NEXT }] } as unknown as NonNullable<
      Run["chain"]
    >;
    const runs = [aRun({ chain, state: "running" }), aRun({ run_id: NEXT, state: "running" })];
    expect(startedRuns(runs).map(({ run_id }) => run_id)).toEqual([RID]);
  });

  it("says nothing of a run that had ended before it was watched", () => {
    expect(chipOf([aRun()], new Set())).toBeNull();
  });
});

const PATH = "GET /v1/projects/p1/runs";

function chip(fake: FakeService, route: Route = HOME) {
  const go = vi.fn();
  const client = fake.client();
  const at = (next: Route) => <RunChip client={client} pid="p1" route={next} onGo={go} />;
  const view = render(at(route));
  return { go, show: (next: Route) => view.rerender(at(next)) };
}

async function told(fake: FakeService, state: Run["state"]) {
  fake.answer(PATH, [aRun({ state })]);
  await act(async () => fake.sockets[0]?.emit({ type: "run", run_id: RID, state }));
}

describe("the chip", () => {
  it("follows a run to its end, opens it, and is gone once its results were opened", async () => {
    const fake = new FakeService().answer(PATH, [aRun({ state: "running" })]);
    const { go, show } = chip(fake);
    await userEvent.click(await screen.findByRole("button", { name: "Running" }));
    expect(go).toHaveBeenLastCalledWith({ screen: "monitor", projectId: "p1", runId: RID });
    await told(fake, "done");
    await userEvent.click(await screen.findByRole("button", { name: "Run done" }));
    const results: Route = { screen: "results", projectId: "p1", runId: RID };
    expect(go).toHaveBeenLastCalledWith(results);
    show(results);
    expect(screen.queryByRole("button")).toBeNull();
    show(HOME);
    await waitFor(() => expect(fake.requested("GET", "/v1/projects/p1/runs")).toHaveLength(4));
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("still tells a run that ended while an older one's results are shown", async () => {
    const fake = new FakeService().answer(PATH, [aRun({ state: "running" })]);
    const { go } = chip(fake, { screen: "results", projectId: "p1", runId: NEXT });
    await screen.findByRole("button", { name: "Running" });
    await told(fake, "failed");
    await userEvent.click(await screen.findByRole("button", { name: "Run failed" }));
    expect(go).toHaveBeenLastCalledWith({ screen: "monitor", projectId: "p1", runId: RID });
  });

  it("still tells a done run on Results that names no run, which may show another", async () => {
    const older = aRun();
    const fake = new FakeService().answer(PATH, [older, aRun({ run_id: NEXT, state: "running" })]);
    const { go } = chip(fake, { screen: "results", projectId: "p1" });
    await screen.findByRole("button", { name: "Running" });
    fake.answer(PATH, [older, aRun({ run_id: NEXT })]);
    await act(async () => fake.sockets[0]?.emit({ type: "run", run_id: NEXT, state: "done" }));
    await userEvent.click(await screen.findByRole("button", { name: "Run done" }));
    expect(go).toHaveBeenLastCalledWith({ screen: "results", projectId: "p1", runId: NEXT });
  });

  it("still tells a failed run on Results, which shows the newest one that is done", async () => {
    const older = aRun();
    const fake = new FakeService().answer(PATH, [older, aRun({ run_id: NEXT, state: "running" })]);
    const { show } = chip(fake);
    await screen.findByRole("button", { name: "Running" });
    fake.answer(PATH, [older, aRun({ run_id: NEXT, state: "failed" })]);
    show({ screen: "results", projectId: "p1" });
    expect(await screen.findByRole("button", { name: "Run failed" })).toBeVisible();
    show({ screen: "results", projectId: "p1", runId: NEXT });
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
    show(HOME);
    await waitFor(() => expect(fake.requested("GET", "/v1/projects/p1/runs")).toHaveLength(3));
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("is gone once the events are lost, since nothing tells of the run's end", async () => {
    const fake = new FakeService().answer(PATH, [aRun({ state: "running" })]);
    chip(fake);
    await screen.findByRole("button", { name: "Running" });
    await act(async () => fake.sockets[0]?.serverClose(1006, "gone"));
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("is not on the screen of the runs, which says it itself", async () => {
    const fake = new FakeService().answer(PATH, [aRun({ state: "running" })]);
    const { show } = chip(fake, { screen: "monitor", projectId: "p1" });
    await waitFor(() => expect(fake.requested("GET", "/v1/projects/p1/runs")).toHaveLength(1));
    expect(screen.queryByRole("button")).toBeNull();
    show(HOME);
    expect(await screen.findByRole("button", { name: "Running" })).toBeVisible();
  });

  it("reads the runs again on another screen, in case an event was missed", async () => {
    const fake = new FakeService().answer(PATH, [aRun({ state: "running" })]);
    const { show } = chip(fake);
    await screen.findByRole("button", { name: "Running" });
    fake.answer(PATH, [aRun({ state: "cancelled" })]);
    show({ screen: "canvas", projectId: "p1" });
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
  });
});
