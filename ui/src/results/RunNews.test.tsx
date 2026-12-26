/** What happened since the run Results shows (spec 3 "The run shown"; issue 592). */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Run } from "../api/types";
import { FakeService } from "../test/fakes";
import { aRun, RID } from "../test/runs";
import { newerRun, RunNews } from "./RunNews";

const going = aRun({ run_id: "going", state: "running" });
const done = aRun({ run_id: "done" });
const failed = aRun({ run_id: "failed", state: "failed" });
const member = { id: "a", experiment_id: "base", run_id: "going", reused: false };

function news(runs: readonly Run[], isModelChanged = false) {
  const fake = new FakeService().answer("GET /v1/projects/p1/runs", runs);
  const go = vi.fn();
  render(
    <RunNews client={fake.client()} pid="p1" rid={RID} isModelChanged={isModelChanged} onGo={go} />,
  );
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
