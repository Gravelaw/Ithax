/** "Your numbers" against the fake service (spec 3 "Screens"; spec 4 "Build mode"; issue 599). */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Issue, Model, Project } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { ModelService, PID } from "../test/fakeModel";
import { errorBody, FakeService, SETTINGS } from "../test/fakes";
import { NO_FILE, NumbersScreen, PLACE_GONE } from "./NumbersScreen";

const EDITS = `/v1/projects/${PID}/model/edits`;
const RUNS = `/v1/projects/${PID}/runs`;
const EVERY = "A customer arrives every …";
const SERVING = "Serving one customer takes …";
const TILLS = "… tills are open";

const projectOf = (template: string | null): Project => ({
  id: PID,
  name: "Mine",
  created: "2026-12-27T10:00:00Z",
  layout_version: 1,
  model_revision: 0,
  path: "/p1",
  available: true,
  opened: null,
  template,
  lesson_step: null,
  edited: null,
  problem: null,
});

function read(id: string, name: string) {
  const path = join(__dirname, "..", "..", "..", "templates", id, name);
  return JSON.parse(readFileSync(path, "utf8"));
}

function show(
  id: string,
  {
    model = read(id, "model.json"),
    validate,
    hasFile = false,
  }: { model?: Model; validate?: (model: Model) => Issue[]; hasFile?: boolean } = {},
) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model, ...(validate && { validate }) });
  fake
    .answer(`GET /v1/templates/${id}`, {
      template: read(id, "template.json"),
      lesson: "",
      expected: [],
      model: read(id, "model.json"),
    })
    .answer(`POST ${RUNS}`, { run_id: "r1" }, 202);
  const go = vi.fn();
  const fill = vi.fn();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  const client = fake.client();
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <NumbersScreen
        client={client}
        project={projectOf(id)}
        toolbar={toolbar}
        onGo={go}
        hasFile={hasFile}
        onFill={fill}
      />
    </SettingsProvider>,
  );
  return { fake, service, go, fill, toolbar, user: userEvent.setup() };
}

const settled = (toolbar: HTMLElement) =>
  waitFor(() => {
    expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved");
    expect(screen.queryByText("Checking…")).toBeNull();
  });
const field = (name: string) => screen.findByRole("textbox", { name });

describe("Your numbers", () => {
  it("lists each number as a sentence, with its field, unit and help", async () => {
    show("coffee_shop");
    expect(await field(EVERY)).toHaveValue("2");
    expect(screen.getByRole("combobox", { name: `Unit of: ${EVERY}` })).toHaveValue("min");
    expect(await field(SERVING)).toHaveValue("1.5");
    expect(await field(TILLS)).toHaveValue("1");
    expect(screen.queryByRole("combobox", { name: `Unit of: ${TILLS}` })).toBeNull();
    expect(await field(EVERY)).toHaveAccessibleDescription(/30 an hour is one every 2 minutes/);
    expect(screen.getByRole("heading", { name: "Your numbers", level: 2 })).toHaveFocus();
    // Only the two times can come from a file.
    expect(screen.getAllByRole("button", { name: /^Use my data for/ })).toHaveLength(2);
  });

  it("saves each number as one edit, those typed fast in turn", async () => {
    const { fake, service, toolbar, user } = show("coffee_shop");
    await user.clear(await field(EVERY));
    await user.keyboard("3");
    await user.clear(await field(TILLS));
    await user.keyboard("2{Enter}");
    await settled(toolbar);
    expect(
      fake.requested("POST", EDITS).map(({ body }) => (body as { edits: unknown }).edits),
    ).toEqual([
      [{ edit: "set_setting", id: "arrivals", path: "/interarrival/mean", value: "3 min" }],
      [{ edit: "set_parameter", id: "tills", value: 2 }],
    ]);
    await user.selectOptions(screen.getByRole("combobox", { name: `Unit of: ${EVERY}` }), "h");
    await settled(toolbar);
    expect(service.model.components?.[0]?.params?.interarrival).toEqual({
      dist: "exponential",
      mean: "3 h",
    });
    expect(
      within(toolbar).getByRole("button", { name: /^Undo: A customer arrives every 3 h/ }),
    ).toBeVisible();
  });

  it("runs the template's experiment, once the number just typed is saved", async () => {
    const { fake, go, user } = show("coffee_shop");
    await user.clear(await field(TILLS));
    await user.keyboard("2");
    await user.click(screen.getByRole("button", { name: "Run" }));
    await waitFor(() =>
      expect(go).toHaveBeenCalledWith({ screen: "monitor", projectId: PID, runId: "r1" }),
    );
    expect(fake.requested("POST", RUNS)).toHaveLength(1);
    expect(fake.requested("POST", RUNS)[0]?.body).toMatchObject({ experiment_id: "base" });
    const sent = fake.requests.map(({ method, path }) => `${method} ${path}`);
    expect(sent.indexOf(`POST ${EDITS}`)).toBeLessThan(sent.indexOf(`POST ${RUNS}`));
  });

  it("does not run when the number just typed was refused", async () => {
    const { fake, user, toolbar } = show("coffee_shop");
    await field(TILLS);
    fake.answer(`POST ${EDITS}`, errorBody("E180", "It cannot be set."), 400);
    await user.clear(await field(TILLS));
    await user.keyboard("2");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect((await screen.findAllByText(/It cannot be set/)).length).toBeGreaterThan(0);
    await settled(toolbar);
    expect(fake.requested("POST", RUNS)).toHaveLength(0);
  });

  it("runs though an older number was not saved, once the one just typed is", async () => {
    const { fake, service, user, toolbar } = show("coffee_shop");
    await field(TILLS);
    fake.answer(`POST ${EDITS}`, errorBody("E180", "It cannot be set."), 400);
    await user.clear(await field(TILLS));
    await user.keyboard("2{Enter}");
    expect((await screen.findAllByText(/It cannot be set/)).length).toBeGreaterThan(0);
    await settled(toolbar);
    fake.on(`POST ${EDITS}`, (body) => service.edits(body as Parameters<typeof service.edits>[0]));
    await user.clear(await field(EVERY));
    await user.keyboard("3");
    await user.click(screen.getByRole("button", { name: "Run" }));
    await waitFor(() => expect(fake.requested("POST", RUNS)).toHaveLength(1));
  });

  it("takes a unit picked, and Use my data pressed, right after a number is typed", async () => {
    const { fake, fill, service, toolbar, user } = show("coffee_shop");
    await user.clear(await field(EVERY));
    const release = fake.hold(`POST ${EDITS}`);
    await user.keyboard("3");
    await user.selectOptions(screen.getByRole("combobox", { name: `Unit of: ${EVERY}` }), "h");
    await user.click(screen.getByRole("button", { name: `Use my data for: ${SERVING}` }));
    expect(fill).toHaveBeenCalledTimes(1);
    release();
    await waitFor(() =>
      expect(service.model.components?.[0]?.params?.interarrival).toEqual({
        dist: "exponential",
        mean: "3 h",
      }),
    );
    await settled(toolbar);
    expect(screen.getByRole("combobox", { name: `Unit of: ${EVERY}` })).toHaveValue("h");
  });

  it("starts one run however often Run is pressed", async () => {
    const { fake, user } = show("coffee_shop");
    await field(EVERY);
    const release = fake.hold(`POST ${RUNS}`);
    fake.answer(`POST ${RUNS}`, errorBody("E189", "The disk is full."), 400);
    const run = screen.getByRole("button", { name: "Run" });
    await user.click(run);
    await user.click(run);
    release();
    expect(await screen.findByText(/The disk is full/)).toBeVisible();
    expect(fake.requested("POST", RUNS)).toHaveLength(1);
  });

  it("says what is wrong with a number beside its field, and waits to run", async () => {
    const validate = (model: Model): Issue[] =>
      model.parameters?.tills?.value === 9
        ? [
            {
              code: "E151",
              severity: "error",
              component: null,
              path: "/parameters/tills/value",
              message: "The value is above the maximum.",
              hint: "",
            },
          ]
        : [];
    const { fake, user } = show("coffee_shop", { validate });
    await user.clear(await field(TILLS));
    await user.keyboard("9");
    await user.click(screen.getByRole("button", { name: "Run" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: TILLS })).toBeInvalid());
    expect(screen.getByRole("button", { name: "Run" })).toHaveAccessibleDescription(/1 error/);
    expect(fake.requested("POST", RUNS)).toHaveLength(0);
  });

  it("asks for the file of the first number that takes one, when told of a file", async () => {
    const { fill } = show("coffee_shop", { hasFile: true });
    await waitFor(() =>
      expect(fill).toHaveBeenCalledWith({ key: "arrivals/interarrival", label: EVERY }),
    );
  });

  it("says so when no number can come from a file", async () => {
    const { fill } = show("product_mix", { hasFile: true });
    expect(await screen.findByText(NO_FILE)).toBeVisible();
    expect(fill).toHaveBeenCalledWith(null);
    expect(screen.queryByRole("button", { name: /^Use my data/ })).toBeNull();
    expect(await field("A chair earns £…")).toHaveValue("45");
  });

  it("shows a fitted distribution in words, and a place that is gone without a field", async () => {
    const model = read("coffee_shop", "model.json");
    model.components[1].params.service = { dist: "normal", mean: "2 min", sd: "1 min" };
    model.parameters = {};
    const { user, fill, go } = show("coffee_shop", { model });
    expect(await screen.findByText("normal, mean 2 min, sd 1 min")).toBeVisible();
    expect(screen.queryByRole("textbox", { name: SERVING })).toBeNull();
    expect(screen.getByText(PLACE_GONE)).toBeVisible();
    await user.click(screen.getByRole("button", { name: `Use my data for: ${SERVING}` }));
    expect(fill).toHaveBeenCalledWith({ key: "till/service", label: SERVING });
    await user.click(screen.getByRole("button", { name: "Open the model" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: PID });
  });

  it("leads to the model where the template cannot be read", async () => {
    const { fake } = show("coffee_shop");
    fake.answer("GET /v1/templates/coffee_shop", errorBody("E185", "No such template."), 404);
    // Read before the answer was changed, or after: either way the screen has a way on.
    expect(await screen.findByRole("button", { name: "Open the model" })).toBeVisible();
  });
});
