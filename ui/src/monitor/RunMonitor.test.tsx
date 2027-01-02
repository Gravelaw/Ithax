/**
 * The Run monitor (spec 3 "Screens" 5, "Progress events" and "Run monitor, Results and
 * Settings") against a fake service and fake sockets.
 */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Project } from "../api/types";
import { LOST_CONTACT } from "../components/ServiceProblem";
import { whenText } from "../results/display";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, type FakeSocket, SETTINGS } from "../test/fakes";
import { aRun, RID } from "../test/runs";
import { noNumbersText } from "./LiveNumbers";
import { CANCEL_WAIT, chooseRun, RunMonitor } from "./RunMonitor";

const PROJECT: Project = {
  id: "p1",
  name: "Shop",
  created: null,
  layout_version: 1,
  model_revision: 0,
  path: "/p1",
  available: true,
  opened: null,
  template: null,
  lesson_step: null,
  edited: null,
  problem: null,
};
const OLD_AT = "2026-11-08T09:00:00.000Z";
const NEXT_AT = "2026-11-08T11:00:00.000Z";
const OLD = "20261108T090000-AAAAAA";
const NEXT = "20261108T110000-BBBBBB";

function monitor(fake: FakeService, runId?: string) {
  const go = vi.fn();
  const view = render(
    <RunMonitor client={fake.client()} project={PROJECT} runId={runId} onGo={go} />,
    {
      wrapper: ({ children }) => (
        <SettingsProvider
          client={fake.client()}
          initial={{ ...SETTINGS, run_time_limit_s: 90 }}
          root={document.documentElement}
        >
          {children}
        </SettingsProvider>
      ),
    },
  );
  return { go, view, user: userEvent.setup() };
}

/** The run's events socket, once opened. */
async function runSocket(fake: FakeService, rid = RID): Promise<FakeSocket> {
  await waitFor(() =>
    expect(fake.sockets.some((socket) => socket.url.endsWith(`/v1/runs/${rid}/events`))).toBe(true),
  );
  const socket = fake.sockets.filter((item) => item.url.endsWith(`/v1/runs/${rid}/events`)).at(-1);
  if (socket === undefined) throw new Error("no socket");
  return socket;
}

function projectSocket(fake: FakeService): FakeSocket {
  const socket = fake.sockets.find((item) => item.url.endsWith("/v1/projects/p1/events"));
  if (socket === undefined) throw new Error("no project socket");
  return socket;
}

describe("how long a run has run (issue 799)", () => {
  const started = new Date(Date.now() - 65_000).toISOString();

  it("says it, and the limit in force, only while the run runs", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({ state: "running", fraction: 0, started, ended: null, time_limit_s: 600 }),
    ]);
    monitor(fake);
    const socket = await runSocket(fake);
    socket.open();
    expect(screen.queryByRole("timer")).toBeNull();
    act(() => socket.emit({ type: "state", state: "running" }));
    expect((await screen.findByRole("timer")).textContent).toMatch(/^1 min [5-9] s$/);
    // The run's own limit, not the one Settings holds now, which is 90 s here.
    expect(screen.getByText(/It is stopped after 10 min\.$/)).toBeVisible();
    expect(screen.queryByText(/1 min 30 s/)).toBeNull();
    act(() => socket.emit({ type: "state", state: "done" }));
    expect(screen.queryByRole("timer")).toBeNull();
  });

  it.each([
    ["of a service that does not give it", {}],
    ["of a chain, whose members each have it", { time_limit_s: null, chain: { members: [] } }],
  ])("names no limit %s", async (_, change) => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({ state: "running", started, ended: null, ...change }),
    ]);
    monitor(fake);
    const socket = await runSocket(fake);
    act(() => socket.emit({ type: "state", state: "running" }));
    expect(await screen.findByRole("timer")).toBeVisible();
    expect(screen.queryByText(/is stopped after/)).toBeNull();
  });
});

describe("the time a run takes and the list of runs (issue 592)", () => {
  const size = { scenarios: 2, replications: 30, search: false };

  it("tells about how long it takes yet, and once it ended how long it took", async () => {
    const started = new Date(Date.now() - 30_000).toISOString();
    const ended = new Date(Date.now()).toISOString();
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({
        state: "running",
        started,
        ended: null,
        size,
        replicating: { started, ended: null, at_once: null },
      }),
    ]);
    monitor(fake);
    const socket = await runSocket(fake);
    act(() => {
      socket.emit({ type: "state", state: "running" });
      socket.emit({ type: "progress", fraction: 0.5, message: "" });
    });
    expect(await screen.findByText(/About 30 s left\./)).toBeVisible();
    fake.answer("GET /v1/projects/p1/runs", [aRun({ started, ended, size })]);
    act(() => {
      socket.emit({ type: "state", state: "done" });
      projectSocket(fake).emit({ type: "run", run_id: RID, state: "done" });
    });
    expect(await screen.findByText("Took 30 s.")).toBeVisible();
    expect(screen.queryByText(/left\./)).toBeNull();
  });

  it("tells the time left from when the share came, on a page opened later", async () => {
    const started = new Date(Date.now() - 1140_000).toISOString();
    const four = { scenarios: 1, replications: 4, search: false };
    const run = aRun({ state: "running", started, ended: null, size: four });
    // The list was read before the first repeat run started; the run is asked for it.
    const fake = new FakeService()
      .answer("GET /v1/projects/p1/runs", [run])
      .answer(`GET /v1/runs/${RID}`, {
        ...run,
        replicating: { started, ended: null, at_once: 1, at_most: null },
      });
    monitor(fake);
    const socket = await runSocket(fake);
    act(() => {
      socket.emit({ type: "state", state: "running" });
      socket.emit({ type: "progress", fraction: 0.25, message: "", age_s: 540 });
    });
    expect(await screen.findByText(/About 21 min left\./)).toBeVisible();
    // The same share told again, with another message, came no later.
    act(() => socket.emit({ type: "progress", fraction: 0.25, message: "Going on" }));
    expect(screen.getByText(/About 21 min left\./)).toBeVisible();
    expect(fake.requested("GET", `/v1/runs/${RID}`)).toHaveLength(1);
  });

  it("asks again for how many repeat runs go on at once after the service was not reached", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const started = new Date(Date.now() - 400_000).toISOString();
      const four = { scenarios: 1, replications: 4, search: false };
      const run = aRun({ state: "running", started, ended: null, size: four });
      let asked = 0;
      const replicating = { started, ended: null, at_once: 1, at_most: null };
      const fake = new FakeService()
        .answer("GET /v1/projects/p1/runs", [run])
        .on(`GET /v1/runs/${RID}`, () => {
          asked += 1;
          return asked === 1 ? "unreachable" : { status: 200, body: { ...run, replicating } };
        });
      monitor(fake);
      const socket = await runSocket(fake);
      act(() => {
        socket.emit({ type: "state", state: "running" });
        socket.emit({ type: "progress", fraction: 0.5, message: "" });
      });
      await waitFor(() => expect(asked).toBe(1));
      expect(screen.queryByText(/ left\./)).toBeNull();
      await act(() => vi.advanceTimersByTimeAsync(5_000));
      expect(await screen.findByText(/About .* left\./)).toBeVisible();
      expect(asked).toBe(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("lists the newest first, by when it started, its experiment and how much it is", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({ run_id: OLD, created: OLD_AT, size: { ...size, scenarios: 1 }, note: "One till." }),
      aRun({ size, ended: null, state: "running" }),
      aRun({ run_id: NEXT, created: NEXT_AT, experiment_id: null, started: null, ended: null }),
    ]);
    monitor(fake, OLD);
    const [, ...rows] = await screen.findAllByRole("row");
    expect(rows.map((row) => within(row).getByRole("rowheader").textContent)).toEqual([
      whenText(NEXT_AT),
      whenText(aRun().created),
      whenText(OLD_AT),
    ]);
    const texts = rows.map((row) => row.textContent);
    expect(texts[0]).toContain("one plan");
    expect(texts[1]).toContain("2 options, 30 repeat runs each");
    expect(texts[2]).toMatch(/base30 repeat runsOne till\.2 s/);
  });
});

describe("which run the monitor shows", () => {
  it("takes the most recent unfinished run, else the most recent", () => {
    expect(chooseRun([])).toBeNull();
    expect(
      chooseRun([
        aRun({ run_id: OLD, state: "running" }),
        aRun({ run_id: RID, state: "queued" }),
        aRun({ run_id: NEXT, state: "done" }),
      ]),
    ).toBe(RID);
    expect(chooseRun([aRun({ run_id: OLD }), aRun({ run_id: NEXT, state: "failed" })])).toBe(NEXT);
  });

  it("finds the running run on a fresh load, and shows its state, progress and message", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({ run_id: OLD }),
      aRun({ state: "running", fraction: 0.4 }),
    ]);
    monitor(fake);
    const socket = await runSocket(fake);
    socket.open();
    expect(socket.sent).toEqual([JSON.stringify({ token: "test-token" })]);
    act(() => {
      socket.emit({ type: "state", state: "running" });
      socket.emit({
        type: "progress",
        fraction: 0.4,
        message: "Scenario 1 of 1, replication 12 of 30",
      });
    });
    expect(screen.getByRole("heading", { name: `Run ${RID}` })).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent("Running");
    const bar = screen.getByRole("progressbar", { name: `Progress of run ${RID}` });
    expect(bar).toHaveAttribute("aria-valuenow", "40");
    expect(bar).toHaveAttribute("aria-valuetext", "40%, Scenario 1 of 1, replication 12 of 30");
    expect(
      screen.getByText("Scenario 1 of 1, replication 12 of 30", { exact: false }),
    ).toBeVisible();
    expect(screen.getByText(noNumbersText(aRun()))).toBeVisible();
    expect(noNumbersText(aRun())).toMatch(/first repeat run, or a search's first trial, finishes/);
    expect(screen.getByText(/Experiment base · accepted/)).toBeVisible();
    // A readable moment, not the ISO text (#96).
    expect(screen.queryByText(/accepted 2026-/)).toBeNull();
    act(() => {
      socket.emit({ type: "metrics", scenario: "default", values: { x: 1 } });
      socket.emit("not json");
      socket.emitRaw(new ArrayBuffer(1));
      socket.emit({ type: "progress", fraction: 1, message: "" });
      socket.emit({ type: "state", state: "done" });
      socket.serverClose(1000, "");
    });
    expect(screen.getByRole("status")).toHaveTextContent("Done");
    expect(screen.queryByText(LOST_CONTACT)).toBeNull();
    expect(screen.queryByRole("button", { name: "Cancel run" })).toBeNull();
  });

  it("shows the run its address names, and opens its results once done", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({ run_id: OLD, created: OLD_AT }),
    ]);
    const { go, user } = monitor(fake, RID);
    const socket = await runSocket(fake);
    act(() => {
      socket.emit({ type: "state", state: "done" });
      socket.emit({ type: "progress", fraction: 1, message: "" });
    });
    await user.click(screen.getByRole("button", { name: "See the results" }));
    expect(go).toHaveBeenCalledWith({ screen: "results", projectId: "p1", runId: RID });
    await user.click(screen.getByRole("button", { name: `Watch the run of ${whenText(OLD_AT)}` }));
    expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: "p1", runId: OLD });
    await user.click(
      screen.getByRole("button", { name: `Results of the run of ${whenText(OLD_AT)}` }),
    );
    expect(go).toHaveBeenCalledWith({ screen: "results", projectId: "p1", runId: OLD });
  });

  it("says when there is no run yet, and when the project is still opening", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", []);
    const { go, user, view } = monitor(fake);
    expect(await screen.findByText(/No run of this project yet/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Model" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: "p1" });
    view.unmount();
    render(<RunMonitor client={fake.client()} project={null} runId={undefined} onGo={go} />);
    expect(screen.getByText("Opening the project…")).toBeVisible();
  });

  it("shows a list the service refused", async () => {
    const fake = new FakeService().answer(
      "GET /v1/projects/p1/runs",
      { error: { code: "E186", message: "The project cannot be used." }, issues: [] },
      400,
    );
    monitor(fake);
    expect(await screen.findByText("The project cannot be used.")).toBeVisible();
  });
});

describe("following the run", () => {
  it("reads the list again at each run event, keeping only the latest answer", async () => {
    let answers = 0;
    const fake = new FakeService().on("GET /v1/projects/p1/runs", () => {
      answers += 1;
      return {
        status: 200,
        body:
          answers === 1
            ? [aRun({ state: "running" })]
            : [
                aRun({
                  state: "failed",
                  error: {
                    code: "E190",
                    severity: "error",
                    component: null,
                    path: "",
                    message: "The engine simpy failed.",
                    hint: null,
                  },
                }),
              ],
      };
    });
    monitor(fake);
    const socket = await runSocket(fake);
    act(() => {
      socket.emit({ type: "state", state: "failed" });
      projectSocket(fake).emit({ type: "model", revision: 1, client: null });
      projectSocket(fake).emit({ type: "run", run_id: RID, state: "failed" });
    });
    expect(await screen.findByText("The engine simpy failed.")).toBeVisible();
    expect(answers).toBe(2);
    expect(within(screen.getByRole("table")).getByText("Failed")).toBeVisible();
  });

  it("says that the disk is full, and what to do, for a run it stopped (issue 812)", async () => {
    const error = {
      code: "E560",
      severity: "error" as const,
      component: null,
      path: "",
      message: "A disk that the run writes to is full, so the run stopped.",
      hint: "Free some space on the disk that holds the project, and on the one that holds temporary files when that is another, then run again.",
    };
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      aRun({ state: "failed", error }),
    ]);
    monitor(fake);
    const socket = await runSocket(fake);
    act(() => socket.emit({ type: "state", state: "failed" }));
    expect(await screen.findByText(error.message)).toBeVisible();
    expect(screen.getByText(error.hint)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Cancel run" })).toBeNull();
  });

  it("shows the newest list of runs, whichever is answered last (issue 589)", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [aRun({ state: "running" })]);
    const client = fake.client();
    vi.spyOn(fake, "client").mockReturnValue(client);
    monitor(fake);
    const table = await screen.findByRole("table");
    type Listed = Awaited<ReturnType<typeof client.listRuns>>;
    const waiting: ((listed: Listed) => void)[] = [];
    vi.spyOn(client, "listRuns").mockImplementation(
      () => new Promise((resolve) => waiting.push(resolve)),
    );
    const answer = (state: "running" | "done") =>
      ({ kind: "ok", data: [aRun({ state })] }) as Listed;
    act(() => projectSocket(fake).emit({ type: "run", run_id: RID, state: "running" }));
    act(() => projectSocket(fake).emit({ type: "run", run_id: RID, state: "done" }));
    const first = waiting.shift();
    // The later ones first, then the one asked for before the run ended.
    await act(async () => {
      for (const go of waiting.splice(0)) go(answer("done"));
    });
    await act(async () => first?.(answer("running")));
    await act(async () => {
      for (const go of waiting.splice(0)) go(answer("done"));
    });
    expect(within(table).getByText("Done")).toBeVisible();
    expect(within(table).queryByText("Running")).toBeNull();
  });

  it("says contact was lost when the stream closes early, and connects again", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [aRun({ state: "running" })]);
    const { user } = monitor(fake);
    const first = await runSocket(fake);
    act(() => {
      first.emit({ type: "state", state: "running" });
      first.serverClose(1006, "");
    });
    expect(screen.getByText(LOST_CONTACT)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Connect again" }));
    expect(first.closedWith).toBe(1000);
    await waitFor(() =>
      expect(
        fake.sockets.filter((socket) => socket.url.endsWith(`/v1/runs/${RID}/events`)),
      ).toHaveLength(2),
    );
    expect(screen.queryByText(LOST_CONTACT)).toBeNull();
  });

  it("shows the service's words for a run it does not know", async () => {
    const fake = new FakeService()
      .answer("GET /v1/projects/p1/runs", [])
      .answer(
        `GET /v1/runs/${RID}`,
        { error: { code: "E185", message: `There is no run '${RID}'.` }, issues: [] },
        404,
      );
    monitor(fake, RID);
    const socket = await runSocket(fake);
    act(() => socket.serverClose(1008, "E185"));
    expect(await screen.findByText(`There is no run '${RID}'.`)).toBeVisible();
  });

  it("ignores what arrives after the view of a run is gone", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [aRun({ state: "running" })]);
    const { view } = monitor(fake);
    const socket = await runSocket(fake);
    view.unmount();
    expect(socket.closedWith).toBe(1000);
    expect(projectSocket(fake).closedWith).toBe(1000);
    act(() => {
      socket.emit({ type: "state", state: "done" });
      socket.serverClose(1008, "E185");
    });
    expect(fake.requested("GET", `/v1/runs/${RID}`)).toHaveLength(0);
  });
});

describe("a stopped run that kept its finished repeat runs (issue 813)", () => {
  it.each(["cancelled", "failed"] as const)("offers the results of a %s run", async (state) => {
    const kept = aRun({ state, partial: { finished: 12, planned: 30 } });
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [
      kept,
      aRun({ run_id: NEXT, created: NEXT_AT, state }),
    ]);
    const { go, user } = monitor(fake, RID);
    const socket = await runSocket(fake);
    act(() => socket.emit({ type: "state", state }));
    expect(
      screen.getByText(/The key numbers of the 12 of 30 repeat runs that had finished/),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: `Results of the run of ${whenText(NEXT_AT)}` }),
    ).toBeNull();
    expect(
      screen.getByRole("button", { name: `Results of the run of ${whenText(kept.created)}` }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "See the results" }));
    expect(go).toHaveBeenCalledWith({ screen: "results", projectId: "p1", runId: RID });
  });
});

describe("cancel", () => {
  const plan = { experiment_id: null, engine: { name: "highs", version: null } };
  const dynamics = { engine: { name: "pysd", version: null } };
  it.each([
    ["process", "done", {}, "The key numbers are on Results."],
    ["process", "cancelled", {}, "The run was cancelled before its end, so it has no key numbers."],
    ["process", "failed", {}, "The run failed before its end, so it has no key numbers."],
    ["plan", "done", plan, "The key numbers are on Results."],
    ["plan", "failed", plan, "The run failed before its end, so it has no key numbers."],
    ["system dynamics", "done", dynamics, "The key numbers are on Results."],
  ])("promises only what a %s run that is %s has (issue 754)", async (_, state, kind, words) => {
    const run = aRun({ state: "running", ...kind });
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [run]);
    monitor(fake, RID);
    const socket = await runSocket(fake);
    act(() => socket.emit({ type: "state", state: "running" }));
    expect(screen.getByText(/on Results once the run is done/)).toBeVisible();
    act(() => socket.emit({ type: "state", state }));
    expect(screen.getByText(words)).toBeVisible();
    expect(screen.queryByText(/once the run is done|when the run is done/)).toBeNull();
    // A plan and a run without chance have neither.
    expect(screen.queryByText(/averages|likely range/)).toBeNull();
  });

  it("cancels the run shown, one cancel at a time, and shows a refusal", async () => {
    const fake = new FakeService()
      .answer("GET /v1/projects/p1/runs", [
        aRun({ state: "running" }),
        aRun({ run_id: NEXT, created: NEXT_AT, state: "queued" }),
      ])
      .answer(`POST /v1/runs/${NEXT}/cancel`, aRun({ run_id: NEXT, state: "cancelled" }))
      .answer(
        `POST /v1/runs/${RID}/cancel`,
        {
          error: {
            code: "E188",
            message: `The run '${RID}' has ended, so it cannot be cancelled.`,
          },
          issues: [],
        },
        409,
      );
    const { user } = monitor(fake, RID);
    const socket = await runSocket(fake);
    act(() => socket.emit({ type: "state", state: "running" }));
    const release = fake.holdWrites();
    const cancel = screen.getByRole("button", { name: "Cancel run" });
    await user.click(cancel);
    await waitFor(() => expect(fake.held).toBe(1));
    expect(cancel).toHaveAttribute("aria-disabled", "true");
    expect(
      screen.getByRole("button", { name: `Cancel the run of ${whenText(NEXT_AT)}` }),
    ).toHaveAttribute("aria-disabled", "true");
    await user.click(
      screen.getByRole("button", { name: `Cancel the run of ${whenText(NEXT_AT)}` }),
    );
    expect(screen.getByText(CANCEL_WAIT)).toBeVisible();
    release();
    expect(
      await screen.findByText(`The run '${RID}' has ended, so it cannot be cancelled.`),
    ).toBeVisible();
    expect(fake.requested("POST", `/v1/runs/${NEXT}/cancel`)).toHaveLength(0);
    await user.click(
      screen.getByRole("button", { name: `Cancel the run of ${whenText(NEXT_AT)}` }),
    );
    await waitFor(() => expect(fake.requested("POST", `/v1/runs/${NEXT}/cancel`)).toHaveLength(1));
    await waitFor(() =>
      expect(
        screen.queryByText(`The run '${RID}' has ended, so it cannot be cancelled.`),
      ).toBeNull(),
    );
    expect(screen.queryByText(CANCEL_WAIT)).toBeNull();
  });
});
