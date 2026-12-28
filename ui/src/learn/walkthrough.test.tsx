/**
 * Learn mode's walkthrough (spec 4 "Learn and Build modes"; AKS-124) on the Canvas of a
 * `process` model and in the Table view of a plan, and the answer Results show after the
 * exercise's run, against the fake service.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Model, Project, Template } from "../api/types";
import { CanvasScreen } from "../canvas/CanvasScreen";
import { ResultsScreen } from "../results/ResultsScreen";
import { SettingsProvider } from "../settings/SettingsContext";
import { settled } from "../test/canvas";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { errorBody, FakeService, SETTINGS } from "../test/fakes";
import { testActions } from "../test/projects";
import { aRun, lineSummary } from "../test/runs";
import { type Learning, LearnProvider, newLearning, useLearning } from "./LearnContext";
import { parseLesson } from "./lesson";
import { CHOOSE_FIRST, MAKE_THE_CHANGE, RUN_FIRST } from "./StepCard";

const PROJECT: Project = {
  id: PID,
  name: "Coffee shop queue",
  created: "2026-11-09T10:00:00Z",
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
const EDITS = `/v1/projects/${PID}/model/edits`;
const RUNS = `/v1/projects/${PID}/runs`;

function packageOf(id: string): { template: Template; learning: Learning } {
  const folder = join(__dirname, "..", "..", "..", "templates", id);
  const template = JSON.parse(readFileSync(join(folder, "template.json"), "utf8")) as Template;
  const lesson = parseLesson(readFileSync(join(folder, "lesson.md"), "utf8"));
  if (lesson === null) throw new Error(`${id}'s lesson does not read`);
  const model = JSON.parse(readFileSync(join(folder, "model.json"), "utf8")) as Model;
  return { template, learning: newLearning(PID, template, lesson, model) };
}

/** Shows the lesson's state, so a test can read what the context holds. */
function Probe() {
  const { learning } = useLearning();
  return (
    <output data-testid="probe">
      {learning === null
        ? "none"
        : `step ${learning.step} prediction ${learning.prediction} run ${learning.runId} predicted ${learning.predicted}`}{" "}
      {learning?.firstRun ? `first ${learning.firstRun} ${learning.firstOf}` : null}
    </output>
  );
}

/** A run of the coffee shop whose customers wait `wait` seconds on average. */
function shopRun(wait: number): unknown {
  const summary = lineSummary();
  const [option] = Object.values(summary.scenarios as Record<string, { metrics: object }>);
  if (option === undefined) throw new Error("the summary has an option");
  const estimate = { mean: wait, half_width: 1, unit: "s", n: 30 };
  option.metrics = { "till.wait.mean": estimate };
  return { summary, findings: [], issues: [] };
}

function renderLesson(model: Model, learning: Learning, host: string | null = null) {
  const fake = new FakeService();
  if (host !== null) fake.answer("GET /v1/system", { remote_host: host });
  const service = new ModelService(fake, { model, revision: 0 });
  fake.answer(`POST ${RUNS}`, { run_id: "r1" }, 202);
  const go = vi.fn();
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  const shown = (isOpen: boolean) => (
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <LearnProvider initial={learning}>
        {isOpen ? (
          <CanvasScreen client={client} project={PROJECT} toolbar={toolbar} onGo={go} />
        ) : null}
        <Probe />
      </LearnProvider>
    </SettingsProvider>
  );
  const { rerender } = render(shown(true));
  /** Goes to another screen, with the lesson still open. */
  const leave = () => rerender(shown(false));
  return { fake, service, go, toolbar, leave, user: userEvent.setup() };
}

function stepCard(): HTMLElement {
  const found = document.querySelector<HTMLElement>(".step-card");
  if (found === null) throw new Error("no step card");
  return found;
}

function block(id: string): HTMLElement | null {
  return document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"] .block`);
}

function coffeeTemplateModel(): Model {
  return coffeeShop();
}

describe("Learn mode on the Canvas", () => {
  it("plays each step, highlighting and selecting the block it names", async () => {
    const { learning } = packageOf("coffee_shop");
    const { user, toolbar } = renderLesson(coffeeTemplateModel(), learning);
    await settled(toolbar);
    const here = stepCard();
    expect(here).toHaveAccessibleName("Customers arrive");
    expect(within(here).getByText("Coffee shop queue · Step 1 of 5")).toBeVisible();
    expect(here).toHaveTextContent(/^.*Customers arrive at random, on average one every 2 minutes/);
    expect(within(here).getByRole("button", { name: "Back" })).toBeDisabled();
    await waitFor(() => expect(block("arrivals")).toHaveClass("block-learn"));
    expect(block("arrivals")).toHaveTextContent("Step 1 of 5");
    expect(block("till")).not.toHaveClass("block-learn");
    // The block is selected, so the side panel shows its settings.
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Id" })).toHaveValue("arrivals"),
    );

    await user.click(within(here).getByRole("button", { name: "Next" }));
    expect(stepCard()).toHaveAccessibleName("One till serves them");
    await waitFor(() => expect(block("till")).toHaveClass("block-learn"));
    expect(block("arrivals")).not.toHaveClass("block-learn");
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Id" })).toHaveValue("till"));
    const name = document
      .querySelector('.react-flow__node[data-id="till"]')
      ?.getAttribute("aria-label");
    expect(name).toContain("highlighted by the lesson, Step 2 of 5");

    await user.click(within(stepCard()).getByRole("button", { name: "Back" }));
    expect(stepCard()).toHaveAccessibleName("Customers arrive");
    await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
    await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
    expect(stepCard()).toHaveAccessibleName("Customers leave");
  });

  it("has the learner run the model as it is before the exercise (issue 598)", async () => {
    const { learning, template } = packageOf("coffee_shop");
    const { user, toolbar, fake, go } = renderLesson(coffeeTemplateModel(), {
      ...learning,
      step: 3,
    });
    await settled(toolbar);
    const here = stepCard();
    expect(here).toHaveAccessibleName("Run it");
    expect(document.querySelector(".block-learn")).toBeNull();
    const next = within(here).getByRole("button", { name: "Next" });
    expect(next).toHaveAccessibleDescription(RUN_FIRST);
    await user.click(next);
    expect(here).toHaveAccessibleName("Run it");

    fake.answer("GET /v1/runs/r1", aRun({ state: "running" }));
    await user.click(within(here).getByRole("button", { name: "Run the model" }));
    await waitFor(() => expect(within(here).getByRole("status")).toHaveTextContent("Running…"));
    expect(fake.requested("POST", RUNS)[0]?.body).toEqual({ experiment_id: template.experiment });
    // It stays beside the model, and one press is one run.
    expect(go).not.toHaveBeenCalled();
    await user.click(within(here).getByRole("button", { name: "Run it again" }));
    expect(fake.requested("POST", RUNS)).toHaveLength(1);
    expect(next).toHaveAttribute("aria-disabled", "true");

    fake.answer("GET /v1/runs/r1", aRun()).answer("GET /v1/runs/r1/summary", shopRun(268));
    await waitFor(
      () =>
        expect(within(here).getByRole("status")).toHaveTextContent(
          "Your run: Customers wait 4.47 min on average.",
        ),
      { timeout: 5000 },
    );
    await user.click(next);
    expect(stepCard()).toHaveAccessibleName("Exercise: open a second till");
  });

  it("plays a routing lesson, whose Run it names no part (issue 627)", async () => {
    const { learning } = packageOf("delivery_day");
    const { fake, toolbar, user } = renderLesson(learning.original, learning);
    await settled(toolbar);
    const ringed = () => document.querySelector(".learn-target")?.getAttribute("data-part");
    expect(ringed()).toBe("school");
    const next = () => within(stepCard()).getByRole("button", { name: "Next" });
    for (const part of ["van", "bakery", "kiosk", undefined]) {
      await user.click(next());
      expect(ringed()).toBe(part);
    }
    expect(stepCard()).toHaveAccessibleName("Run it");
    expect(stepCard()).not.toHaveTextContent(/no longer in the model/);
    await user.click(within(stepCard()).getByRole("button", { name: "Run the model" }));
    await waitFor(() => expect(fake.requested("POST", RUNS)).toHaveLength(1));
  });

  it("says when the first run ends without an answer, and lets it run again", async () => {
    const { learning } = packageOf("coffee_shop");
    const { user, toolbar, fake, go } = renderLesson(coffeeTemplateModel(), {
      ...learning,
      step: 3,
    });
    await settled(toolbar);
    fake.answer("GET /v1/runs/r1", aRun({ state: "failed" }));
    await user.click(within(stepCard()).getByRole("button", { name: "Run the model" }));
    await waitFor(() =>
      expect(within(stepCard()).getByRole("status")).toHaveTextContent("ended without an answer"),
    );
    expect(within(stepCard()).getByRole("button", { name: "Next" })).toHaveAccessibleDescription(
      RUN_FIRST,
    );
    await user.click(within(stepCard()).getByRole("button", { name: "See what happened" }));
    expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: PID, runId: "r1" });
    await user.click(within(stepCard()).getByRole("button", { name: "Run it again" }));
    await waitFor(() => expect(fake.requested("POST", RUNS)).toHaveLength(2));
  });

  it("says that a model the learner has changed is run as it is", async () => {
    const { learning } = packageOf("coffee_shop");
    const model = coffeeTemplateModel();
    model.parameters = { tills: { value: 2, type: "integer", min: 1, max: 5 } };
    const { toolbar } = renderLesson(model, { ...learning, step: 3 });
    await settled(toolbar);
    expect(within(stepCard()).getByText(/already has the exercise's change/)).toBeVisible();
  });

  it("says that a version of the learner's own is run, by what the model was at its start", async () => {
    const { learning } = packageOf("coffee_shop");
    const own = structuredClone(learning.original);
    const till = own.components?.find((each) => each.id === "till");
    if (till === undefined) throw new Error("no till");
    till.params = { ...till.params, service: { dist: "constant", value: "1 min" } };
    const { toolbar } = renderLesson(own, { ...learning, step: 3 });
    await settled(toolbar);
    expect(within(stepCard()).getByText(/of your version of it/)).toBeVisible();
    // A run of the lesson's own model stays that after an edit.
    cleanup();
    document.body.replaceChildren();
    const again = renderLesson(own, { ...learning, step: 3, firstRun: "r1" });
    again.fake.answer("GET /v1/runs/r1", aRun()).answer("GET /v1/runs/r1/summary", shopRun(268));
    await settled(again.toolbar);
    await waitFor(() => expect(stepCard()).toHaveTextContent("Your run: Customers wait"));
    expect(stepCard()).not.toHaveTextContent("of your version of it");
  });

  it("takes a refused summary, and a run that is gone, as an end without an answer", async () => {
    const { learning } = packageOf("coffee_shop");
    for (const isGone of [false, true]) {
      const { fake, toolbar, user } = renderLesson(coffeeTemplateModel(), { ...learning, step: 3 });
      const missing = errorBody("E185", "There is no such run.");
      fake
        .answer("GET /v1/runs/r1", isGone ? missing : aRun(), isGone ? 404 : 200)
        .answer("GET /v1/runs/r1/summary", missing, 404);
      await settled(toolbar);
      await user.click(within(stepCard()).getByRole("button", { name: "Run the model" }));
      await waitFor(() =>
        expect(within(stepCard()).getByRole("status")).toHaveTextContent("without an answer"),
      );
      const again = within(stepCard()).getByRole("button", { name: "Run it again" });
      expect(again).not.toHaveAttribute("aria-disabled");
      cleanup();
      document.body.replaceChildren();
    }
  });

  it("moves the focus to Next when the answer takes the place of Run", async () => {
    const { learning } = packageOf("coffee_shop");
    const { fake, toolbar, user } = renderLesson(coffeeTemplateModel(), { ...learning, step: 3 });
    fake.answer("GET /v1/runs/r1", aRun()).answer("GET /v1/runs/r1/summary", shopRun(268));
    await settled(toolbar);
    within(stepCard()).getByRole("button", { name: "Run the model" }).focus();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(stepCard()).toHaveTextContent("Your run: Customers wait"));
    expect(within(stepCard()).queryByRole("button", { name: /^Run/ })).toBeNull();
    expect(within(stepCard()).getByRole("button", { name: "Next" })).toHaveFocus();
  });

  it("leaves the focus alone when the learner comes back to an answer", async () => {
    const { learning } = packageOf("coffee_shop");
    const { fake, toolbar } = renderLesson(coffeeTemplateModel(), {
      ...learning,
      step: 3,
      firstRun: "r1",
    });
    fake.answer("GET /v1/runs/r1", aRun()).answer("GET /v1/runs/r1/summary", shopRun(268));
    await settled(toolbar);
    await waitFor(() => expect(stepCard()).toHaveTextContent("Your run: Customers wait"));
    expect(within(stepCard()).getByRole("button", { name: "Next" })).not.toHaveFocus();
  });

  it("keeps a run, and which model it had, when the card is gone before the answer", async () => {
    const { learning } = packageOf("coffee_shop");
    const model = structuredClone(learning.original);
    model.parameters = { tills: { value: 2, type: "integer", min: 1, max: 5 } };
    const { fake, toolbar, user, leave } = renderLesson(model, { ...learning, step: 3 });
    const release = fake.hold(`POST ${RUNS}`);
    await settled(toolbar);
    await user.click(within(stepCard()).getByRole("button", { name: "Run the model" }));
    leave();
    release();
    await waitFor(() =>
      expect(screen.getByTestId("probe")).toHaveTextContent("first r1 exercised"),
    );
  });

  it("offers the first run again once the model is no longer the version that ran", async () => {
    const { learning } = packageOf("coffee_shop");
    const firstModel = structuredClone(learning.original);
    firstModel.parameters = { tills: { value: 2, type: "integer", min: 1, max: 5 } };
    const ran = {
      ...learning,
      step: 3,
      firstRun: "r1",
      firstOf: "exercised" as const,
      firstModel,
    };
    const { fake, toolbar } = renderLesson(learning.original, ran);
    fake.answer("GET /v1/runs/r1", aRun()).answer("GET /v1/runs/r1/summary", shopRun(14.6));
    await settled(toolbar);
    await waitFor(() => expect(stepCard()).toHaveTextContent("Your run: Customers wait"));
    expect(within(stepCard()).getByRole("button", { name: "Run it again" })).toBeVisible();
    expect(within(stepCard()).getByRole("button", { name: "Next" })).not.toHaveAttribute(
      "aria-disabled",
    );
  });

  it("offers no first run again once the exercise's change is made", async () => {
    const { learning } = packageOf("coffee_shop");
    const firstModel = structuredClone(learning.original);
    firstModel.parameters = { tills: { value: 3, type: "integer", min: 1, max: 5 } };
    const model = structuredClone(learning.original);
    model.parameters = { tills: { value: 2, type: "integer", min: 1, max: 5 } };
    const ran = { ...learning, step: 3, firstRun: "r1", firstOf: "own" as const, firstModel };
    const { fake, toolbar } = renderLesson(model, ran);
    fake.answer("GET /v1/runs/r1", aRun()).answer("GET /v1/runs/r1/summary", shopRun(14.6));
    await settled(toolbar);
    await waitFor(() => expect(stepCard()).toHaveTextContent("Your run: Customers wait"));
    expect(within(stepCard()).queryByRole("button", { name: "Run it again" })).toBeNull();
  });

  it("opens the panel at the setting a step is about, and folds the name and place", async () => {
    const { learning } = packageOf("coffee_shop");
    const seen = vi.fn();
    const scroll = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function () {
      seen(this.closest("[data-setting]")?.getAttribute("data-setting"));
    };
    try {
      const { toolbar, user } = renderLesson(coffeeTemplateModel(), learning);
      await settled(toolbar);
      await waitFor(() => expect(seen).toHaveBeenCalledWith("interarrival"));
      const folded = () => screen.getByText("Name and place").closest("details");
      expect(folded()).not.toHaveAttribute("open");
      // Once for each step, though its block is chosen again.
      const times = seen.mock.calls.length;
      for (const id of ["till", "arrivals"]) {
        fireEvent.click(block(id) as HTMLElement);
        await waitFor(() => expect(document.querySelector("#block-id")).toHaveValue(id));
      }
      expect(seen.mock.calls).toHaveLength(times);
      // F2 renames, and unfolds what it needs.
      block("arrivals")?.closest<HTMLElement>(".react-flow__node")?.focus();
      await user.keyboard("{F2}");
      await waitFor(() => expect(document.querySelector("#block-id")).toHaveFocus());
      expect(folded()).toHaveAttribute("open");
      // Under its new id the block is still the step's: its field and the focus stay.
      for (const name of ["people", "customers"]) {
        await user.clear(document.querySelector("#block-id") as Element);
        await user.keyboard(`${name}{Enter}`);
        await waitFor(() => expect(block(name)).not.toBeNull());
        await waitFor(() => expect(document.querySelector("#block-id")).toHaveValue(name));
        expect(document.querySelector("#block-id")).toHaveFocus();
        expect(folded()).toHaveAttribute("open");
      }
      await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
      await waitFor(() => expect(seen).toHaveBeenCalledWith("service"));
      // The focus stays on the card.
      expect(within(stepCard()).getByRole("button", { name: "Next" })).toHaveFocus();
      // The last step names no setting.
      await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
      await waitFor(() => expect(block("exit")).toHaveClass("block-learn"));
      await waitFor(() => expect(folded()).toBeNull());
    } finally {
      Element.prototype.scrollIntoView = scroll;
    }
  });

  it("selects the step's block again on the way back from Run it", async () => {
    const { learning } = packageOf("coffee_shop");
    const { toolbar, user } = renderLesson(coffeeTemplateModel(), { ...learning, step: 2 });
    await settled(toolbar);
    const id = () => screen.getByRole("textbox", { name: "Id" });
    await waitFor(() => expect(id()).toHaveValue("exit"));
    await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
    const till = block("till");
    if (till === null) throw new Error("no till");
    fireEvent.click(till);
    await waitFor(() => expect(id()).toHaveValue("till"));
    await user.click(within(stepCard()).getByRole("button", { name: "Back" }));
    await waitFor(() => expect(id()).toHaveValue("exit"));
  });

  it("runs the exercise on the host that is chosen beside Run (review)", async () => {
    const { learning, template } = packageOf("coffee_shop");
    const { user, toolbar, fake } = renderLesson(
      {
        ...coffeeTemplateModel(),
        parameters: { tills: { value: 2, type: "integer", min: 1, max: 5 } },
      },
      { ...learning, step: 4, prediction: 1 },
      "me@build-1",
    );
    await settled(toolbar);
    await user.click(within(toolbar).getByRole("button", { name: "Run options" }));
    await user.selectOptions(
      await within(toolbar).findByRole("combobox", { name: "Run on" }),
      "remote",
    );
    await user.click(within(stepCard()).getByRole("button", { name: "Run the exercise" }));
    await waitFor(() =>
      expect(fake.requested("POST", RUNS)[0]?.body).toEqual({
        experiment_id: template.experiment,
        target: "remote",
      }),
    );
  });

  it("runs the exercise: the change by its edits, a prediction, then the template's experiment", async () => {
    const { learning } = packageOf("coffee_shop");
    const { user, toolbar, fake, go } = renderLesson(coffeeTemplateModel(), {
      ...learning,
      step: 4,
    });
    await settled(toolbar);
    const here = stepCard();
    expect(within(here).getByText("Coffee shop queue · Step 5 of 5 · Try it")).toBeVisible();
    expect(here).toHaveTextContent("Set the parameter tills to 2");
    expect(within(here).getByText("tills", { selector: "p code" })).toBeVisible();
    expect(within(here).getByRole("list", { name: "The change" })).toHaveTextContent(
      "tills: 1 → 2",
    );
    // The edit's own form stays in reach, as the place's tooltip (issue 264).
    expect(within(here).getByText("tills", { selector: "li strong" })).toHaveAttribute(
      "title",
      "tills",
    );
    const run = within(here).getByRole("button", { name: "Run the exercise" });
    expect(run).toHaveAttribute("aria-disabled", "true");
    expect(run).toHaveAccessibleDescription(MAKE_THE_CHANGE);
    // The right choice is not marked before the run.
    const choices = within(here).getByRole("group", { name: "What do you think will happen?" });
    expect(within(choices).getAllByRole("radio")).toHaveLength(3);
    expect(here).not.toHaveTextContent("right");
    await user.click(run);
    expect(fake.requested("POST", RUNS)).toHaveLength(0);

    await user.click(within(here).getByRole("button", { name: "Make the change" }));
    await settled(toolbar);
    expect(fake.requested("POST", EDITS).map((request) => request.body)).toEqual([
      { edits: [{ edit: "set_parameter", id: "tills", value: 2 }], base_revision: 0 },
    ]);
    expect(within(stepCard()).getByRole("status")).toHaveTextContent("The change is made.");
    expect(within(stepCard()).getByRole("list", { name: "The change" })).toHaveTextContent(
      "tills: 2 → 2",
    );
    expect(run).toHaveAccessibleDescription(CHOOSE_FIRST);
    await user.click(within(choices).getByRole("radio", { name: /far less than half/ }));
    expect(run).not.toHaveAttribute("aria-disabled");
    await user.click(run);
    await waitFor(() =>
      expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: PID, runId: "r1" }),
    );
    expect(fake.requested("POST", RUNS)[0]?.body).toEqual({ experiment_id: "base" });
    expect(screen.getByTestId("probe")).toHaveTextContent("step 4 prediction 1 run r1 predicted 1");
  });

  it("counts a change made by hand, and an undo takes it back", async () => {
    const { learning } = packageOf("coffee_shop");
    const model = coffeeTemplateModel();
    model.parameters = { tills: { value: 2, type: "integer", min: 1, max: 5 } };
    const { toolbar, fake } = renderLesson(model, { ...learning, step: 4 });
    await settled(toolbar);
    expect(within(stepCard()).getByRole("status")).toHaveTextContent("The change is made.");
    expect(within(stepCard()).queryByRole("button", { name: "Make the change" })).toBeNull();
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
  });

  it("takes the change back with an undo, and Exit lesson ends the lesson", async () => {
    const { learning } = packageOf("coffee_shop");
    const { user, toolbar } = renderLesson(coffeeTemplateModel(), { ...learning, step: 4 });
    await settled(toolbar);
    await user.click(within(stepCard()).getByRole("button", { name: "Make the change" }));
    await settled(toolbar);
    expect(within(stepCard()).getByRole("status")).toHaveTextContent("The change is made.");
    await user.click(within(toolbar).getByRole("button", { name: /^Undo/ }));
    await settled(toolbar);
    expect(within(stepCard()).getByRole("button", { name: "Make the change" })).toBeVisible();
    expect(
      within(stepCard()).getByRole("button", { name: "Run the exercise" }),
    ).toHaveAccessibleDescription(MAKE_THE_CHANGE);
    await user.click(screen.getByRole("button", { name: "Exit lesson" }));
    expect(screen.getByTestId("probe")).toHaveTextContent("none");
    expect(document.querySelector(".step-card")).toBeNull();
    expect(document.querySelector(".block-learn")).toBeNull();
  });

  it("says when the step's block is no longer in the model", async () => {
    const { learning } = packageOf("coffee_shop");
    const model = coffeeTemplateModel();
    model.components = (model.components ?? []).filter((item) => item.id !== "arrivals");
    const { toolbar } = renderLesson(model, learning);
    await settled(toolbar);
    expect(within(stepCard()).getByRole("status")).toHaveTextContent(
      "This step's block, arrivals, is no longer in the model.",
    );
    expect(within(stepCard()).getByRole("button", { name: "Next" })).toBeEnabled();
  });

  it("makes no change while a write awaits its answer, and says so", async () => {
    const { learning } = packageOf("coffee_shop");
    const { user, toolbar, fake } = renderLesson(coffeeTemplateModel(), { ...learning, step: 4 });
    await settled(toolbar);
    const release = fake.holdWrites();
    await user.click(within(stepCard()).getByRole("button", { name: "Make the change" }));
    await waitFor(() => expect(fake.held).toBe(1));
    await user.click(within(stepCard()).getByRole("button", { name: "Make the change" }));
    expect(within(stepCard()).getByText(/the canvas was saving/)).toBeVisible();
    release();
    await settled(toolbar);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
  });

  it("counts an edit it cannot read once Make the change was accepted", async () => {
    const { learning, template } = packageOf("coffee_shop");
    const labelled: Learning = {
      ...learning,
      step: 4,
      template: {
        ...template,
        exercise: { edits: [{ edit: "set_label", id: "till", label: "Till" }] },
      },
    };
    const { user, toolbar } = renderLesson(coffeeTemplateModel(), labelled);
    await settled(toolbar);
    expect(within(stepCard()).getByRole("list", { name: "The change" })).toHaveTextContent(
      "set_label",
    );
    await user.click(within(stepCard()).getByRole("button", { name: "Make the change" }));
    await waitFor(() =>
      expect(within(stepCard()).getByRole("status")).toHaveTextContent("The change is made."),
    );
  });
});

function productMix(): Model {
  return JSON.parse(
    readFileSync(
      join(__dirname, "..", "..", "..", "templates", "product_mix", "model.json"),
      "utf8",
    ),
  ) as Model;
}

describe("Learn mode on a plan", () => {
  it("rings the decision, the goal and the limit each step names, in the Table view", async () => {
    const { learning } = packageOf("product_mix");
    const { user, toolbar } = renderLesson(productMix(), learning);
    await settled(toolbar);
    const row = (name: string) =>
      screen.getByRole("textbox", { name }).closest("tr") as HTMLElement;
    expect(stepCard()).toHaveAccessibleName(learning.lesson.steps[0]?.heading ?? "");
    expect(row("Name of decision 1")).toHaveClass("learn-target");
    expect(row("Name of decision 2")).not.toHaveClass("learn-target");
    // The Diagram view: the next step brings the Table view back.
    await user.click(screen.getByRole("button", { name: "Diagram" }));
    await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
    expect(screen.getByRole("button", { name: "Table" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("region", { name: /Goal/ })).toHaveClass("learn-target");
    await user.click(within(stepCard()).getByRole("button", { name: "Next" }));
    expect(row("Name of limit 1")).toHaveClass("learn-target");
    expect(screen.getByRole("region", { name: /Goal/ })).not.toHaveClass("learn-target");
  });

  it("runs the plan's exercise with no experiment", async () => {
    const { learning } = packageOf("product_mix");
    const exercise = learning.lesson.steps.length + 1;
    const { user, toolbar, fake, go } = renderLesson(productMix(), { ...learning, step: exercise });
    await settled(toolbar);
    expect(within(stepCard()).getByRole("list", { name: "The change" })).toHaveTextContent(
      "objective coefficient of tables: 80 → 100",
    );
    await user.click(within(stepCard()).getByRole("button", { name: "Make the change" }));
    await settled(toolbar);
    expect(fake.requested("POST", EDITS)[0]?.body).toEqual({
      edits: [{ edit: "set_path", path: "/objective/linear/tables", value: 100 }],
      base_revision: 0,
    });
    await user.click(within(stepCard()).getAllByRole("radio")[0] as HTMLElement);
    await user.click(within(stepCard()).getByRole("button", { name: "Run the exercise" }));
    await waitFor(() =>
      expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: PID, runId: "r1" }),
    );
    expect(fake.requested("POST", RUNS)[0]?.body).toEqual({});
  });

  it("says when the step's part of the plan is gone", async () => {
    const { learning } = packageOf("product_mix");
    const model = productMix();
    model.variables = [];
    const { toolbar } = renderLesson(model, learning);
    await settled(toolbar);
    expect(within(stepCard()).getByRole("status")).toHaveTextContent(
      "This step's part of the plan, chairs, is no longer in the model.",
    );
  });
});

describe("Results of the exercise's run", () => {
  function renderResults(
    learning: Learning | null,
    rid = "r1",
    summaries: Record<string, unknown> = {},
  ) {
    const fake = new FakeService()
      .answer(`GET /v1/runs/${rid}`, aRun({ run_id: rid }))
      .answer(`GET /v1/runs/${rid}/summary`, { summary: lineSummary(), findings: [], issues: [] })
      .answer(`GET /v1/runs/${rid}/tables/replications`, [])
      .answer(`GET /v1/runs/${rid}/tables/timeseries`, []);
    for (const [id, summary] of Object.entries(summaries)) {
      fake
        .answer(`GET /v1/runs/${id}`, aRun({ run_id: id }))
        .answer(`GET /v1/runs/${id}/summary`, summary);
    }
    const go = vi.fn();
    const lesson = vi.fn();
    const client = fake.client();
    const { unmount } = render(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <LearnProvider initial={learning}>
          <ResultsScreen
            client={client}
            projects={testActions(client, { lesson })}
            project={PROJECT}
            runId={rid}
            onGo={go}
          />
          <Probe />
        </LearnProvider>
      </SettingsProvider>,
    );
    return { go, fake, lesson, leave: unmount, user: userEvent.setup() };
  }

  it("shows the prediction, that it is right, and the explanation, first", async () => {
    const { learning } = packageOf("coffee_shop");
    // The choice picked when the run started, not one picked since.
    const { go, user } = renderResults({
      ...learning,
      step: 4,
      prediction: 0,
      runId: "r1",
      predicted: 1,
    });
    const answer = await screen.findByRole("region", { name: "Exercise: open a second till" });
    expect(answer).toHaveTextContent(
      "You predicted: The wait falls to about a quarter of a minute, far less than half.",
    );
    expect(answer).toHaveTextContent("That is right.");
    expect(answer).toHaveTextContent(/Two tills are each busy 37.5% of the time/);
    // Above the headline card.
    const headline = document.querySelector(".headline-card") as Element;
    expect(
      answer.compareDocumentPosition(headline) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    // The lesson that follows is not one this service has.
    expect(within(answer).queryByRole("button", { name: /^Next lesson/ })).toBeNull();
    await user.click(within(answer).getByRole("button", { name: "Try another lesson" }));
    expect(go).toHaveBeenCalledWith({ screen: "home", projectId: null });
    expect(screen.getByTestId("probe")).toHaveTextContent("none");
  });

  it("ends the lesson and opens the model to change it (issue 598)", async () => {
    const { learning } = packageOf("coffee_shop");
    const { go, user } = renderResults({ ...learning, step: 4, runId: "r1", predicted: 1 });
    await user.click(await screen.findByRole("button", { name: "Change it yourself" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: PID });
    expect(screen.getByTestId("probe")).toHaveTextContent("none");
  });

  it("leads on to the lesson the template names, and lets go of this one (issue 598)", async () => {
    const { learning } = packageOf("coffee_shop");
    const after = packageOf("how_many_machines");
    const text = readFileSync(
      join(__dirname, "..", "..", "..", "templates", "how_many_machines", "lesson.md"),
      "utf8",
    );
    const { fake, lesson, user } = renderResults({
      ...learning,
      step: 4,
      runId: "r1",
      predicted: 1,
    });
    fake
      .answer("GET /v1/templates/how_many_machines", {
        template: after.template,
        lesson: text,
        expected: [],
        model: after.learning.original,
      })
      .answer("GET /v1/projects", [])
      .answer("POST /v1/projects", { ...PROJECT, id: "p2" }, 201);
    const next = await screen.findByRole("button", { name: "Next lesson: How many machines?" });
    await user.click(next);
    await waitFor(() => expect(lesson).toHaveBeenCalledTimes(1));
    expect(fake.requested("POST", "/v1/projects")[0]?.body).toEqual({
      name: "How many machines?",
      template: "how_many_machines",
    });
    expect(lesson.mock.calls[0]?.[0]).toMatchObject({ id: "p2" });
    expect(lesson.mock.calls[0]?.slice(3)).toEqual([0, PID]);
  });

  it("starts no next lesson once Results was left before its answer (issue 598)", async () => {
    const { learning } = packageOf("coffee_shop");
    const done = { ...learning, step: 4, runId: "r1", predicted: 1 };
    const { fake, lesson, user, leave } = renderResults(done);
    const { template, learning: following } = packageOf("how_many_machines");
    fake.answer("GET /v1/templates/how_many_machines", {
      template,
      lesson: readFileSync(
        join(__dirname, "..", "..", "..", "templates", "how_many_machines", "lesson.md"),
        "utf8",
      ),
      expected: [],
      model: following.original,
    });
    const next = await screen.findByRole("button", { name: "Next lesson: How many machines?" });
    const release = fake.hold("GET /v1/templates/how_many_machines");
    await user.click(next);
    await waitFor(() => expect(fake.heldOn("GET /v1/templates/how_many_machines")).toBe(1));
    leave();
    release();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(fake.requested("POST", "/v1/projects")).toHaveLength(0);
    expect(lesson).not.toHaveBeenCalled();
  });

  it("shows the key measure before and after, from the two runs (issue 598)", async () => {
    const { learning } = packageOf("coffee_shop");
    const exercised = { ...learning, step: 4, prediction: 1, runId: "r1", predicted: 1 };
    renderResults({ ...exercised, firstRun: "r0" }, "r1", { r0: shopRun(268), r1: shopRun(14.6) });
    const answer = await screen.findByRole("region", { name: "Exercise: open a second till" });
    await waitFor(() =>
      expect(
        within(answer)
          .getAllByRole("definition")
          .map((each) => each.textContent),
      ).toEqual([
        "Customers wait 4.47 min on average.",
        "Customers wait 14.6 s on average.",
        "-4.22 min",
      ]),
    );
    expect(answer).toHaveTextContent("From your two runs.");
  });

  it.each([
    ["own", "of your own version of the model"],
    ["exercised", "The first already had the exercise's change."],
  ] as const)("says that the first run was of another model (%s)", async (firstOf, words) => {
    const { learning } = packageOf("coffee_shop");
    const exercised = { ...learning, step: 4, prediction: 1, runId: "r1", predicted: 1, firstOf };
    renderResults({ ...exercised, firstRun: "r0" }, "r1", { r0: shopRun(268), r1: shopRun(14.6) });
    await waitFor(() => expect(document.querySelector(".lesson-result")).toHaveTextContent(words));
  });

  it("shows the exercise's value alone where the first run is gone", async () => {
    const { learning } = packageOf("coffee_shop");
    const exercised = { ...learning, step: 4, prediction: 1, runId: "r1", predicted: 1 };
    const { fake } = renderResults({ ...exercised, firstRun: "r9" }, "r1", { r1: shopRun(14.6) });
    const answer = await screen.findByRole("region", { name: "Exercise: open a second till" });
    await waitFor(() => expect(fake.requested("GET", "/v1/runs/r9")).toHaveLength(1));
    await act(async () => undefined);
    expect(
      within(answer)
        .getAllByRole("definition")
        .map((each) => each.textContent),
    ).toEqual(["Customers wait 14.6 s on average."]);
    expect(answer).not.toHaveTextContent("From your two runs.");
  });

  it("names the right choice after a wrong prediction", async () => {
    const { learning } = packageOf("coffee_shop");
    renderResults({ ...learning, step: 4, prediction: 0, runId: "r1", predicted: 0 });
    const answer = await screen.findByRole("region", { name: "Exercise: open a second till" });
    expect(answer).toHaveTextContent("You predicted: The wait halves, to about 2.2 minutes.");
    expect(answer).toHaveTextContent(
      "The right answer: The wait falls to about a quarter of a minute, far less than half.",
    );
  });

  it("shows no answer for another run, or with no lesson", async () => {
    const { learning } = packageOf("coffee_shop");
    renderResults({ ...learning, step: 4, prediction: 1, runId: "r0", predicted: 1 });
    await waitFor(() => expect(document.querySelector(".headline-card")).not.toBeNull());
    expect(document.querySelector(".lesson-result")).toBeNull();
  });
});
