/**
 * A model file broken by hand makes no other screen fail either (issue 758; the Canvas and the
 * Table and Diagram views of a plan are in `canvas/brokenFiles.test.tsx`).
 *
 * Each case is a file of `test/brokenModels.ts`: Data, Experiment and Results are opened on it,
 * and it is written by another program while the good one is open. Each time the screen does
 * what reads the model most: Data fits a column, for "Use for", Experiment shows each
 * experiment in turn, and Results puts a trial's settings into the model. The Run monitor reads no model, which is held here too.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ApiClient } from "../api/client";
import type { DataFile, FitBody, Model, Project } from "../api/types";
import { DataScreen } from "../data/DataScreen";
import { ExperimentScreen } from "../experiment/ExperimentScreen";
import { RunMonitor } from "../monitor/RunMonitor";
import { whenText } from "../results/display";
import { ResultsScreen } from "../results/ResultsScreen";
import { SettingsProvider } from "../settings/SettingsContext";
import { ALL, broken, cases, DRAWN, E100, MODELS, plant } from "../test/brokenModels";
import { ModelService, PID } from "../test/fakeModel";
import { FakeService, SETTINGS } from "../test/fakes";
import { testActions } from "../test/projects";
import { aRun, RID, searchSummary } from "../test/runs";
import { ScreenBoundary } from "./ErrorBoundary";

vi.mock("../charts/Chart", () => ({ Chart: () => null }));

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
const FILE: DataFile = {
  name: "times.csv",
  format: "csv",
  sheet: null,
  encoding: "utf-8",
  delimiter: ",",
  size: 40,
  sha256: "a".repeat(64),
  imported: "2026-11-08T10:00:00.000Z",
  rows: 3,
  columns: [{ name: "minutes", type: "number", unit: "min", largest: 3 }],
};
const FIT: FitBody = {
  file: "times.csv",
  column: "minutes",
  unit: "min",
  values: 3,
  score: "ks",
  candidates: [{ distribution: { dist: "exponential", mean: "2.0 min" }, score: 0.12 }],
  histogram: { edges: [1, 2, 3], counts: [2, 1] },
};

interface ScreenProps {
  client: ApiClient;
  project: Project;
  toolbar: HTMLElement;
  onGo: () => void;
}

/** A screen, how it is known to be drawn, and what it does that reads the model most. */
interface Tried {
  draw: (props: ScreenProps) => React.ReactNode;
  drawn: () => void;
  use: () => Promise<void> | void;
}

const button = (name: string) =>
  [...document.querySelectorAll("button")].find((item) => item.textContent?.trim() === name);

const SCREENS: Readonly<Record<string, Tried>> = {
  Data: {
    draw: (props) => <DataScreen {...props} />,
    drawn: () => void screen.getByText("times.csv", { selector: "h2" }),
    use: async () => {
      // A plan holds no distribution, so its Data screen offers no fit (issue 822).
      if (screen.queryByText(/paste them into the plan/) !== null) return;
      fireEvent.click(button("Fit a distribution") as HTMLElement);
      await waitFor(() => {
        if (said() === null) screen.getByText("Block setting");
      });
    },
  },
  Experiment: {
    draw: (props) => <ExperimentScreen {...props} />,
    drawn: () => void screen.getByText(/^(Study|Experiments)$/, { selector: "h2" }),
    use: () => {
      for (const item of document.querySelectorAll(".experiment-list li button")) {
        fireEvent.click(item);
      }
    },
  },
  Results: {
    draw: (props) => <ResultsScreen {...props} projects={testActions(props.client)} runId={RID} />,
    drawn: () => expect(button("Use trial 1")).not.toHaveAttribute("aria-disabled"),
    use: async () => {
      fireEvent.click(button("Use trial 1") as HTMLElement);
      await waitFor(() => {
        // A model without the parameter tried refuses it, in the service's words.
        if (said() !== null || document.querySelector(".problem") !== null) return;
        screen.getByText(/^Trial 1's settings are in the model/);
      });
    },
  },
};

/** What the screen says when it has failed, or `null`. */
function said(): string | null {
  return document.querySelector(".screen-failed")?.textContent ?? null;
}

function open(tried: Tried, model: Model) {
  const fake = new FakeService()
    .answer(`GET /v1/projects/${PID}/data`, [FILE])
    .answer(`POST /v1/projects/${PID}/data/times.csv/fit`, FIT)
    .answer(`GET /v1/projects/${PID}/runs`, [aRun({ project_id: PID })])
    .answer(`GET /v1/runs/${RID}`, aRun({ project_id: PID }))
    .answer(`GET /v1/runs/${RID}/summary`, { summary: searchSummary(), findings: [], issues: [] });
  const service = new ModelService(fake, { model, revision: 1, validate: () => [E100] });
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  const props = { client, project: PROJECT, toolbar, onGo: () => {} };
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <ScreenBoundary name="Screen" screenKey="screen" attempt={0} onReload={() => {}}>
        {tried.draw(props)}
      </ScreenBoundary>
    </SettingsProvider>,
  );
  const write = async (next: Model) => {
    service.model = structuredClone(next);
    service.revision += 1;
    act(() => {
      for (const socket of fake.sockets) {
        socket.emit({ type: "model", revision: service.revision, client: "script" });
      }
    });
    await waitFor(() => {
      if (said() === null && toolbar.childElementCount > 0) {
        expect(toolbar.querySelector(`[title="Revision ${service.revision}"]`)).not.toBeNull();
      }
    });
  };
  return { fake, write };
}

/** Waits until the screen is drawn, then uses it; what it says when it has failed. */
async function failure(tried: Tried): Promise<string | null> {
  await waitFor(() => {
    if (said() === null) tried.drawn();
  });
  if (said() === null) await tried.use();
  return said();
}

afterEach(() => vi.restoreAllMocks());

describe("a model file broken by hand", () => {
  for (const [name, tried] of Object.entries(SCREENS)) {
    it.each(MODELS)(
      `opens ${name}: %s`,
      async (_model, good) => {
        vi.spyOn(console, "error").mockImplementation(() => {}); // React's own report of a failure
        const failed: string[] = [];
        for (const { name: broke, file } of cases(good, DRAWN)) {
          open(tried, file);
          const opened = await failure(tried);
          if (opened !== null) failed.push(`${broke}, opened: ${opened}`);
          cleanup();
          const { write } = open(tried, good);
          await failure(tried);
          await write(file);
          const written = await failure(tried);
          if (written !== null) failed.push(`${broke}, written: ${written}`);
          cleanup();
        }
        expect(failed).toEqual([]);
      },
      ALL ? 10_800_000 : 60_000,
    );
  }

  it.each([
    [["experiments"], [null]],
    [["experiments"], "x.y"],
    [["experiments", 0], { id: 7 }],
    [
      ["experiments", 0, "scenarios"],
      [null, { id: "more", set: [1] }],
    ],
    [["experiments", 0, "search"], null],
    [["experiments", 0, "search"], { variables: ["tills", 1] }],
    [["parameters"], null],
    [["parameters", "tills"], null],
    [["objectives"], [null]],
    [["constraints", 0], "text"],
  ])("opens Experiment with %j set to %j", async (place, value) => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const good = plant();
    const [first] = good.experiments ?? [];
    if (first !== undefined) (first as { search?: unknown }).search = { objective: "speed" };
    open(SCREENS.Experiment as Tried, broken(good, place, value));
    expect(await failure(SCREENS.Experiment as Tried)).toBeNull();
  });

  it("reads no model on the Run monitor", async () => {
    const { fake } = open(
      { draw: (props) => <RunMonitor {...props} runId={RID} />, drawn: () => {}, use: () => {} },
      plant(),
    );
    await screen.findByText(`Run ${RID}`);
    await screen.findByRole("rowheader", { name: whenText(aRun().created) });
    expect(fake.requested("GET", `/v1/projects/${PID}/model`)).toEqual([]);
  });
});
