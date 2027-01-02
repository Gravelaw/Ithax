/**
 * The Results screen (spec 3 "Screens" 6 and "Run monitor, Results and Settings"; spec 4
 * "Findings in plain language") against a fake service.
 */

import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Finding, Model, Project, Summary } from "../api/types";
import { CanvasSession } from "../canvas/session";
import type { Draw } from "../charts/theme";
import { SettingsProvider } from "../settings/SettingsContext";
import { fetchFont } from "../test/faces";
import { coffeeShop, ModelService } from "../test/fakeModel";
import { errorBody, FakeService, SETTINGS } from "../test/fakes";
import { testActions } from "../test/projects";
import { readPdf } from "../test/readPdf";
import routingSummary from "../test/routing-summary.json";
import {
  aRun,
  frontSummary,
  LINE_FINDINGS,
  lineSummary,
  networkSummary,
  optionsSummary,
  PLAN_FINDINGS,
  paretoSummary,
  planSummary,
  RID,
  SEARCH_FINDINGS,
  STEP_WARNING,
  searchSummary,
} from "../test/runs";
import { AT_BEST, planHeading } from "./Plan";
import { neededText } from "./RepeatRuns";
import { EXPORT_WAIT, FEEDBACK_URL, ResultsScreen } from "./ResultsScreen";
import { fileName } from "./save";
import { linePoints } from "./states";
import { NO_WARRANTY } from "./summary";
import { runsNeeded } from "./WatchOut";

vi.mock("../charts/Chart", async () => {
  const { chartTheme } = await import("../charts/theme");
  const { LOOK } = await import("../test/look");
  return {
    Chart: ({ label, draw }: { label: string; draw: Draw }) => {
      const { series } = draw(chartTheme(LOOK)) as { series: { name?: string }[] };
      const names = series.flatMap(({ name }) => (name === undefined ? [] : [name]));
      return <div role="img" aria-label={label} data-series={names.join(",")} />;
    },
  };
});

// jsdom draws on no canvas; `e2e/results.spec.ts` holds the charts to their pictures.
vi.mock("../charts/picture", () => ({
  pictureOf: () => ({ pixels: new Uint8Array(6), columns: 2, lines: 1 }),
}));

const saved: { blob: Blob; name: string }[] = [];
vi.mock("./save", async (original) => ({
  ...(await original<typeof import("./save")>()),
  saveFile: (blob: Blob, name: string) => {
    saved.push({ blob, name });
  },
}));

const PROJECT: Project = {
  id: "p1",
  name: "Line / 2",
  created: "2026-11-08T10:00:00Z",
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

const PEOPLE = { id: "people", type: "population" };

/** What ends every chart's name. */
const AS_TABLE = ". Show as table gives the numbers.";

const REPLICATIONS = [
  {
    scenario: "default",
    replication: 0,
    metric: "weld.wait.mean",
    value: 912.4123456789011,
    unit: "s",
  },
  { scenario: "default", replication: 1, metric: "weld.wait.mean", value: null, unit: "s" },
];
const TIMESERIES = [
  {
    scenario: "default",
    replication: 0,
    metric: "weld.queue_length",
    time_s: 0,
    value: 1,
    unit: "1",
  },
  {
    scenario: "default",
    replication: 0,
    metric: "weld.utilization",
    time_s: 0,
    value: 0.5,
    unit: "1",
  },
];

function service(summary = lineSummary(), findings = LINE_FINDINGS) {
  const fake = new FakeService()
    .answer(`GET /v1/runs/${RID}`, aRun())
    .answer(`GET /v1/runs/${RID}/summary`, { summary, findings, issues: [] })
    .answer(`GET /v1/runs/${RID}/tables/replications`, REPLICATIONS)
    .on(`GET /v1/runs/${RID}/tables/timeseries`, (_, url) => ({
      status: 200,
      body: TIMESERIES.filter(
        (row) => row.metric === (url.searchParams.get("metric") ?? row.metric),
      ),
    }));
  return fake;
}

/** Shows the screen at `runId`; `null` for an address that names no run. */
function show(fake: FakeService, runId: string | null = RID) {
  const go = vi.fn();
  const client = fake.client();
  const view = render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <ResultsScreen
        client={client}
        projects={testActions(client)}
        project={PROJECT}
        runId={runId ?? undefined}
        onGo={go}
      />
    </SettingsProvider>,
  );
  return { go, user: userEvent.setup(), view };
}

beforeEach(() => {
  saved.length = 0;
});
afterEach(() => {
  vi.useRealTimers();
});

describe("a run's results", () => {
  it("shows the headline, then the findings, before the charts, key numbers and tables", async () => {
    const { user } = show(service());
    const card = await screen.findByText(LINE_FINDINGS[0]?.text ?? "", {
      selector: ".headline-card",
    });
    const findings = screen.getByRole("heading", { name: "Findings" });
    const firstChart = screen.getAllByRole("img")[0];
    const keyNumbers = screen.getByRole("heading", { name: "Key numbers" });
    const tables = screen.getByRole("heading", { name: "Repeat runs" });
    const caveats = screen.getByRole("heading", { name: "What to watch out for" });
    const order = [card, caveats, findings, firstChart, keyNumbers, tables];
    for (let index = 1; index < order.length; index += 1) {
      const earlier = order[index - 1] as Node;
      expect(
        earlier.compareDocumentPosition(order[index] as Node) & Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    }
    // The headline is not said again under Findings (issue 595).
    expect(screen.queryByRole("list", { name: "Findings" })).toBeNull();
    expect(screen.getByText("None besides the answer above.")).toBeVisible();
    const list = screen.getByRole("list", { name: "What to watch out for" });
    const [caveat, ...others] = within(list).getAllByRole("listitem");
    expect(others).toEqual([]);
    expect(caveat).toHaveTextContent(`Not enough runs${LINE_FINDINGS[1]?.text}`);
    expect(caveat).toHaveClass("finding-warning");
    const row = screen.getByRole("rowheader", { name: "weld: average wait" }).closest("tr");
    expect(row).toHaveTextContent("15.7 min ± 2.09 min");
    expect(
      screen.getByRole("rowheader", { name: "weld: busy share" }).closest("tr"),
    ).toHaveTextContent("90.1% ± 1.1%");
    expect(
      screen
        .getByRole("rowheader", { name: "whole model: average items in the system" })
        .closest("tr"),
    ).toHaveTextContent(/12.4$/);
    expect(screen.getByRole("img", { name: /^Busy share by component/ })).toHaveAttribute(
      "data-series",
      "Busy share by component, with the likely range",
    );
    expect(
      await screen.findByRole("img", { name: /^Over time: weld: queue length/ }),
    ).toBeInTheDocument();
    // Each value in display units, as the key numbers show it, not 17 digits and "s" (#96).
    expect(screen.queryByRole("region", { name: "Every repeat run's values" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show all 2 values" }));
    const repeats = screen.getByRole("region", { name: "Every repeat run's values" });
    expect(repeats).toHaveTextContent("15.2 min");
    expect(repeats).not.toHaveTextContent("912.41");
    expect(within(repeats).queryByRole("columnheader", { name: "unit" })).toBeNull();
  });

  it("shows the run's warnings before the headline (issue 1017)", async () => {
    show(service({ ...lineSummary(), warnings: [{ ...STEP_WARNING, code: "W206" }] }));
    const warnings = await screen.findByRole("region", { name: "Warnings of this run" });
    expect(warnings).toHaveTextContent("The results depend on the step");
    expect(warnings).toHaveTextContent("Divide the experiment's 'time_step' by 40.");
    const [card] = screen.getAllByText(LINE_FINDINGS[0]?.text ?? "");
    expect(warnings.compareDocumentPosition(card as Node)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("carries every footer item and the feedback link, which only opens the browser", async () => {
    const { view } = show(service());
    await screen.findByRole("heading", { name: "Findings" });
    const footer = view.container.querySelector(".results-footer");
    for (const item of [
      "Model: Three-machine line",
      `Run: ${RID}`,
      "Fidelity: Standard: 30 replications of 100 h, 95% confidence",
      "Replications: 30 · Confidence: 95%",
      "Engine: simpy 4.1.2",
      NO_WARRANTY,
    ]) {
      expect(footer).toHaveTextContent(item);
    }
    const link = screen.getByRole("link", { name: "Tell us what you built (opens your browser)" });
    expect(link).toHaveAttribute("href", FEEDBACK_URL);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("says when nothing fired, and shows the thresholds' W220 issues", async () => {
    const fake = service(lineSummary(), []).answer(`GET /v1/runs/${RID}/summary`, {
      summary: lineSummary(),
      findings: [],
      issues: [
        {
          code: "W220",
          severity: "warning",
          component: null,
          path: "/finding_thresholds/bottleneck_utilization",
          message: "The threshold 'bottleneck_utilization' in settings.json is 2.",
          hint: null,
        },
      ],
    });
    show(fake);
    expect(
      await screen.findByText("This run measured nothing that has a value.", {
        selector: ".headline-card",
      }),
    ).toBeVisible();
    expect(
      screen.getByText("The threshold 'bottleneck_utilization' in settings.json is 2."),
    ).toBeVisible();
  });

  it("heads a comparison with its change and cause, and names each finding's option (#94)", async () => {
    show(service(optionsSummary(), LINE_FINDINGS));
    expect(
      await screen.findByText(/^Option faster cuts the average wait at weld from 15.7 min/, {
        selector: ".headline-card",
      }),
    ).toBeVisible();
    const list = screen.getByRole("list", { name: "What to watch out for" });
    expect(within(list).getAllByText("Option default")).toHaveLength(1);
    // The headline ends with the bottleneck's finding, which is not said again (issue 595).
    expect(screen.getByText("None besides the answer above.")).toBeVisible();
  });

  describe("a search that ended at the end of its range (issue 1134)", () => {
    const text =
      "The best setting tried, tills = 5, is no answer: till cannot keep up and its queue keeps growing.";
    const ended = (scenario = "default", next = 10): Finding => ({
      ...(LINE_FINDINGS[0] as Finding),
      ...{ rule: "optimization_result", severity: "warning", component: null, scenario, text },
      evidence: {
        at_end: [{ parameter: "tills", end: "max", min: 1, max: 5, next }],
        cannot_keep_up: ["till"],
      },
    });
    const time = (max: string) => ({ type: "quantity", value: "1 h", min: "30 min", max });
    const searching = (tills: Record<string, unknown> = {}) => {
      const model = coffeeShop();
      model.parameters = { tills: { type: "integer", value: 1, min: 1, max: 5, ...tills } };
      const search = { objective: "wait", budget: 10 };
      model.experiments = [{ id: "base", length: "8 h", replications: 30, search }];
      return model;
    };
    const button = (words: string) =>
      screen.findByRole("button", { name: `Run again and allow ${words}` });

    it("says that it found no answer, and widens the range and runs again", async () => {
      const fake = service(optionsSummary(), [ended("default", 12), ended("faster")]);
      const runId = "20261108T110000-BBBBBB";
      fake.answer("POST /v1/projects/p1/runs", { run_id: runId }, 202);
      const model = new ModelService(fake, { model: searching(), revision: 3 });
      const { go, user } = show(fake);
      const widen = await button("tills up to 12");
      const named = `In option default: ${text} In option faster: ${text}`;
      expect(screen.getByText(named, { selector: ".headline-card" })).toBeVisible();
      await waitFor(() => expect(widen).not.toHaveAttribute("aria-disabled"));
      await user.click(widen);
      await waitFor(() =>
        expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: "p1", runId }),
      );
      expect(model.model.parameters?.tills).toEqual({ type: "integer", value: 1, min: 1, max: 12 });
    });

    it("widens the range of the option that has no answer", async () => {
      const fine = ended("default", 40);
      const { cannot_keep_up: _, ...evidence } = fine.evidence;
      const fake = service(optionsSummary(), [{ ...fine, evidence }, ended("faster", 12)]);
      new ModelService(fake, { model: searching(), revision: 3 });
      show(fake);
      expect(await button("tills up to 12")).toBeVisible();
    });

    it("never narrows a range that was widened since", async () => {
      const fake = service(lineSummary(), [ended()]);
      new ModelService(fake, { model: searching({ max: 40 }), revision: 3 });
      show(fake);
      expect(await button("tills up to 40")).toBeVisible();
    });

    it("never narrows a range of times that was widened since", async () => {
      const fake = service(lineSummary(), [ended("default", 7200)]);
      new ModelService(fake, { model: searching(time("4 h")), revision: 3 });
      show(fake);
      expect(await button("tills up to 4 h")).toBeVisible();
    });

    it("offers nothing where the model has no such parameter or searches no more", async () => {
      for (const change of [{ parameters: {} }, { experiments: [{ id: "base", length: "8 h" }] }]) {
        const fake = service(lineSummary(), [ended()]);
        new ModelService(fake, { model: { ...searching(), ...change }, revision: 3 });
        const { view } = show(fake);
        await screen.findByText(text, { selector: ".headline-card" });
        await waitFor(() => expect(fake.requested("GET", "/v1/projects/p1/model")).not.toEqual([]));
        expect(screen.queryByRole("button", { name: /^Run again and allow/ })).toBeNull();
        view.unmount();
      }
    });
  });

  describe("a run that another build made (issue 1137)", () => {
    const older = { product_version: "0.2.0a2", code_sha256: null, this_build: false };
    const old = (summary: Summary, run: Parameters<typeof aRun>[0] = {}) =>
      service(summary, [])
        .answer(`GET /v1/runs/${RID}`, aRun(run))
        .answer(`GET /v1/runs/${RID}/summary`, {
          summary,
          findings: [],
          issues: [],
          made_by: older,
        })
        .answer("POST /v1/projects/p1/runs", { run_id: "next" }, 202);

    it.each([
      ["its experiment", "base", { experiment_id: "base" }],
      ["a plan's model", null, {}],
    ])("says so and runs %s again without a change", async (_, experiment_id, sent) => {
      const fake = old(experiment_id === null ? planSummary() : lineSummary(), { experiment_id });
      new ModelService(fake, { model: coffeeShop(), revision: 3 });
      const { go, user } = show(fake);
      expect(await screen.findByText(/Another build of Ithax \(0\.2\.0a2\) made/)).toBeVisible();
      const button = await screen.findByRole("button", { name: "Run it again" });
      await waitFor(() => expect(button).not.toHaveAttribute("aria-disabled"));
      await user.click(button);
      await waitFor(() =>
        expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: "p1", runId: "next" }),
      );
      expect(fake.requested("POST", "/v1/projects/p1/runs")[0]?.body).toEqual(sent);
      expect(fake.requested("POST", "/v1/projects/p1/model/edits")).toEqual([]);
    });

    it("offers a member of a chain the whole chain, whose model the project holds", async () => {
      const fake = old(lineSummary(), { experiment_id: "base" });
      const chain = Object.assign(coffeeShop(), { domain: "chain", experiments: [] });
      new ModelService(fake, { model: chain, revision: 3 });
      const { user } = show(fake);
      const button = await screen.findByRole("button", { name: "Run the whole chain again" });
      await waitFor(() => expect(button).not.toHaveAttribute("aria-disabled"));
      await user.click(button);
      await waitFor(() =>
        expect(fake.requested("POST", "/v1/projects/p1/runs")[0]?.body).toEqual({}),
      );
    });
  });

  describe("Run again with the repeat runs a run needs (issue 595)", () => {
    const [bottleneck, uncertain] = LINE_FINDINGS as [Finding, Finding];
    const asks = (count: number, scenario = "default"): Finding => {
      return { ...uncertain, scenario, evidence: { n_required: count } };
    };
    const line = (replications = 30) => {
      const model = coffeeShop();
      model.experiments = [{ id: "base", length: "8 h", replications }];
      return model;
    };
    const again = (count: number) =>
      screen.findByRole("button", { name: `Run again with ${count} repeat runs` });
    const free = (button: HTMLElement) =>
      waitFor(() => expect(button).not.toHaveAttribute("aria-disabled"));

    it("sets the experiment's repeat runs, then starts the run and opens it", async () => {
      const fake = service(lineSummary(), [bottleneck, asks(60), asks(75, "faster")]);
      fake.answer("POST /v1/projects/p1/runs", { run_id: "20261108T110000-BBBBBB" }, 202);
      const model = new ModelService(fake, { model: line(), revision: 3 });
      const { go, user } = show(fake);
      const button = await again(75);
      await free(button);
      await user.click(button);
      const runId = "20261108T110000-BBBBBB";
      await waitFor(() =>
        expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: "p1", runId }),
      );
      expect(model.model.experiments?.[0]).toMatchObject({ replications: 75 });
      expect(fake.requested("POST", "/v1/projects/p1/runs").at(-1)?.body).toMatchObject({
        experiment_id: "base",
      });
    });

    it("writes nothing where the model asks for them already, and says a refusal", async () => {
      const fake = service(lineSummary(), [asks(60)]);
      const refused = errorBody("E173", "The run was refused.");
      fake.on("POST /v1/projects/p1/runs", () => ({ status: 422, body: refused }));
      new ModelService(fake, { model: line(60), revision: 3 });
      const { go, user } = show(fake);
      const button = await again(60);
      await free(button);
      await user.click(button);
      expect(await screen.findByText(/cannot run at the chosen fidelity/)).toBeVisible();
      expect(fake.requested("POST", "/v1/projects/p1/model/edits")).toEqual([]);
      expect(go).not.toHaveBeenCalled();
    });

    it("never asks for fewer than the model does now, and starts one run at a double press", async () => {
      const fake = service(lineSummary(), [asks(60)]);
      fake.answer("POST /v1/projects/p1/runs", { run_id: "20261108T110000-BBBBBB" }, 202);
      new ModelService(fake, { model: line(200), revision: 3 });
      const { go } = show(fake);
      const button = await again(200);
      await free(button);
      act(() => {
        button.click();
        button.click();
      });
      await waitFor(() => expect(go).toHaveBeenCalled());
      expect(fake.requested("POST", "/v1/projects/p1/model/edits")).toEqual([]);
      expect(fake.requested("POST", "/v1/projects/p1/runs")).toHaveLength(1);
    });

    it("says that the model was changed where the run then was not started", async () => {
      const fake = service(lineSummary(), [asks(60)]);
      new ModelService(fake, { model: line(), revision: 3 });
      const { user } = show(fake);
      const button = await again(60);
      await free(button);
      const untaken = vi.spyOn(CanvasSession.prototype, "startRun").mockResolvedValueOnce(null);
      await user.click(button);
      expect(
        await screen.findByText(
          "The model now asks for 60 repeat runs, but the run was not started. Press it again.",
        ),
      ).toBeVisible();
      untaken.mockRestore();
      vi.spyOn(CanvasSession.prototype, "write").mockResolvedValueOnce(null);
      const next = service(lineSummary(), [asks(60)]);
      new ModelService(next, { model: line(), revision: 3 });
      cleanup();
      show(next);
      const other = await again(60);
      await free(other);
      await user.click(other);
      expect(await screen.findByText("The run was not started. Press it again.")).toBeVisible();
      expect(next.requested("POST", "/v1/projects/p1/runs")).toEqual([]);
    });

    it("goes to the model where errors keep it from running", async () => {
      const fake = service(lineSummary(), [asks(60)]);
      const wrong = { code: "E170", severity: "error" as const, component: null };
      const validate = () => [{ ...wrong, path: "/run", message: "Wrong.", hint: null }];
      new ModelService(fake, { model: line(), revision: 3, validate });
      const { go, user } = show(fake);
      await user.click(await screen.findByRole("button", { name: "1 error. Fix it to run." }));
      expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: "p1" });
      await user.click(await again(60));
      expect(fake.requested("POST", "/v1/projects/p1/model/edits")).toEqual([]);
    });

    it.each([
      ["a chain", (model: Model) => Object.assign(model, { domain: "chain", experiments: [] })],
      ["a sketch", (model: Model) => Object.assign(model, { run: { fidelity: "sketch" } })],
      ["a search", (model: Model) => Object.assign(model.experiments?.[0] ?? {}, { search: {} })],
    ])("is not offered when the model is now %s", async (_, change) => {
      const fake = service(lineSummary(), [asks(60)]);
      const model = line();
      change(model);
      new ModelService(fake, { model, revision: 3 });
      show(fake);
      await screen.findByRole("heading", { name: "What to watch out for" });
      await waitFor(() => expect(fake.requested("GET", "/v1/projects/p1/model")).not.toEqual([]));
      await screen.findByRole("heading", { name: "Repeat runs" });
      expect(screen.queryByRole("button", { name: /^Run again/ })).toBeNull();
      expect(screen.queryByText(/is no longer in the model/)).toBeNull();
    });

    it("says that the experiment is gone", async () => {
      const fake = service(lineSummary(), [asks(60)]);
      const model = line();
      model.experiments = [];
      new ModelService(fake, { model, revision: 3 });
      show(fake);
      expect(await screen.findByText(/is no longer in the model/)).toBeVisible();
    });

    it("is not offered where more would not help", () => {
      const run = aRun();
      const summary = lineSummary();
      expect(runsNeeded(run, summary, [asks(60)])?.count).toBe(60);
      expect(runsNeeded(run, summary, [bottleneck])).toBeNull();
      expect(runsNeeded(run, { ...summary, fidelity: "sketch" }, [asks(60)])).toBeNull();
      expect(runsNeeded({ ...run, experiment_id: null }, summary, [asks(60)])).toBeNull();
      expect(runsNeeded(run, searchSummary(), [asks(60)])).toBeNull();
    });
  });

  it("names no option for a run of one (#94)", async () => {
    show(service());
    await screen.findByRole("heading", { name: "Findings" });
    expect(screen.queryByText("Option default")).toBeNull();
  });

  it("shows the bars and their table, the differences and the time series picked", async () => {
    const { user } = show(service(optionsSummary(), []));
    const wait = await screen.findByRole("rowheader", { name: "weld: average wait" });
    expect(wait.closest("tr")).toHaveTextContent(
      "15.7 min ± 2.09 min10.7 min ± 2.09 min-5 min ± 0.833 mintold apart",
    );
    expect(screen.queryByRole("combobox", { name: "Compare with" })).toBeNull();
    await user.click(
      screen.getByRole("button", { name: /^Show as table: Average wait by component/ }),
    );
    const table = screen.getByRole("table", { name: /^Average wait by component/ });
    expect(within(table).getAllByRole("row")).toHaveLength(5);
    expect(table).toHaveTextContent("weldfaster10.7 min± 2.09 min");
    await user.click(
      screen.getByRole("button", { name: /^Hide the table: Average wait by component/ }),
    );
    expect(screen.queryByRole("table", { name: /^Average wait by component/ })).toBeNull();
    await user.selectOptions(screen.getByRole("combobox", { name: "Value" }), "weld.utilization");
    expect(
      await screen.findByRole("img", { name: /^Over time: weld: busy share/ }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: /^Show as table: Over time: weld: busy share/ }),
    );
    expect(screen.getByRole("table", { name: /^Over time: weld: busy share/ })).toHaveTextContent(
      "050",
    );
  });

  it("compares three options with any of them, and folds what did not happen (issue 593)", async () => {
    const two = optionsSummary();
    const [pair] = two.differences as { metrics: Record<string, { mean: number }> }[];
    const scenarios = two.scenarios as Record<string, { metrics: Record<string, unknown> }>;
    const none = { mean: 0, half_width: 0, unit: "1", n: 30 };
    for (const { metrics } of Object.values(scenarios)) metrics["exit.discarded"] = none;
    const { user } = show(
      service(
        {
          ...two,
          scenarios: { ...scenarios, third: scenarios.default },
          differences: [
            pair,
            { ...pair, scenario: "third", against: "default" },
            { ...pair, scenario: "third", against: "faster" },
          ],
        },
        [],
      ),
    );
    const against = await screen.findByRole("combobox", { name: "Compare with" });
    const table = screen.getByRole("table", { name: /^The average of each measure/ });
    const heads = () =>
      within(table)
        .getAllByRole("columnheader")
        .slice(4)
        .map((head) => head.textContent);
    expect(heads()).toEqual(["Difference: faster from default", "Difference: third from default"]);
    await user.selectOptions(against, "faster");
    expect(heads()).toEqual(["Difference: default from faster", "Difference: third from faster"]);
    const wait = within(table).getByRole("rowheader", { name: "weld: average wait" });
    expect(wait.closest("tr")).toHaveTextContent("+5 min ± 0.833 mintold apart-5 min");
    const discarded = () => within(table).queryByRole("rowheader", { name: /discarded/ });
    expect(discarded()).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show all 7 measures" }));
    expect(discarded()).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Hide the measures where nothing happened" }),
    );
    expect(discarded()).toBeNull();
  });

  it("names the goal of a plan (issue 593)", async () => {
    const [finding] = PLAN_FINDINGS;
    const goal = "the most 45 chairs + 80 tables";
    show(service(planSummary(), [{ ...finding, evidence: { goal } } as Finding]));
    expect(await screen.findByText(/^The goal is/)).toHaveTextContent(
      "The goal is the most 45 chairs + 80 tables. This plan reaches 2,200. Status: optimal.",
    );
    cleanup();
    // With a trade-off it is one goal of several.
    show(service(frontSummary(), [{ ...finding, evidence: { goal } } as Finding]));
    expect(await screen.findByText(/^The main goal is the most 45 chairs/)).toBeVisible();
  });

  it("shows a search's trials, the best marked, before the key numbers", async () => {
    show(service(searchSummary(), SEARCH_FINDINGS));
    const table = await screen.findByRole("table", { name: "All trials, in the order tried" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((row) => row.textContent)).toEqual([
      "0 (starting values)14.5 min± 0.45 minYesYesUse trial 0",
      "1 (best)20.245 min± 0.0245 minYesYesUse trial 1",
      "230.025 min± 0.0025 minNoNoUse trial 2",
    ]);
    expect(rows[1]).toHaveAttribute("data-selected", "true");
    expect(screen.getByRole("img", { name: /^Every trial's till: average wait/ })).toHaveAttribute(
      "data-series",
      "Meets every limit,Breaks a limit,Best found",
    );
    expect(screen.getByText("The best is clearly better than the next best trial.")).toBeVisible();
    expect(
      table.compareDocumentPosition(screen.getByRole("heading", { name: "Key numbers" })) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("sorts and filters the trials, and Use puts a trial's settings into the model (issue 268)", async () => {
    const fake = service(searchSummary(), SEARCH_FINDINGS);
    const model = new ModelService(fake, { model: coffeeShop(), revision: 3 });
    show(fake);
    const table = await screen.findByRole("table", { name: "All trials, in the order tried" });
    const first = () => within(table).getAllByRole("row")[1]?.firstChild?.textContent;
    const user = userEvent.setup();
    // Sort: the average wait, least first, then most first.
    await user.click(within(table).getByRole("button", { name: "till: average wait" }));
    expect(first()).toBe("2");
    expect(within(table).getByRole("columnheader", { name: "till: average wait" })).toHaveAttribute(
      "aria-sort",
      "ascending",
    );
    await user.click(within(table).getByRole("button", { name: "till: average wait" }));
    expect(first()).toBe("0 (starting values)");
    // Filter: the rows whose shown text holds it.
    await user.type(screen.getByRole("searchbox", { name: "Filter trials" }), "best");
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    expect(
      screen.getByText("1 of 3 trials, sorted by till: average wait, most first"),
    ).toBeVisible();
    // Use: one batch of set_parameter edits, which the notice can undo.
    await waitFor(() =>
      expect(within(table).getByRole("button", { name: "Use trial 1" })).not.toHaveAttribute(
        "aria-disabled",
      ),
    );
    await user.click(within(table).getByRole("button", { name: "Use trial 1" }));
    await waitFor(() => expect(model.model.parameters?.tills?.value).toBe(2));
    expect(fake.requested("POST", "/v1/projects/p1/model/edits").at(-1)?.body).toMatchObject({
      edits: [{ edit: "set_parameter", id: "tills", value: 2 }],
    });
    const notice = await screen.findByText("Trial 1's settings are in the model: tills 2.");
    await user.click(
      within(notice.closest("p") as HTMLElement).getByRole("button", { name: "Undo" }),
    );
    await waitFor(() => expect(model.model.parameters?.tills?.value).toBe(1));
  });

  it("says a used trial's quantity in its unit and a whole number in full (review of PR 523)", async () => {
    const summary = searchSummary();
    const search = summary.search as { candidates: { set: Record<string, number> }[] };
    for (const candidate of search.candidates) candidate.set = { service: 90, batch: 12345 };
    const fake = service(summary, SEARCH_FINDINGS);
    const start = coffeeShop();
    start.parameters = {
      ...start.parameters,
      service: { value: "1 min", type: "quantity" },
      batch: { value: 1, type: "integer" },
    };
    const model = new ModelService(fake, { model: start, revision: 3 });
    show(fake);
    const table = await screen.findByRole("table", { name: "All trials, in the order tried" });
    const use = within(table).getByRole("button", { name: "Use trial 1" });
    await waitFor(() => expect(use).not.toHaveAttribute("aria-disabled"));
    await userEvent.setup().click(use);
    expect(
      await screen.findByText(
        "Trial 1's settings are in the model: service 1.5 min, batch 12,345.",
      ),
    ).toBeVisible();
    expect(model.model.parameters?.service?.value).toBe("90 s");
    expect(model.model.parameters?.batch?.value).toBe(12345);
  });

  it("offers Undo for a used trial only while it is the last change (review of PR 523)", async () => {
    const fake = service(searchSummary(), SEARCH_FINDINGS);
    const model = new ModelService(fake, { model: coffeeShop(), revision: 3 });
    show(fake);
    const table = await screen.findByRole("table", { name: "All trials, in the order tried" });
    const use = within(table).getByRole("button", { name: "Use trial 2" });
    await waitFor(() => expect(use).not.toHaveAttribute("aria-disabled"));
    await userEvent.setup().click(use);
    const notice = (await screen.findByText(/^Trial 2's settings are in the model/)).closest(
      "p",
    ) as HTMLElement;
    expect(within(notice).getByRole("button", { name: "Undo" })).toBeVisible();
    // Another client's change reloads the model and clears the undo steps.
    model.outsideWrite((current) => {
      current.meta = { name: "Elsewhere" };
    });
    act(() => {
      for (const socket of fake.sockets) {
        socket.emit({ type: "model", revision: model.revision, client: "mcp" });
      }
    });
    await waitFor(() => expect(within(notice).queryByRole("button", { name: "Undo" })).toBeNull());
    expect(notice).toHaveTextContent("Other changes came after it, so it cannot be undone here.");
  });

  it("shows each scenario's search under its own heading (#254)", async () => {
    const one = searchSummary();
    const { search, ...rest } = one;
    show(service({ ...rest, searches: { calm: search, busy: search } }, SEARCH_FINDINGS));
    expect(await screen.findByRole("heading", { name: "The search in option calm" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "The search in option busy" })).toBeVisible();
    expect(screen.getAllByRole("table", { name: "All trials, in the order tried" })).toHaveLength(
      2,
    );
    expect(screen.queryByRole("heading", { name: "The search" })).toBeNull();
  });

  it("shows the selection statement, the replication cap's included (review of #380)", async () => {
    const capped = searchSummary();
    const statement =
      "No correct-selection guarantee: the selection procedure stopped at its limit of 1,000 " +
      "replications per setting with 2 settings still in contention (candidates 1, 2, numbered " +
      "from 0, the starting values), so the best shown is from the usual confirmation of the " +
      "best search averages, not a KN selection. A larger indifference zone lets it finish.";
    Object.assign(capped.search as Record<string, unknown>, {
      selection: { procedure: "top_three", guarantee: false, reason: "replication_cap", statement },
    });
    show(service(capped, SEARCH_FINDINGS));
    expect(await screen.findByText(statement)).toBeVisible();
  });

  it.each(["optuna", "pymoo"])(
    "labels a %s search's best as the best of those tried, not proven (#85, #401)",
    async (method) => {
      const sampled = searchSummary();
      Object.assign(sampled.search as Record<string, unknown>, { method, tried: 12 });
      show(service(sampled, SEARCH_FINDINGS));
      expect(
        await screen.findByText(
          "Best of 12 tried, not proven: the search samples settings, so a better one may be untried.",
        ),
      ).toBeVisible();
    },
  );

  it("gives an exhaustive search no such label, since every setting was run", async () => {
    const every = searchSummary();
    Object.assign(every.search as Record<string, unknown>, { method: "exhaustive", tried: 3 });
    show(service(every, SEARCH_FINDINGS));
    await screen.findByRole("table", { name: "All trials, in the order tried" });
    expect(screen.queryByText(/not proven/)).toBeNull();
  });

  it("says when a search found nothing within the limits, or cannot tell the best apart", async () => {
    const infeasible = searchSummary();
    (infeasible.search as Record<string, unknown>).status = "infeasible";
    const { view } = show(service(infeasible, []));
    expect(
      await screen.findByText("No trial checked with all repeat runs meets every limit."),
    ).toBeVisible();
    view.unmount();
    const close = searchSummary();
    (close.search as Record<string, unknown>).separated = false;
    show(service(close, []));
    expect(
      await screen.findByText("The best cannot yet be told apart from the next best trial."),
    ).toBeVisible();
  });

  it("claims no more for a plan than its status does (issue 799)", async () => {
    expect(["optimal", "feasible", "infeasible", "unbounded"].map(planHeading)).toEqual([
      "The best plan",
      "The plan found",
      "There is no plan",
      "There is no plan",
    ]);
    show(service({ ...planSummary(), status: "feasible" }, []));
    expect(await screen.findByRole("heading", { name: "The plan found" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "The best plan" })).toBeNull();
  });

  it("says why there is no plan, and what would allow one (issue 826)", async () => {
    const none = { ...planSummary(), objective: null, variables: {}, constraints: {} };
    const why = {
      conflict: {
        constraints: ["labour", "order"],
        bounds: [{ variable: "tables", bound: "lower" }],
      },
      changes: [
        { constraint: "order", from: 50, to: 45 },
        { constraint: "need", from: 700, to: 571.428571428571 },
      ],
      smallest: true,
      no_whole_number: [],
    };
    const { view } = show(service({ ...none, status: "infeasible", why }, []));
    const kept = await screen.findByRole("table", { name: "These cannot all be kept" });
    expect(
      within(kept)
        .getAllByRole("row")
        .slice(1)
        .map((row) => row.textContent),
    ).toEqual(["labourLimit", "orderLimit", "tablesLower bound"]);
    const change = screen.getByRole("table", { name: "The least change that allows a plan" });
    expect(within(change).getByRole("row", { name: "order 50 45" })).toBeVisible();
    expect(within(change).getByRole("row", { name: "need 700 571.428571428571" })).toBeVisible();
    view.unmount();
    const hollow = { ...why, conflict: null, changes: null, no_whole_number: ["x"] };
    const second = show(service({ ...none, status: "infeasible", why: hollow }, []));
    expect(
      await screen.findByText(/leave it no whole number\. Widen them, for: x\./),
    ).toBeVisible();
    second.view.unmount();
    const away = { runs_away: [{ variable: "x", direction: "up" }], in_all: 1 };
    show(service({ ...none, status: "unbounded", why: away }, []));
    const runs = await screen.findByRole("table", { name: /gets better without end/ });
    expect(within(runs).getByRole("row", { name: "x Grow" })).toBeVisible();
  });

  it("lists the answer of a model solved once that is no plan (issue 604)", async () => {
    show(service({ model: "D", status: "feasible", depot: "middle", distance: 10 }, []));
    expect(await screen.findByRole("heading", { name: "The answer" })).toBeVisible();
    expect(screen.getAllByRole("definition").map((item) => item.textContent)).toEqual(
      expect.arrayContaining(["middle", "10", "feasible"]),
    );
    expect(screen.queryByText(/^Goal/)).toBeNull();
  });

  it("shows a routing model's plan: totals, the plot, the routes and the stops (issue 627)", async () => {
    show(service(routingSummary, []));
    expect(await screen.findByRole("heading", { name: "The routes found" })).toBeVisible();
    expect(screen.getByRole("img", { name: /^Each route as a line/ })).toBeVisible();
    const routes = screen.getByRole("table", { name: "The routes, one for each vehicle used" });
    expect(within(routes).getAllByRole("row")).toHaveLength(routingSummary.routes.length + 1);
    const stops = screen.getByRole("table", { name: "The stops, in the order of each route" });
    expect(within(stops).getAllByRole("row")).toHaveLength(routingSummary.stops + 1);
    expect(screen.queryByRole("heading", { name: "The answer" })).toBeNull();
  });

  it("says that no routes were found, and of places that they are not known", async () => {
    const none = {
      ...routingSummary,
      status: "no_plan",
      routes: [],
      objective: null,
      distance: null,
      time_s: null,
    };
    const { view } = show(service(none, []));
    expect(await screen.findByRole("heading", { name: "No plan was found" })).toBeVisible();
    expect(screen.queryByRole("table")).toBeNull();
    view.unmount();
    show(service({ ...routingSummary, places: {} }, []));
    expect(await screen.findByText(/^The model does not say where every place is/)).toBeVisible();
  });

  it("shows an optimization's plan and limits, without simulation tables", async () => {
    const fake = service(planSummary(), []);
    show(fake);
    expect(await screen.findByRole("heading", { name: "The best plan" })).toBeVisible();
    expect(screen.getByText(/Goal:/)).toHaveTextContent("Goal: 2,200. Status: optimal.");
    expect(screen.getByRole("rowheader", { name: "chairs" }).closest("tr")).toHaveTextContent(
      "chairs24",
    );
    expect(screen.getByRole("rowheader", { name: "wood" }).closest("tr")).toHaveTextContent(
      "woodYes01",
    );
    expect(
      screen.getByRole("columnheader", { name: "Goal change per unit more, at best" }),
    ).toBeVisible();
    expect(screen.getByText(AT_BEST)).toBeVisible();
    expect(screen.getByRole("rowheader", { name: "labour" }).closest("tr")).toHaveTextContent(
      "labourYes04",
    );
    expect(screen.queryByRole("button", { name: /CSV/ })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Repeat runs" })).toBeNull();
    expect(fake.requested("GET", `/v1/runs/${RID}/tables/replications`)).toHaveLength(0);
    expect(document.querySelector(".results-footer")).toHaveTextContent(
      "Replications and confidence: not replicated",
    );
  });

  it("states a long plan's goal once, with the ids and zeros left to the table (issue 693)", async () => {
    const { user } = show(service(networkSummary(), PLAN_FINDINGS));
    const answer =
      "The best plan reaches a goal of 1,040,444.375; no other plan within these limits does better, for the rules as entered.";
    expect(await screen.findByText(answer)).toHaveClass("headline-card");
    expect(screen.getByRole("list", { name: "Findings" })).toHaveTextContent(
      "Optimization result67 of 816 decisions are not at 0, and 26 of 66 limits are fully used.",
    );
    expect(screen.getByText(/Goal:/)).toHaveTextContent("Goal: 1,040,444.375.");
    expect(
      screen.getByText("Drawn: the 16 largest decisions. Left out: 51 smaller and 749 at 0."),
    ).toBeVisible();
    const table = screen.getByRole("table", { name: "The value of each decision" });
    const names = () =>
      within(table)
        .getAllByRole("rowheader")
        .map((cell) => cell.textContent);
    expect(names()).toHaveLength(25);
    expect(names()).not.toContain("open[w14]");
    await user.click(screen.getByRole("button", { name: "Show all 816" }));
    expect(names()).toContain("open[w14]");
    await user.type(screen.getByRole("searchbox", { name: "Filter decisions" }), "w16,c50");
    expect(within(table).getByRole("rowheader").closest("tr")).toHaveTextContent("ship[w16,c50]0");
    expect(document.body).not.toHaveTextContent("0.00000000000437");
  });

  it("shows a small plan in large units as it is, never as 0 (review of issue 693)", async () => {
    const small = {
      ...planSummary(),
      objective: 4.8e-7,
      variables: { x: 1e-7, y: 0 },
      constraints: { need: { tight: true, slack: -7e-9, dual: 8e-7 } },
    };
    show(service(small, PLAN_FINDINGS));
    expect(await screen.findByText(/Goal:/)).toHaveTextContent("Goal: 0.00000048.");
    const table = screen.getByRole("table", { name: "The value of each decision" });
    expect(within(table).getByRole("row", { name: "x 0.0000001" })).toBeVisible();
    expect(screen.getByRole("row", { name: "need Yes 0 0.0000008" })).toBeVisible();
    expect(screen.queryByText("Every decision is at 0")).toBeNull();
  });

  it("marks the plans of a front that are not proven (issue 814)", async () => {
    const summary = frontSummary();
    Object.assign(summary.trade_off as object, { proven: [true, false, true], stopped: 0 });
    show(service(summary, []));
    const column = await screen.findByRole("columnheader", { name: "Proven the best?" });
    const table = column.closest("table") as HTMLElement;
    expect(within(table).getAllByRole("cell", { name: /^(Yes|No)$/ })).toHaveLength(3);
    expect(within(table).getAllByRole("cell", { name: "No" })).toHaveLength(1);
    expect(screen.getByText(/1 of these plans came from a solve/)).toBeVisible();
  });

  it("shows a trade-off's front as a chart and a table (issue 351)", async () => {
    show(service(frontSummary(), []));
    expect(await screen.findByRole("heading", { name: "The trade-off" })).toBeVisible();
    expect(
      screen.getByText(
        "3 plans that no other plan beats in every goal, found by the ε-constraint method.",
      ),
    ).toBeVisible();
    const table = screen.getByRole("table", { name: /plans of the front/ });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((cell) => cell.textContent),
    ).toEqual(["Plan", "main goal", "y_goal"]);
    expect(
      within(table).getByRole("rowheader", { name: "Plan 2" }).closest("tr"),
    ).toHaveTextContent("Plan 21.50.5");
    expect(
      screen.getByRole("img", { name: /The plans of the front by main goal and y_goal/ }),
    ).toBeVisible();
  });

  it("shows the decisions and limits of the plan that is chosen (issue 1026)", async () => {
    const { user } = show(service(frontSummary(), []));
    const best = "The best plan for the main goal";
    expect(await screen.findByRole("heading", { name: best })).toBeVisible();
    const decisions = () => screen.getByRole("table", { name: "The value of each decision" });
    expect(within(decisions()).getByRole("row", { name: "y 2" })).toBeVisible();
    const second = screen.getByRole("button", { name: "Plan 2" });
    await user.click(second);
    expect(screen.getByRole("heading", { name: "Plan 2 of the trade-off" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: best })).toBeNull();
    expect(second).toHaveAttribute("aria-pressed", "true");
    expect(second.closest("tr")).toHaveAttribute("data-selected", "true");
    expect(screen.getByText("It reaches main goal 1.5, y_goal 0.5.")).toBeVisible();
    expect(within(decisions()).getByRole("row", { name: "x 1.5" })).toBeVisible();
    expect(screen.getByRole("row", { name: "reach Yes 0" })).toBeVisible();
    expect(screen.getByRole("row", { name: "room No 2.5" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Show the best plan for the main goal" }));
    // The button is gone, and the keyboard is at the plan it led to (review).
    expect(screen.getByRole("heading", { name: best })).toHaveFocus();
    expect(second).toHaveAttribute("aria-pressed", "false");
  });

  it("says that an older run did not keep a chosen plan's limits (issue 1026)", async () => {
    const summary = frontSummary();
    delete (summary.trade_off as { constraints?: unknown }).constraints;
    const { user } = show(service(summary, []));
    await user.click(await screen.findByRole("button", { name: "Plan 1" }));
    expect(screen.getByText(/did not keep the limits of each plan\.$/)).toBeVisible();
    expect(screen.queryByRole("table", { name: /^Limits/ })).toBeNull();
  });

  it("shows the headline and the numbers before its tables have come (issue 679)", async () => {
    const fake = service();
    const letGo = fake.hold(`GET /v1/runs/${RID}/tables/replications`);
    show(fake);
    expect(await screen.findByRole("table", { name: /^The average of each/ })).toBeVisible();
    expect(document.querySelector(".headline-card")).toBeVisible();
    expect(screen.getByText("Reading the repeat runs…")).toBeVisible();
    // What the values over time are read by comes with the repeat runs.
    expect(fake.requested("GET", `/v1/runs/${RID}/tables/timeseries`)).toHaveLength(0);
    letGo();
    expect(await screen.findByRole("button", { name: "Show all 2 values" })).toBeVisible();
    expect(await screen.findByRole("img", { name: /^Over time/ })).toBeVisible();
    expect(screen.queryByText("Reading the repeat runs…")).toBeNull();
  });

  it("shows a search's front with its settings, half-widths and basis (issue 400)", async () => {
    show(service(paretoSummary(), SEARCH_FINDINGS));
    expect(await screen.findByRole("heading", { name: "The trade-off" })).toBeVisible();
    expect(
      screen.getByText(
        "3 settings that no other setting tried beats in every goal, found by trying every setting.",
      ),
    ).toBeVisible();
    expect(screen.getByText(/^Non-dominated on confirmed means of 30 replications/)).toBeVisible();
    const table = screen.getByRole("table", { name: /settings of the front/ });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((cell) => cell.textContent),
    ).toEqual(["Setting", "till: average wait", "till: busy share"]);
    // Issue 419: the names and units Key numbers use, one unit per column.
    expect(
      within(table).getByRole("rowheader", { name: "tills 2" }).closest("tr"),
    ).toHaveTextContent("0.245 min ± 0.0245 min37.5% ± 1%");
    expect(
      screen.getByRole("img", {
        name: /The settings of the front by till: average wait and till: busy share/,
      }),
    ).toBeVisible();
    expect(screen.queryByText(/were not confirmed/)).toBeNull();
  });

  it("shows one front per scenario, and says when the front was cut", async () => {
    const one = paretoSummary();
    const search = { ...(one.search as Record<string, unknown>), method: "pymoo" };
    const { search: _, ...rest } = one;
    show(
      service(
        { ...rest, searches: { two: search, three: { ...search, front_truncated: true } } },
        [],
      ),
    );
    expect(
      await screen.findByRole("heading", { name: "The trade-off in option two" }),
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "The trade-off in option three" })).toBeVisible();
    expect(screen.getAllByText(/found by NSGA-II\.$/)).toHaveLength(2);
    expect(screen.getAllByText(/were not confirmed/)).toHaveLength(1);
  });

  it("says when every solve of a trade-off ended early (issue 814)", async () => {
    const summary = frontSummary();
    Object.assign(summary.trade_off as object, { front: [], proven: [], stopped: 9 });
    show(service(summary, []));
    expect(await screen.findByRole("heading", { name: "The trade-off" })).toBeVisible();
    expect(screen.getByText(/^No plan of the trade-off was found/)).toBeVisible();
    expect(screen.getByText(/9 solves ended early, so the trade-off may miss plans/)).toBeVisible();
    expect(screen.getByRole("heading", { name: "The best plan for the main goal" })).toBeVisible();
  });

  it("says why a trade-off is empty though no solve ended early (review)", async () => {
    const summary = frontSummary();
    Object.assign(summary.trade_off as object, { front: [], proven: [], stopped: 0 });
    show(service(summary, []));
    expect(await screen.findByRole("heading", { name: "The trade-off" })).toBeVisible();
    expect(
      screen.getByText(/^No plan of the trade-off was found\. This can happen when nothing/),
    ).toBeVisible();
  });

  it("compares a plan's scenarios, and shows the plan of the one that is chosen (issue 835)", async () => {
    const more = {
      set: { hours: 500 },
      status: "optimal",
      objective: 2400,
      variables: { chairs: 32, tables: 14 + 1e-12 },
      constraints: { labour: { tight: true, slack: 0, dual: 4 } },
    };
    const none = { set: { least: 90 }, status: "infeasible", objective: null, variables: {} };
    const late = { set: {}, status: null, issue: { message: "The time was up." } };
    const scenario_plans = { more, none, late };
    const { user } = show(service({ ...planSummary(), scenario_plans }, []));
    const table = await screen.findByRole("table", { name: "What each scenario reaches" });
    for (const name of [
      "As written 2,200 The best plan",
      "more hours 500 2,400 +200 The best plan",
      "none least 90 not defined not defined No plan keeps every limit",
      "late not defined not defined No plan was found",
    ]) {
      expect(within(table).getByRole("row", { name })).toBeVisible();
    }
    const changed = screen.getByRole("table", { name: "1 of 2 decisions differ" });
    expect(within(changed).getByRole("row", { name: "chairs 24 32" })).toBeVisible();
    await user.click(within(table).getByRole("button", { name: "more" }));
    expect(screen.getByRole("heading", { name: "The best plan in scenario more" })).toBeVisible();
    expect(screen.getByRole("row", { name: "chairs 32" })).toBeVisible();
    await user.click(within(table).getByRole("button", { name: "late" }));
    expect(screen.getByText("No plan was found. The time was up.")).toBeVisible();
    await user.click(within(table).getByRole("button", { name: "As written" }));
    expect(screen.getByRole("heading", { name: "The best plan" })).toBeVisible();
  });

  it("says that scenarios change nothing where every plan is the same (issue 835)", async () => {
    const scenario_plans = { more: { ...planSummary(), set: { hours: 500 } } };
    show(service({ ...planSummary(), scenario_plans }, []));
    expect(
      await screen.findByText("Every decision is the same in each of these plans."),
    ).toBeVisible();
  });

  it("shows no trade-off for a plan without one", async () => {
    show(service(planSummary(), []));
    await screen.findByRole("heading", { name: "The best plan" });
    expect(screen.queryByRole("heading", { name: "The trade-off" })).toBeNull();
  });

  it("shows an empty plan and a table that cannot be read", async () => {
    const fake = service({ model: "Empty", status: "infeasible", objective: null }, []).answer(
      `GET /v1/runs/${RID}/tables/timeseries`,
      {
        error: { code: "E185", message: "The run has no readable table 'timeseries'." },
        issues: [],
      },
      404,
    );
    const { go, user } = show(fake);
    expect(await screen.findByRole("heading", { name: "There is no plan" })).toBeVisible();
    expect(screen.getByText(/^The limits rule each other out/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Go to the model" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: "p1" });
    expect(screen.queryByRole("heading", { name: "Decisions" })).toBeNull();
    expect(screen.queryByText(/Goal:/)).toBeNull();
  });

  it("shows a simulation table the service refused", async () => {
    show(
      service().answer(
        `GET /v1/runs/${RID}/tables/timeseries`,
        {
          error: { code: "E185", message: "The run has no readable table 'timeseries'." },
          issues: [],
        },
        404,
      ),
    );
    expect(await screen.findByText("The run has no readable table 'timeseries'.")).toBeVisible();
    expect(screen.queryByRole("img", { name: /^Over time/ })).toBeNull();
  });
});

describe("the repeat runs (issue 269)", () => {
  const TABLE = `/v1/runs/${RID}/tables/convergence`;
  const three = (metric: string, unit: string) =>
    [600, 900, 1200].map((value, replication) => ({
      scenario: "default",
      replication,
      metric,
      value,
      unit,
    }));
  const convergence = (_: unknown, url: URL) => ({
    status: 200,
    body: [2, 3].map((replications) => ({
      scenario: "default",
      metric: url.searchParams.get("metric"),
      replications,
      n: replications,
      mean: 941.5,
      half_width: replications === 2 ? 600 : 125.4,
      unit: "s",
    })),
  });
  const repeated = () =>
    service()
      .answer(`GET /v1/runs/${RID}/tables/replications`, [
        ...three("weld.wait.mean", "s"),
        ...three("cut.wait.mean", "s"),
      ])
      .on(`GET ${TABLE}`, convergence);

  it("opens on the measure that the answer states (issue 595)", async () => {
    const answer = { rule: "answer", severity: "info", component: "cut", scenario: "default" };
    const said = { ...answer, text: "Cutting.", evidence: { "cut.wait.mean": 30 } };
    const body = { summary: lineSummary(), findings: [said], issues: [] };
    show(repeated().answer(`GET /v1/runs/${RID}/summary`, body));
    const measure = await screen.findByRole("combobox", { name: "Measure" });
    expect(measure).toHaveValue("cut.wait.mean");
  });

  it("shows each and how the range narrows, for the measure picked", async () => {
    const fake = repeated();
    const { user } = show(fake);
    const words = "weld: average wait";
    const measure = await screen.findByRole("combobox", { name: "Measure" });
    await user.selectOptions(measure, "cut: average wait");
    await screen.findByRole("img", { name: /^How the likely range narrows: cut/ });
    await user.selectOptions(measure, words);
    expect(await screen.findByRole("img", { name: `Each repeat run: ${words}${AS_TABLE}` }));
    await screen.findByRole("img", { name: `How the likely range narrows: ${words}${AS_TABLE}` });
    await user.click(
      screen.getByRole("button", { name: `Show as table: Each repeat run: ${words}` }),
    );
    const strip = screen.getByRole("table", { name: `Each repeat run: ${words}` });
    expect(
      within(strip)
        .getAllByRole("row")
        .map((row) => row.textContent),
    ).toEqual(["Repeat rundefault", "110 min", "215 min", "320 min", "Average15.7 min ± 2.09 min"]);
    const title = `How the likely range narrows: ${words}`;
    await user.click(screen.getByRole("button", { name: `Show as table: ${title}` }));
    const ranges = within(screen.getByRole("table", { name: title })).getAllByRole("row");
    expect(ranges.at(-1)).toHaveTextContent("315.7 min ± 2.09 min");
    expect(fake.requested("GET", TABLE).map(({ search }) => search)).toEqual([
      "?format=json&metric=cut.wait.mean&points=200",
      "?format=json&metric=weld.wait.mean&points=200",
    ]);
  });

  it("asks again for ranges that were refused", async () => {
    let refusals = 1;
    const fake = repeated().on(`GET ${TABLE}`, (_, url) => {
      if (refusals-- > 0) {
        return { status: 404, body: { error: { code: "E185", message: "Busy." }, issues: [] } };
      }
      return convergence(_, url);
    });
    const { user } = show(fake);
    await user.click(await screen.findByRole("button", { name: "Read the ranges again" }));
    expect(await screen.findByRole("img", { name: /^How the likely range narrows/ })).toBeVisible();
  });

  it("says how many repeat runs the finding asks for, of its measure alone", () => {
    const finding = {
      ...(LINE_FINDINGS[1] as (typeof LINE_FINDINGS)[number]),
      evidence: { "weld.wait.mean": {}, n_required: 1600 },
    };
    expect(neededText([finding], "weld.wait.mean", false)).toBe(
      " To be sure enough takes about 1,600 repeat runs (see What to watch out for).",
    );
    expect(neededText([finding], "weld.wait.mean", true)).toContain(
      "about 1,600 repeat runs for default",
    );
    expect(neededText([finding], "cut.wait.mean", false)).toBe("");
    // The number is for all the measures that the finding names (review).
    const more = { ...finding, evidence: { ...finding.evidence, "cut.wait.mean": {} } };
    expect(neededText([more], "cut.wait.mean", false)).toBe(
      " To be sure enough of every measure that needs more takes about 1,600 repeat runs (see What to watch out for).",
    );
  });

  it("lists the repeat runs in order, and asks for no more of a run that hangs on its step", async () => {
    const finding = {
      ...(LINE_FINDINGS[1] as (typeof LINE_FINDINGS)[number]),
      evidence: { "weld.wait.mean": {}, n_required: 1600 },
    };
    const warned = { code: "W212", severity: "warning", message: "Too long.", path: "" };
    const rows = [...three("weld.wait.mean", "s")].reverse();
    for (const warnings of [[], [warned]]) {
      const fake = service({ ...lineSummary(), warnings }, [finding])
        .answer(`GET /v1/runs/${RID}/tables/replications`, rows)
        .on(`GET ${TABLE}`, convergence);
      const { user } = show(fake);
      await screen.findByRole("img", { name: /^How the likely range narrows/ });
      expect(screen.queryAllByText(/about 1,600 repeat runs/)).toHaveLength(1 - warnings.length);
      await user.click(screen.getByRole("button", { name: /^Show as table: Each repeat run/ }));
      const strip = within(screen.getByRole("table", { name: /^Each repeat run/ }));
      const numbers = strip.getAllByRole("rowheader").map((cell) => cell.textContent);
      expect(numbers).toEqual([...numbers].sort((a, b) => Number(a) - Number(b)));
      cleanup();
    }
  });

  it("asks for no ranges of two repeat runs", async () => {
    const fake = service();
    show(fake);
    await screen.findByRole("img", { name: /^Each repeat run/ });
    expect(fake.requested("GET", TABLE)).toHaveLength(0);
  });
});

describe("the values over time", () => {
  const TABLE = `/v1/runs/${RID}/tables/timeseries`;

  it("reads their names, then only the one that is shown, once", async () => {
    const fake = service();
    const { user } = show(fake);
    await screen.findByRole("img", { name: /^Over time/ });
    const asked = () => fake.requested("GET", TABLE).map((request) => request.search);
    expect(asked()).toEqual([
      "?format=json&points=1&replication=0",
      "?format=json&metric=weld.queue_length&points=401",
    ]);
    const value = screen.getByRole("combobox", { name: "Value" });
    await user.selectOptions(value, "weld.utilization");
    await screen.findByRole("img", { name: /^Over time: .*busy|^Over time: .*utili/i });
    await user.selectOptions(value, "weld.queue_length");
    await screen.findByRole("img", { name: /^Over time: .*queue/i });
    expect(asked().slice(2)).toEqual(["?format=json&metric=weld.utilization&points=401"]);
  });

  it("says that it reads, and shows the rest meanwhile", async () => {
    const fake = service();
    const release = fake.hold(`GET ${TABLE}`);
    show(fake);
    expect(await screen.findByText(/^Reading the values over time/)).toBeVisible();
    expect(screen.getByRole("heading", { name: "Repeat runs" })).toBeVisible();
    release();
    expect(await screen.findByRole("img", { name: /^Over time/ })).toBeVisible();
  });

  it("opens a run in steps with its states on one chart, an option at a time (issue 595)", async () => {
    const end = { mean: 1, half_width: 0, unit: "1", n: 2 };
    const names = ["a", "b", "c", "d", "e"].map((state) => `people.${state}`);
    const metrics = Object.fromEntries(names.map((name) => [`${name}.final`, end]));
    const scenarios = { default: { set: {}, metrics }, faster: { set: {}, metrics } };
    const fake = service({ ...lineSummary(), scenarios }, []);
    let isBusy = true;
    fake.on(`GET ${TABLE}`, (_, url) => {
      const metric = url.searchParams.get("metric");
      if (isBusy && metric === "people.b") {
        const error = { code: "E185", message: "Other files are being read." };
        return { status: 503, body: { error, issues: [] } };
      }
      const row = { replication: 0, metric, time_s: 0, unit: "1" };
      const rows = [
        { ...row, scenario: "default", value: 7 },
        { ...row, scenario: "faster", value: 8 },
      ];
      return { status: 200, body: metric === null ? [] : rows };
    });
    const params = { count: 10, states: names.map((name) => name.split(".")[1]) };
    fake.answer(`GET /v1/runs/${RID}/model`, {
      model: { ...coffeeShop(), domain: "agent", components: [{ ...PEOPLE, params }] },
    });
    const { user } = show(fake);
    expect(await screen.findByText("Other files are being read.")).toBeVisible();
    // It stops at the first refusal, and the keyboard's place stays at the chart.
    const read = fake.requested("GET", TABLE).map(({ search }) => search);
    expect(read.filter((url) => url.includes("people.c"))).toEqual([]);
    isBusy = false;
    const again = "Read the values again: a, b, c and d over time";
    await user.click(screen.getByRole("button", { name: again }));
    expect(screen.getByRole("figure", { name: "a, b, c and d over time" })).toHaveFocus();
    const chart = (option: string) =>
      screen.findByRole("img", { name: `a, b, c and d over time, option ${option}${AS_TABLE}` });
    expect(await chart("default")).toHaveAttribute("data-series", "a,b,c,d");
    expect(screen.getAllByRole("img")[0]).toBe(await chart("default"));
    expect(screen.getByText(/These are the first 4 of 5; "Over time" has each\./)).toBeVisible();
    await user.selectOptions(screen.getByRole("combobox", { name: "Option" }), "faster");
    await user.click(screen.getByRole("button", { name: /^Show as table: a, b, c and d/ }));
    expect(await chart("faster")).toBeVisible();
    const table = screen.getByRole("table", { name: "a, b, c and d over time, option faster" });
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("08888");
  });

  it("says when the model that ran cannot be read, and reads it again (issue 595)", async () => {
    const end = { mean: 1, half_width: 0, unit: "1", n: 2 };
    const metrics = { "a.value.final": end, "b.value.final": end };
    const summary = { ...lineSummary(), scenarios: { default: { set: {}, metrics } } };
    const fake = service(summary, []);
    const error = { code: "E185", message: "The model is being read." };
    fake.answer(`GET /v1/runs/${RID}/model`, { error, issues: [] }, 503);
    const { user } = show(fake);
    expect(await screen.findByText("The model is being read.")).toBeVisible();
    const stocks = ["a", "b"].map((id) => ({ id, type: "stock" }));
    fake.answer(`GET /v1/runs/${RID}/model`, {
      model: { ...coffeeShop(), domain: "system_dynamics", components: stocks },
    });
    const again = "Read the values again: the values on one chart";
    await user.click(screen.getByRole("button", { name: again }));
    expect(document.body).not.toHaveFocus();
    expect(await screen.findByRole("figure", { name: "a and b over time" })).toBeVisible();
    expect(document.body).not.toHaveFocus();
  });

  it("draws no states from numbers that hang on the step (W212)", async () => {
    const end = { mean: 1, half_width: 0, unit: "1", n: 2 };
    const metrics = { "a.value.final": end, "b.value.final": end };
    const summary = { ...lineSummary(), scenarios: { default: { set: {}, metrics } } };
    const fake = service({ ...summary, warnings: [STEP_WARNING] }, []);
    show(fake);
    await screen.findByRole("img", { name: /^Over time/ });
    expect(fake.requested("GET", `/v1/runs/${RID}/model`)).toEqual([]);
  });

  it("shows a refusal of one value, and lets another be chosen", async () => {
    const fake = service();
    fake.on(`GET ${TABLE}`, (_, url) =>
      url.searchParams.get("metric") === "weld.queue_length"
        ? { status: 404, body: { error: { code: "E185", message: "Too many." }, issues: [] } }
        : { status: 200, body: TIMESERIES },
    );
    const { user } = show(fake);
    expect(await screen.findByText("Too many.")).toBeVisible();
    await user.selectOptions(screen.getByRole("combobox", { name: "Value" }), "weld.utilization");
    expect(await screen.findByRole("img", { name: /^Over time/ })).toBeVisible();
  });

  it.each([
    [400, /^The value at each recorded time/],
    [401, /^The value at 401 of the recorded times/],
  ])("says of %d times whether all are shown", async (recorded, words) => {
    const fake = service().on(`GET ${TABLE}`, () => ({
      status: 200,
      body: Array.from({ length: recorded }, (_, at) => ({ ...TIMESERIES[0], time_s: at })),
    }));
    show(fake);
    expect(await screen.findByText(words)).toBeVisible();
  });

  it("reads a refused value again, asked to or when it is picked again", async () => {
    const fake = service();
    let isBusy = true;
    fake.on(`GET ${TABLE}`, (_, url) =>
      isBusy && url.searchParams.get("metric") === "weld.queue_length"
        ? { status: 404, body: { error: { code: "E185", message: "Busy." }, issues: [] } }
        : { status: 200, body: TIMESERIES },
    );
    const { user } = show(fake);
    const value = await screen.findByRole("combobox", { name: "Value" });
    const queue = () => screen.findByRole("img", { name: /^Over time: .*queue/i });
    await user.click(await screen.findByRole("button", { name: "Read the values again" }));
    expect(await screen.findByText("Busy.")).toBeVisible();
    await user.selectOptions(value, "weld.utilization");
    await screen.findByRole("img", { name: /^Over time/ });
    await user.selectOptions(value, "weld.queue_length");
    expect(await screen.findByText("Busy.")).toBeVisible();
    isBusy = false;
    await user.click(screen.getByRole("button", { name: "Read the values again" }));
    expect(await queue()).toBeVisible();
    expect(value).toHaveFocus();
  });

  it("keeps the focus when the values' names are refused twice (review of PR 1041)", async () => {
    let refusals = 2;
    const fake = service().on(`GET ${TABLE}`, (_, url) => {
      if (url.searchParams.get("metric") === null && refusals > 0) {
        refusals -= 1;
        return { status: 404, body: { error: { code: "E185", message: "Busy." }, issues: [] } };
      }
      return { status: 200, body: TIMESERIES };
    });
    const { user } = show(fake);
    const button = () => screen.findByRole("button", { name: "Read the values again" });
    await user.click(await button());
    await waitFor(() => expect(refusals).toBe(0));
    expect(await button()).toHaveFocus();
    await user.click(await button());
    expect(await screen.findByRole("img", { name: /^Over time/ })).toBeVisible();
    expect(screen.getByRole("combobox", { name: "Value" })).toHaveFocus();
  });

  it("keeps the table open when a value not yet read is picked", async () => {
    const { user } = show(service());
    await user.click(await screen.findByRole("button", { name: /^Show as table: Over time/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Value" }), "weld.utilization");
    expect(
      await screen.findByRole("button", { name: /^Hide the table: Over time: weld: busy/ }),
    ).toBeVisible();
  });

  it("asks for fewer points of each of many repeat runs", () => {
    const runs = (count: number) =>
      Array.from({ length: count }, (_, replication) => ({ scenario: "a", replication }));
    const summary = { scenarios: { a: {} } } as unknown as Summary;
    expect(linePoints(summary, null)).toBe(400);
    expect(linePoints(summary, runs(30))).toBe(400);
    expect(linePoints(summary, runs(20_000))).toBe(50);
    expect(linePoints(summary, runs(600_000))).toBe(2);
  });
});

describe("which run", () => {
  it("shows the project's most recent done run when the address names none", async () => {
    const fake = service().answer("GET /v1/projects/p1/runs", [
      aRun({ run_id: "20261108T090000-AAAAAA" }),
      aRun(),
      aRun({ run_id: "20261108T110000-BBBBBB", state: "running" }),
    ]);
    show(fake, null);
    expect(await screen.findByRole("heading", { name: "Findings" })).toBeVisible();
    expect(fake.requested("GET", `/v1/runs/${RID}/summary`)).toHaveLength(1);
  });

  it("says when no run is done, and when the list or the run cannot be read", async () => {
    const fake = new FakeService().answer("GET /v1/projects/p1/runs", [aRun({ state: "running" })]);
    const { go, user, view } = show(fake, null);
    expect(await screen.findByText("No run of this project is done yet.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "See the runs" }));
    expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: "p1" });
    view.unmount();
    const refused = new FakeService().answer(
      "GET /v1/projects/p1/runs",
      { error: { code: "E186", message: "The project cannot be used." }, issues: [] },
      400,
    );
    const second = show(refused, null);
    expect(await screen.findByText("The project cannot be used.")).toBeVisible();
    second.view.unmount();
    show(new FakeService(), "20261108T000000-ZZZZZZ");
    expect(
      await screen.findByText("The service has no '/v1/runs/20261108T000000-ZZZZZZ'."),
    ).toBeVisible();
  });

  it("says a run that is not done yet has no results, with a way to the monitor", async () => {
    const fake = new FakeService().answer(`GET /v1/runs/${RID}`, aRun({ state: "running" }));
    const { go, user } = show(fake);
    expect(
      await screen.findByText(/is running; its results are written when it is done/),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "See the runs" }));
    expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: "p1", runId: RID });
    expect(fake.requested("GET", `/v1/runs/${RID}/summary`)).toHaveLength(0);
  });

  it("shows a stopped run's results as partial, and says when it has none (issue 813)", async () => {
    const summary = { ...lineSummary(), partial: { finished: { default: 12 } } };
    const kept = aRun({ state: "cancelled", partial: { finished: 12, planned: 30 } });
    const { view } = show(
      service()
        .answer(`GET /v1/runs/${RID}`, kept)
        .answer(`GET /v1/runs/${RID}/summary`, { summary, findings: LINE_FINDINGS, issues: [] }),
    );
    expect(
      await screen.findByText(/These results are from 12 of its 30 repeat runs/),
    ).toBeVisible();
    view.unmount();
    show(service().answer(`GET /v1/runs/${RID}`, aRun({ state: "cancelled" })));
    expect(await screen.findByText(/is cancelled and has no results/)).toBeVisible();
  });

  it("shows the service's refusal of the summary", async () => {
    show(
      service().answer(
        `GET /v1/runs/${RID}/summary`,
        {
          error: { code: "E185", message: "The summary.json of the run cannot be read." },
          issues: [],
        },
        404,
      ),
    );
    expect(await screen.findByText("The summary.json of the run cannot be read.")).toBeVisible();
  });

  it("drops a run's answers once the screen shows another", async () => {
    const fake = service();
    const go = vi.fn();
    const client = fake.client();
    const { rerender } = render(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <ResultsScreen
          client={client}
          projects={testActions(client)}
          project={PROJECT}
          runId={RID}
          onGo={go}
        />
      </SettingsProvider>,
    );
    rerender(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <ResultsScreen
          client={client}
          projects={testActions(client)}
          project={null}
          runId={RID}
          onGo={go}
        />
      </SettingsProvider>,
    );
    expect(await screen.findByText("Opening the project…")).toBeVisible();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(screen.queryByRole("heading", { name: "Findings" })).toBeNull();
  });
});

describe("exports", () => {
  beforeEach(() => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
  });

  it("saves each table as CSV, the PDF with its footer and the project zip", async () => {
    vi.stubGlobal("fetch", fetchFont);
    const fake = service().answer(`GET /v1/runs/${RID}/model`, {
      model: { components: [{ id: "weld", type: "server", params: { capacity: 1 } }] },
    });
    fake.on(`GET /v1/runs/${RID}/tables/replications`, (_, url) =>
      url.search === "?format=csv"
        ? { status: 200, body: "scenario,replication\r\n" }
        : { status: 200, body: REPLICATIONS },
    );
    fake.on("GET /v1/projects/p1/export", () => ({ status: 200, body: "zip bytes" }));
    const { user } = show(fake);
    await user.click(await screen.findByRole("button", { name: "Export repeat runs (CSV)" }));
    await waitFor(() =>
      expect(saved.map((file) => file.name)).toEqual([`Line _ 2 ${RID}-replications.csv`]),
    );
    expect(
      fake.requested("GET", `/v1/runs/${RID}/tables/replications`).map(({ search }) => search),
    ).toContain("?format=csv");
    await user.click(screen.getByRole("button", { name: "Export PDF" }));
    await waitFor(() => expect(saved).toHaveLength(2));
    expect(saved[1]?.name).toBe(`Line _ 2 ${RID}.pdf`);
    const pdfBlob = saved[1]?.blob;
    if (pdfBlob === undefined) throw new Error("no PDF");
    const pages = await readPdf(new Uint8Array(await pdfBlob.arrayBuffer()));
    for (const page of pages) {
      for (const item of [
        "Model: Three-machine line",
        `Run: ${RID}`,
        "Engine: simpy 4.1.2",
        NO_WARRANTY,
      ]) {
        expect(page.text).toContain(item);
      }
    }
    expect(pages[0]?.text).toContain(LINE_FINDINGS[0]?.text);
    expect(pages[0]?.text).toContain("What was modelled");
    expect(pages[0]?.pictures).toHaveLength(1);
    expect(pages.at(-1)?.text).toContain("weld Server Capacity 1");
    expect(pages.flatMap(({ fonts }) => fonts).every(({ isEmbedded }) => isEmbedded)).toBe(true);
    vi.unstubAllGlobals();
    await user.click(screen.getByRole("button", { name: "Export project (zip)" }));
    await user.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(saved).toHaveLength(3));
    expect(saved[2]?.name).toBe("Line _ 2.zip");
    expect(fake.requested("GET", "/v1/projects/p1/export")).toHaveLength(1);
  });

  it("waits for the repeat runs, and gives no main numbers that hang on the step (review)", async () => {
    vi.stubGlobal("fetch", fetchFont);
    const warned = {
      code: "W212",
      severity: "warning",
      message: "The step is too long.",
      path: "",
    };
    const summary = { ...lineSummary(), warnings: [warned] };
    const table = `GET /v1/runs/${RID}/tables/replications`;
    const fake = service(summary, []).answer(table, REPLICATIONS);
    const release = fake.hold(table);
    const { user } = show(fake);
    await user.click(await screen.findByRole("button", { name: "Export PDF" }));
    act(release);
    await waitFor(() => expect(saved).toHaveLength(1));
    const file = saved[0]?.blob;
    if (file === undefined) throw new Error("no PDF");
    const pages = await readPdf(new Uint8Array(await file.arrayBuffer()));
    expect(pages[0]?.text).not.toContain("The main numbers");
    expect(pages[0]?.pictures).toHaveLength(0);
    expect(pages.map(({ text }) => text).join(" ")).toContain("Each repeat run: ");
    vi.unstubAllGlobals();
  });

  it("says that the service cannot be reached when the report's fonts are not read", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("no answer")));
    const { user } = show(service());
    await user.click(await screen.findByRole("button", { name: "Export PDF" }));
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(saved).toHaveLength(0);
    vi.unstubAllGlobals();
  });

  it("makes one export at a time and says so; shows a refused one", async () => {
    const fake = service();
    let answer: (() => void) | null = null;
    const original = fake.fetch;
    const held = async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("format=csv"))
        await new Promise<void>((resolve) => (answer = resolve));
      return original(input, init);
    };
    fake.on(`GET /v1/runs/${RID}/tables/timeseries`, (_, url) =>
      url.search === "?format=csv"
        ? { status: 404, body: { error: { code: "E185", message: "No table." }, issues: [] } }
        : { status: 200, body: TIMESERIES },
    );
    const client = new (await import("../api/client")).ApiClient({
      origin: "http://127.0.0.1:8765",
      token: "t",
      fetch: held as typeof fetch,
    });
    render(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <ResultsScreen
          client={client}
          projects={testActions(client)}
          project={PROJECT}
          runId={RID}
          onGo={vi.fn()}
        />
      </SettingsProvider>,
    );
    const user = userEvent.setup();
    const csv = await screen.findByRole("button", { name: "Export values over time (CSV)" });
    await user.click(csv);
    await waitFor(() => expect(answer).not.toBeNull());
    expect(csv).toHaveAttribute("aria-disabled", "true");
    await user.click(screen.getByRole("button", { name: "Export PDF" }));
    expect(screen.getByText(EXPORT_WAIT)).toBeVisible();
    expect(saved).toHaveLength(0);
    (answer as unknown as () => void)();
    expect(await screen.findByText("No table.")).toBeVisible();
  });

  it("names the zip after the project, or 'project'", () => {
    expect(fileName({ ...PROJECT, name: "Café: line" })).toBe("Caf__ line");
    expect(fileName({ ...PROJECT, name: null })).toBe("project");
  });
});

describe("a chain's results (issue 1027)", () => {
  const members = [
    { id: "arrivals", experiment_id: "base", run_id: "first", reused: false },
    { id: "shop", experiment_id: "base", run_id: RID, reused: false },
  ];
  const chain = aRun({ run_id: "chain", experiment_id: null, chain: { members } });

  it("are its last model's, named with the chain", async () => {
    const fake = service().answer("GET /v1/runs/chain", chain);
    const { go, user } = show(fake, "chain");
    const note = await screen.findByText(/^These are the results of Three-machine line/);
    expect(note).toHaveTextContent("(shop), the last model of the chain arrivals → shop.");
    expect(screen.getByRole("contentinfo")).toHaveTextContent(`Run: ${RID}`);
    expect(fake.requested("GET", "/v1/runs/chain/summary")).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "See the runs" }));
    expect(go).toHaveBeenLastCalledWith({
      screen: "monitor",
      projectId: "p1",
      runId: "chain",
    });
  });

  it("say what each model was given, and by which (issue 1159)", async () => {
    const given = { member: "crew", metric: null, variable: null, unit: null };
    const passed = [
      { ...given, parameter: "clerks", variable: "clerks[mon]", value: 4 },
      { ...given, parameter: "cost", metric: "objective", value: 1040444.375 },
      { ...given, parameter: "pause", metric: "objective", value: 2.5, unit: "min" },
      {
        ...given,
        parameter: "service",
        member: "demand",
        metric: "a.wait.mean",
        value: 90,
        unit: "s",
      },
    ];
    const first = { id: "crew", experiment_id: null, run_id: "first", reused: false, inputs: [] };
    const last = { ...first, id: "shop", experiment_id: "base", run_id: RID, inputs: passed };
    const planned = { ...chain, chain: { members: [first, last] } };
    show(service().answer("GET /v1/runs/chain", planned), "chain");
    const list = await screen.findByRole("list", { name: "What the models passed on" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map(({ textContent }) => textContent),
    ).toEqual([
      "In shop, clerks is 4: the decision clerks[mon] of crew.",
      "In shop, cost is 1,040,444.375: the goal's value of crew.",
      "In shop, pause is 2.5 minutes: the goal's value of crew.",
      "In shop, service is 1.5 min: the average of a.wait.mean of demand.",
    ]);
  });

  it("list the first values passed on, and the rest when asked", async () => {
    const given = { member: "crew", metric: "objective", variable: null, value: 1, unit: "h" };
    const inputs = Array.from({ length: 14 }, (_, at) => ({ ...given, parameter: `p${at}` }));
    const last = { id: "shop", experiment_id: "base", run_id: RID, reused: false, inputs };
    const fed = { ...chain, chain: { members: [last] } };
    const { user } = show(service().answer("GET /v1/runs/chain", fed), "chain");
    const list = await screen.findByRole("list", { name: "What the models passed on" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(12);
    expect(list).toHaveTextContent("In shop, p0 is 1 hour: the goal's value of crew.");
    await user.click(screen.getByRole("button", { name: "Show all 14 values passed on" }));
    expect(within(list).getAllByRole("listitem")).toHaveLength(14);
    await user.click(screen.getByRole("button", { name: "Show fewer" }));
    expect(within(list).getAllByRole("listitem")).toHaveLength(12);
  });

  it("are shown for the project when the newest finished run is its last model's", async () => {
    const fake = service()
      .answer("GET /v1/projects/p1/runs", [chain, aRun({ run_id: "first" }), aRun()])
      .answer("GET /v1/runs/chain", chain);
    show(fake, null);
    expect(await screen.findByText(/^These are the results of/)).toBeVisible();
  });

  it("stay shown for the project while a newer chain goes on", async () => {
    const next = [
      { id: "arrivals", experiment_id: "base", run_id: "again", reused: false },
      { id: "shop", experiment_id: "base", run_id: "later", reused: false },
    ];
    const fake = service()
      .answer("GET /v1/projects/p1/runs", [
        chain,
        aRun({ run_id: "first" }),
        aRun(),
        aRun({ ...chain, run_id: "chain2", state: "running", chain: { members: next } }),
        aRun({ run_id: "again" }),
        aRun({ run_id: "later", state: "running" }),
      ])
      .answer("GET /v1/runs/chain", chain);
    show(fake, null);
    expect(await screen.findByText(/^These are the results of/)).toBeVisible();
    expect(fake.requested("GET", "/v1/runs/again/summary")).toHaveLength(0);
  });
});

describe("another run beside the one shown (issue 800)", () => {
  const RUNS = "GET /v1/projects/p1/runs";
  const other = (summary: Summary, findings: Finding[], change = {}) =>
    service(summary, findings)
      .answer(RUNS, [
        aRun({ run_id: "before", created: "2026-11-07T09:00:00Z", ...change }),
        aRun({ run_id: "stopped", state: "failed" }),
        aRun(change),
      ])
      .answer("GET /v1/projects", [PROJECT, { ...PROJECT, id: "p2", name: "Bakery" }]);
  const pick = async (fake: FakeService) => {
    const { go, user } = show(fake);
    await user.click(await screen.findByRole("button", { name: "Compare with another run" }));
    expect(await screen.findByRole("heading", { name: "Compare with another run" })).toHaveFocus();
    const picker = screen.getByRole("combobox", { name: "Other run" });
    await waitFor(() => expect(within(picker).getAllByRole("option")).toHaveLength(2));
    await user.selectOptions(picker, "before");
    return { go, user };
  };

  it("sets the goals of two plans and the decisions that differ side by side", async () => {
    const fake = other(planSummary(), PLAN_FINDINGS, { experiment_id: null }).answer(
      "GET /v1/runs/before/summary",
      {
        summary: { ...planSummary(), objective: 2025, variables: { chairs: 24, tables: 9 } },
        findings: PLAN_FINDINGS,
        issues: [],
      },
    );
    await pick(fake);
    expect(await screen.findByText("1 decision differs, and 1 is the same.")).toBeVisible();
    const table = screen.getByRole("table", { name: /^The decisions that differ/ });
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    expect(within(table).getByRole("row", { name: /^tables/ })).toHaveTextContent("tables149-5");
    const goals = screen.getByRole("table", { name: "The goal of the two plans" });
    expect(within(goals).getAllByRole("row")[1]).toHaveTextContent("2,2002,025-175");
  });

  it.each([
    [5_000_000_000, 5_000_000_004, "+4"],
    // A solver's rounding on the edge of the last decimal shown.
    [1234.5625, 1234.5624999999998, "the same"],
  ])("tells the goals %s and %s apart where they differ (review)", async (one, two, told) => {
    const summary = { ...planSummary(), objective: one };
    const fake = other(summary, PLAN_FINDINGS, { experiment_id: null }).answer(
      "GET /v1/runs/before/summary",
      { summary: { ...summary, objective: two }, findings: PLAN_FINDINGS, issues: [] },
    );
    await pick(fake);
    const goals = await screen.findByRole("table", { name: "The goal of the two plans" });
    expect(within(goals).getAllByRole("row")[1]).toHaveTextContent(told);
  });

  it("says what the other run was warned of", async () => {
    const warning = {
      code: "W212",
      severity: "warning",
      message: "The step is too long.",
      path: "",
    };
    const fake = other(lineSummary(), LINE_FINDINGS).answer("GET /v1/runs/before/summary", {
      summary: { ...lineSummary(), warnings: [warning] },
      findings: [],
      issues: [],
    });
    await pick(fake);
    const warnings = await screen.findByRole("region", { name: "Warnings of the other run" });
    expect(warnings).toHaveTextContent("The step is too long.");
  });

  it("says that a queue of the other run grows (review)", async () => {
    const text = "Work arrives at weld faster than it can be served.";
    const finding = { ...(LINE_FINDINGS[0] as Finding), rule: "unstable", text };
    const fake = other(lineSummary(), LINE_FINDINGS).answer("GET /v1/runs/before/summary", {
      summary: optionsSummary(),
      findings: [{ ...finding, scenario: "fast" }],
      issues: [],
    });
    await pick(fake);
    const grows = await screen.findByRole("region", { name: "What grows in the other run" });
    expect(within(grows).getByRole("listitem")).toHaveTextContent(`Option fast: ${text}`);
  });

  it("says that the other run found no plan (review)", async () => {
    const fake = other(planSummary(), PLAN_FINDINGS, { experiment_id: null }).answer(
      "GET /v1/runs/before/summary",
      {
        summary: { ...planSummary(), status: "infeasible", objective: null, variables: {} },
        findings: [],
        issues: [],
      },
    );
    await pick(fake);
    expect(await screen.findByText(/ found no plan, so there are no decisions/)).toBeVisible();
    expect(screen.queryByRole("table", { name: /^The decisions that differ/ })).toBeNull();
  });

  it("says that the other run was stopped, and that projects cannot be read (review)", async () => {
    const partial = { finished: 4, planned: 30 };
    const fake = other(lineSummary(), LINE_FINDINGS, { state: "cancelled", partial })
      .answer("GET /v1/runs/before/summary", {
        summary: { ...lineSummary(), partial: { finished: { default: 4 }, planned: 30 } },
        findings: [],
        issues: [],
      })
      .answer("GET /v1/projects", errorBody("E189", "The projects cannot be read."), 500);
    await pick(fake);
    expect(screen.getByRole("option", { name: /stopped early$/ })).toBeInTheDocument();
    expect(await screen.findByText(/4 of its 30 repeat runs/)).toBeVisible();
    expect(screen.getByText(/The projects cannot be read/)).toBeVisible();
  });

  it("sets two simulations side by side on the measures chosen", async () => {
    const before = lineSummary();
    const fake = other(lineSummary(), LINE_FINDINGS).answer("GET /v1/runs/before/summary", {
      summary: {
        ...before,
        scenarios: {
          default: {
            set: {},
            metrics: {
              "weld.wait.mean": { mean: 300, half_width: 30, unit: "s", n: 30 },
            },
          },
        },
      },
      findings: [],
      issues: [],
    });
    const { user } = await pick(fake);
    await screen.findByRole("table", { name: "The chosen measures of the two runs" });
    const table = screen.getByRole("table", { name: "The chosen measures of the two runs" });
    const row = within(table).getByRole("row", { name: /^weld: average wait/ });
    expect(row).toHaveTextContent("15.7 min ± 2.09 min5 min ± 0.5 min");
    expect(row).toHaveTextContent("-10.7 min the likely ranges are apart");
    await user.click(screen.getByText(/^Choose the measures/));
    await user.click(screen.getByRole("checkbox", { name: "weld: average wait" }));
    expect(within(table).queryByRole("row", { name: /^weld: average wait/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Close the comparison" }));
    expect(screen.getByRole("button", { name: "Compare with another run" })).toHaveFocus();
    expect(screen.queryByRole("table", { name: /^The chosen measures/ })).toBeNull();
  });

  it("sets the answers of two models solved once side by side (issue 604)", async () => {
    const answer = (depot: string) => ({
      model: "D",
      status: "feasible",
      depot,
      route: `${"stop ".repeat(100)}${depot}`,
      objective: 4,
      // Equal, though its keys come in another order.
      loads: depot === "east" ? { b: 2, a: 1 } : { a: 1, b: 2 },
      warnings: depot === "east" ? [STEP_WARNING] : [],
    });
    const fake = other(answer("west"), [], { experiment_id: null }).answer(
      "GET /v1/runs/before/summary",
      {
        summary: answer("east"),
        findings: [],
        issues: [],
      },
    );
    await pick(fake);
    const table = await screen.findByRole("table", { name: "The answers of the two runs" });
    expect(within(table).getByRole("row", { name: /^depot/ })).toHaveTextContent(
      "depotwesteastdiffers",
    );
    // Cut before they differ, and still said to differ.
    expect(within(table).getByRole("row", { name: /^route/ })).toHaveTextContent(/differs$/);
    expect(within(table).getByRole("row", { name: /^loads/ })).toHaveTextContent(/the same$/);
    expect(within(table).getByRole("row", { name: /^objective/ })).toHaveTextContent(/the same$/);
    expect(screen.getByRole("region", { name: "Warnings of the other run" })).toHaveTextContent(
      "The results depend on the step",
    );
  });

  it("says that the two may be of different builds (issue 1137)", async () => {
    const body = { summary: lineSummary(), findings: [], issues: [] };
    const made = { product_version: "0.2.0a3", code_sha256: "a", this_build: true };
    const fake = other(lineSummary(), [])
      .answer(`GET /v1/runs/${RID}/summary`, { ...body, made_by: made })
      .answer("GET /v1/runs/before/summary", {
        ...body,
        made_by: { product_version: "0.2.0a2", code_sha256: null, this_build: false },
      });
    const { go, user } = await pick(fake);
    expect(await screen.findByText(/not known to be of one build of Ithax/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /^Open .* to run it again$/ }));
    expect(go).toHaveBeenCalledWith({ screen: "results", projectId: "p1", runId: "before" });
  });

  it("says when another project has no run to compare with", async () => {
    const fake = other(lineSummary(), LINE_FINDINGS).answer("GET /v1/projects/p2/runs", []);
    const { user } = show(fake);
    await user.click(await screen.findByRole("button", { name: "Compare with another run" }));
    await screen.findByRole("option", { name: "Bakery" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Project" }), "p2");
    expect(await screen.findByText(/has no other finished run of a simulation/)).toBeVisible();
  });
});
