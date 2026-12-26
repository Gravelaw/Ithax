/** What happened since the run Results shows (spec 3 "The run shown"; issue 592). */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Run } from "../api/types";
import { useRunFeed } from "../canvas/useSession";
import { FakeService } from "../test/fakes";
import { aRun, RID } from "../test/runs";
import { newerRun, RESTS_MS, RunNews } from "./RunNews";

const going = aRun({ run_id: "going", state: "running" });
const done = aRun({ run_id: "done" });
const failed = aRun({ run_id: "failed", state: "failed" });
const member = { id: "a", experiment_id: "base", run_id: "going", reused: false };

function News({
  client,
  ...rest
}: Pick<Parameters<typeof RunNews>[0], "client" | "isModelChanged" | "readAt" | "onGo">) {
  return <RunNews client={client} pid="p1" rid={RID} feed={useRunFeed(client, "p1")} {...rest} />;
}

function news(runs: readonly Run[], isModelChanged = false, readAt: number | null = null) {
  const fake = new FakeService().answer("GET /v1/projects/p1/runs", runs);
  const go = vi.fn();
  const client = fake.client();
  render(<News client={client} isModelChanged={isModelChanged} readAt={readAt} onGo={go} />);
  return { fake, go, user: userEvent.setup() };
}

describe("the newer run", () => {
  it("is one that goes on, else the last done, after the run shown", () => {
    expect(newerRun([aRun(), going, done], RID)).toBe(going);
    expect(newerRun([aRun(), done, failed], RID)).toBe(done);
    expect(newerRun([done, going, aRun(), failed], RID)).toBeNull();
    expect(newerRun([going], RID)).toBeNull();
    const chain = aRun({ run_id: "chain", state: "running", chain: { members: [member] } });
    expect(newerRun([aRun(), chain, going], RID)).toBe(chain);
    // The runs of the chain shown are listed after it, and are not newer than it (review).
    const shown = aRun({ chain: { members: [{ ...member, run_id: "done" }] } });
    expect(newerRun([shown, done], RID)).toBeNull();
    expect(newerRun([shown, done, going], RID)).toBe(going);
  });
});

it("says nothing when nothing happened", async () => {
  const { fake } = news([done, aRun()]);
  await vi.waitFor(() => expect(fake.requested("GET", "/v1/projects/p1/runs")).toHaveLength(1));
  expect(screen.queryByRole("button")).toBeNull();
});

it("says that a newer run goes on, and then that it is done, with a way to each", async () => {
  const { fake, go, user } = news([aRun(), going]);
  expect(await screen.findByText(/A newer run is in progress\./)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "See the run" }));
  expect(go).toHaveBeenLastCalledWith({ screen: "monitor", projectId: "p1", runId: "going" });
  fake.answer("GET /v1/projects/p1/runs", [aRun(), { ...going, state: "done" }]);
  act(() => fake.sockets[0]?.emit({ type: "run", run_id: "going", state: "done" }));
  expect(await screen.findByText(/A newer run is done\./)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "See its results" }));
  expect(go).toHaveBeenLastCalledWith({ screen: "results", projectId: "p1", runId: "going" });
});

it("says that the model has changed since the run", async () => {
  const { go, user } = news([aRun()], true);
  expect(screen.getByText(/The model has changed since this run/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "See the model" }));
  expect(go).toHaveBeenLastCalledWith({ screen: "canvas", projectId: "p1" });
});

it("says so as the model changes, and no longer once an undo brings back the one that ran", async () => {
  const { fake } = news([aRun()]);
  const change = (revision: number, model_changed: boolean) => {
    fake.answer(`GET /v1/runs/${RID}/summary`, {
      summary: {},
      findings: [],
      issues: [],
      model_changed,
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision, client: null }));
  };
  await vi.waitFor(() => expect(fake.sockets).toHaveLength(1));
  // The revision was not known when the summary was read, so the first asks too.
  change(4, false);
  change(5, true);
  const told = /The model has changed since this run/;
  expect(await screen.findByText(told, undefined, { timeout: 3 * RESTS_MS })).toBeVisible();
  expect(fake.requested("GET", `/v1/runs/${RID}/summary`)).toHaveLength(1);
  change(6, false);
  await vi.waitFor(() => expect(screen.queryByText(told)).toBeNull(), { timeout: 3 * RESTS_MS });
});

it.each([
  ["was read before the change", 3],
  ["was read while the revision was not known yet", null],
])("asks again when the summary %s, and until it is told", async (_, readAt) => {
  const { fake } = news([aRun()], false, readAt);
  let asked = 0;
  fake.on(`GET /v1/runs/${RID}/summary`, () => {
    asked += 1;
    const body = { summary: {}, findings: [], issues: [], model_changed: true };
    return asked === 1 ? "unreachable" : { status: 200, body };
  });
  await vi.waitFor(() => expect(fake.sockets).toHaveLength(1));
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    act(() => fake.sockets[0]?.emit({ type: "model", revision: 4, client: null }));
    await act(() => vi.advanceTimersByTimeAsync(RESTS_MS));
    expect(asked).toBe(1);
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    expect(await screen.findByText(/The model has changed since this run/)).toBeVisible();
    expect(asked).toBe(2);
  } finally {
    vi.useRealTimers();
  }
});
