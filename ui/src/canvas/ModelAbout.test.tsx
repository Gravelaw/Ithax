/** What the side panel says of the model with nothing selected (issue 845). */
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Model } from "../api/types";
import { FakeService } from "../test/fakes";
import { aRun, LINE_FINDINGS, lineSummary, RID, STEP_WARNING } from "../test/runs";
import { firstSentence, ModelAbout, useLastDone } from "./ModelAbout";

const MODEL: Model = {
  meta: { name: "Three-machine line", description: "Where do parts wait? Each part is cut." },
};
const RUNS = "GET /v1/projects/p1/runs";
const go = vi.fn();

function About({ client, model }: { client: ReturnType<FakeService["client"]>; model: Model }) {
  return (
    <ModelAbout
      model={model}
      fallback="Line"
      experiment={{ id: "base", length: "110 h" }}
      answer={useLastDone(client, "p1").answer}
      projectId="p1"
      onGo={go}
    />
  );
}

function answered(): FakeService {
  return new FakeService()
    .answer(RUNS, [aRun(), aRun({ run_id: "later", state: "failed" })])
    .answer(`GET /v1/runs/${RID}/summary`, {
      summary: lineSummary(),
      findings: LINE_FINDINGS,
      issues: [],
    });
}

describe("the model in the side panel", () => {
  it("names it, its question, run length, key measure and last answer", async () => {
    render(<About client={answered().client()} model={MODEL} />);
    expect(screen.getByRole("heading", { name: "Three-machine line" })).toBeVisible();
    expect(screen.getByText("Where do parts wait?")).toBeVisible();
    expect(screen.getByText("110 h")).toBeVisible();
    expect(await screen.findByText("cut: average wait, 1.8 min")).toBeVisible();
    expect(screen.getByText(new RegExp(LINE_FINDINGS[0]?.text ?? "none"))).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "See the results" }));
    expect(go).toHaveBeenLastCalledWith({ screen: "results", projectId: "p1", runId: RID });
  });

  it("says the run's warnings before its answer (issue 1017)", async () => {
    const fake = answered().answer(`GET /v1/runs/${RID}/summary`, {
      summary: { ...lineSummary(), warnings: [STEP_WARNING] },
      findings: LINE_FINDINGS,
      issues: [],
    });
    render(<About client={fake.client()} model={MODEL} />);
    expect(await screen.findByText(/The results depend on the step/)).toBeVisible();
    expect(screen.getByText(/this run gives no answer yet/)).toBeVisible();
    expect(screen.queryByText("Key measure")).toBeNull();
  });

  it("says there is no answer yet, and shows the first one when its run is done", async () => {
    const fake = answered().answer(RUNS, []);
    const client = fake.client();
    render(<About client={client} model={{}} />);
    expect(screen.getByRole("heading", { name: "Line" })).toBeVisible();
    expect(await screen.findByText("None yet. Press Run to get one.")).toBeVisible();
    await waitFor(() => expect(fake.sockets).toHaveLength(1));
    fake.answer(RUNS, [aRun()]);
    await act(async () => fake.sockets[0]?.emit({ type: "run", run_id: RID, state: "done" }));
    expect(await screen.findByText(/^From the run of 8 Nov 2026/)).toBeVisible();
  });

  it.each([
    ["One sentence only", "One sentence only", ""],
    ["About 1.5 min each. Then more.", "About 1.5 min each.", "Then more."],
    ["Is it full? 3 rooms.", "Is it full?", "3 rooms."],
    ["", "", ""],
  ])("shows %j as its first sentence and the rest", (text, first, rest) => {
    expect(firstSentence(text)).toEqual([first, rest]);
  });

  it("does not say that there is no answer when it cannot be read", async () => {
    const fake = new FakeService().answer(RUNS, [aRun()]);
    render(<About client={fake.client()} model={MODEL} />);
    await waitFor(() => expect(fake.requested("GET", `/v1/runs/${RID}/summary`)).toHaveLength(1));
    expect(screen.queryByText("Last answer")).toBeNull();
    expect(screen.queryByText(/^None yet/)).toBeNull();
  });

  it("says that nothing stands out when no finding rule fired", async () => {
    const fake = answered().answer(`GET /v1/runs/${RID}/summary`, {
      summary: lineSummary(),
      findings: [],
      issues: [],
    });
    render(<About client={fake.client()} model={MODEL} />);
    expect(await screen.findByText(/^Nothing stands out\./)).toBeVisible();
  });

  it("reads a file whose name and description are no text", () => {
    render(<About client={answered().client()} model={{ meta: { name: 3, description: [] } }} />);
    expect(screen.getByRole("heading", { name: "Line" })).toBeVisible();
  });

  it("asks after each change whether the model is still the one that ran (issue 269)", async () => {
    const summary = { summary: lineSummary(), findings: LINE_FINDINGS, issues: [] };
    const path = `/v1/runs/${RID}/summary`;
    const fake = answered().answer(`GET ${path}`, { ...summary, model_changed: false });
    const client = fake.client();
    const { result, rerender } = renderHook(({ at }) => useLastDone(client, "p1", at), {
      initialProps: { at: 1 },
    });
    const changed = () => {
      const { answer } = result.current;
      return answer === null || answer === "none" ? null : answer.body.model_changed;
    };
    await waitFor(() => expect(changed()).toBe(false));
    fake.answer(`GET ${path}`, { ...summary, model_changed: true });
    rerender({ at: 2 });
    rerender({ at: 3 });
    await waitFor(() => expect(changed()).toBe(true), { timeout: 3000 });
    // The two changes, close together, asked once.
    expect(fake.requested("GET", path)).toHaveLength(2);
  });

  it("gives a chain's last model as the answer, and never another of its models", async () => {
    const member = (id: string, run_id: string) => ({
      id,
      run_id,
      experiment_id: "base",
      reused: false,
    });
    const chain = (run_id: string, state: "done" | "running", first: string, last: string) =>
      aRun({ run_id, state, chain: { members: [member("one", first), member("two", last)] } });
    const summary = { summary: lineSummary(), findings: [], issues: [] };
    // The second chain is still at its last model, so its first one is the newest run done.
    const fake = new FakeService()
      .answer(RUNS, [
        chain("c1", "done", "a1", "b1"),
        aRun({ run_id: "a1" }),
        aRun({ run_id: "b1" }),
        chain("c2", "running", "a2", "b2"),
        aRun({ run_id: "a2" }),
        aRun({ run_id: "b2", state: "running" }),
      ])
      .answer("GET /v1/runs/b1/summary", summary);
    const client = fake.client();
    const { result } = renderHook(() => useLastDone(client, "p1"));
    await waitFor(() => expect(result.current.answer).not.toBeNull());
    expect(result.current.answer).toMatchObject({ run: { run_id: "c1" } });
    expect(fake.requested("GET", "/v1/runs/a2/summary")).toHaveLength(0);
    // A newer chain that took the last model's run again has the same answer, asked once.
    fake.answer(RUNS, [
      chain("c1", "done", "a1", "b1"),
      aRun({ run_id: "b1" }),
      chain("c3", "done", "a3", "b1"),
    ]);
    await act(async () => fake.sockets[0]?.emit({ type: "run", run_id: "c3", state: "done" }));
    await waitFor(() => expect(result.current.answer).toMatchObject({ run: { run_id: "c3" } }));
    expect(fake.requested("GET", "/v1/runs/b1/summary")).toHaveLength(1);
  });

  it("asks again when the question whether the model has changed fails (review)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const summary = { summary: lineSummary(), findings: LINE_FINDINGS, issues: [] };
      const path = `/v1/runs/${RID}/summary`;
      const fake = answered().answer(`GET ${path}`, { ...summary, model_changed: false });
      const client = fake.client();
      const { result, rerender } = renderHook(({ at }) => useLastDone(client, "p1", at), {
        initialProps: { at: 1 },
      });
      await waitFor(() => expect(result.current.answer).not.toBeNull());
      fake.on(`GET ${path}`, () => "unreachable");
      rerender({ at: 2 });
      await vi.advanceTimersByTimeAsync(1500);
      fake.answer(`GET ${path}`, { ...summary, model_changed: true });
      await vi.advanceTimersByTimeAsync(5500);
      await waitFor(() =>
        expect(result.current.answer).toMatchObject({ body: { model_changed: true } }),
      );
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks again after an edit saved while the run's summary was read (review)", async () => {
    const summary = { summary: lineSummary(), findings: LINE_FINDINGS, issues: [] };
    const path = `/v1/runs/${RID}/summary`;
    const fake = answered().answer(`GET ${path}`, { ...summary, model_changed: false });
    const release = fake.hold(`GET ${path}`);
    const client = fake.client();
    const { result, rerender } = renderHook(({ at }) => useLastDone(client, "p1", at), {
      initialProps: { at: 1 },
    });
    await waitFor(() => expect(fake.requested("GET", path)).toHaveLength(1));
    rerender({ at: 2 });
    act(release);
    await waitFor(() => expect(result.current.answer).not.toBeNull());
    await waitFor(() => expect(fake.requested("GET", path)).toHaveLength(2), { timeout: 3000 });
  });
});
