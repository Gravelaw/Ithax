/**
 * What is typed while a write is answered (issue 795): it is sent after it, at the row it was
 * typed for, or told with its field and its value; and the focus stays where the user put it.
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Model, Project } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { drawn } from "../test/canvas";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { errorBody, FakeService, SETTINGS } from "../test/fakes";
import { CanvasScreen } from "./CanvasScreen";
import { followRows } from "./waiting";

const PROJECT = { id: PID, name: "Mix", path: "/p1", available: true } as Project;
const EDITS = `/v1/projects/${PID}/model/edits`;

function mix(): Model {
  return {
    format_version: "0.1",
    meta: { name: "Mix" },
    domain: "optimization",
    variables: [
      { id: "chairs", type: "continuous", lower: 0 },
      { id: "tables", type: "continuous", lower: 0 },
    ],
    objective: { sense: "maximize", linear: { chairs: 45, tables: 80 } },
    constraints: [
      { id: "wood", linear: { chairs: 5, tables: 20 }, op: "<=", rhs: 400 },
      { id: "labour", linear: { chairs: 10, tables: 15 }, op: "<=", rhs: 450 },
    ],
    run: { target: "local", fidelity: "standard" },
  };
}

async function open(model: Model) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model, revision: 1 });
  const client = fake.client();
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <CanvasScreen client={client} project={PROJECT} toolbar={null} onGo={vi.fn()} />
    </SettingsProvider>,
  );
  if (model.domain === "optimization") await screen.findByRole("heading", { name: /^Decisions/ });
  else await drawn("till");
  const outside = (change: (model: Model) => void) => {
    const next = structuredClone(service.model);
    change(next);
    service.model = next;
    service.revision += 1;
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
  };
  return { fake, service, outside, user: userEvent.setup() };
}

const box = (name: string) => screen.getByRole("textbox", { name });
const pick = (name: string) => screen.getByRole("combobox", { name });
const tills = (name: string) =>
  within(screen.getByRole("group", { name: "tills" })).getByRole("textbox", { name });
const saved = () => waitFor(() => expect(screen.getByText("Saved")).toBeVisible());

/** A model's entry as the service holds it. */
function entry(model: Model, list: "variables" | "constraints", at: number) {
  return (model[list] as Record<string, unknown>[])[at];
}

describe("the focus after a rename", () => {
  it("stays in the next cell of a limit, and what is typed there is the limit's", async () => {
    const { service, user } = await open(mix());
    await user.clear(box("Name of limit 1"));
    await user.type(box("Name of limit 1"), "oak");
    await user.tab();
    await saved();
    expect(box("Coefficient of chairs in oak")).toHaveFocus();
    await user.clear(box("Coefficient of chairs in oak"));
    await user.keyboard("7");
    await user.tab();
    await saved();
    expect(entry(service.model, "constraints", 0)).toMatchObject({
      id: "oak",
      linear: { chairs: 7, tables: 20 },
    });
  });

  it("stays in the next cell of a decision, and in a coefficient of it", async () => {
    const { fake, service, user } = await open(mix());
    const release = fake.holdWrites();
    await user.clear(box("Name of decision 1"));
    await user.type(box("Name of decision 1"), "stools");
    await user.tab();
    expect(pick("Kind of chairs")).toHaveFocus();
    await user.click(box("Coefficient of chairs in the goal"));
    release();
    await saved();
    expect(box("Coefficient of stools in the goal")).toHaveFocus();
    await user.clear(box("Coefficient of stools in the goal"));
    await user.keyboard("50{Enter}");
    await saved();
    expect(service.model.objective).toMatchObject({ linear: { stools: 50, tables: 80 } });
  });

  it("stays in the panel of a block", async () => {
    const { user } = await open(coffeeShop());
    fireEvent.click(await drawn("till"));
    await user.clear(await screen.findByRole("textbox", { name: "Id" }));
    await user.type(box("Id"), "desk");
    await user.tab();
    await saved();
    expect(box("Id")).toHaveValue("desk");
    expect(box("Label (optional)")).toHaveFocus();
  });
});

describe("a value typed while another is saved", () => {
  it("is kept and saved after it, in turn", async () => {
    const { fake, service, user } = await open(mix());
    const release = fake.holdWrites();
    await user.type(box("Time limit (optional)"), "10 min");
    await user.tab();
    await user.keyboard("0.01");
    await user.tab();
    await user.clear(box("Limit of wood"));
    await user.type(box("Limit of wood"), "500{Enter}");
    await user.selectOptions(pick("Kind of chairs"), "integer");
    expect(box("Gap limit (optional)")).toHaveValue("0.01");
    expect(box("Limit of wood")).toHaveValue("500");
    expect(pick("Kind of chairs")).toHaveValue("integer");
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    await act(() => fake.releaseOne());
    await waitFor(() => expect(fake.requested("POST", EDITS)).toHaveLength(2));
    expect(box("Limit of wood")).toHaveValue("500");
    release();
    await saved();
    expect(service.model.solver).toEqual({ time_limit: "10 min", mip_gap: 0.01 });
    expect(entry(service.model, "constraints", 0)).toMatchObject({ rhs: 500 });
    expect(entry(service.model, "variables", 0)).toMatchObject({ type: "integer" });
    expect(screen.queryByText(/Not saved/)).toBeNull();
  });

  it("is kept when the answer comes before the field is left", async () => {
    const { fake, service, user } = await open(mix());
    const release = fake.holdWrites();
    await user.type(box("Time limit (optional)"), "10 min");
    await user.tab();
    await user.keyboard("0.0");
    release();
    await saved();
    await user.keyboard("1");
    expect(box("Gap limit (optional)")).toHaveValue("0.01");
    await user.tab();
    await saved();
    expect(service.model.solver).toEqual({ time_limit: "10 min", mip_gap: 0.01 });
  });

  it("takes back the value being saved when the first one is typed again", async () => {
    const { fake, service, user } = await open(mix());
    const release = fake.holdWrites();
    for (const typed of ["500", "400"]) {
      await user.clear(box("Limit of wood"));
      await user.type(box("Limit of wood"), `${typed}{Enter}`);
    }
    release();
    await waitFor(() => expect(fake.requested("POST", EDITS)).toHaveLength(2));
    await saved();
    expect(entry(service.model, "constraints", 0)).toMatchObject({ rhs: 400 });
    expect(box("Limit of wood")).toHaveValue("400");
  });

  it("goes to its own row and decision when a rename and a removal are saved before it", async () => {
    const { fake, service, user } = await open(mix());
    let release = fake.holdWrites();
    await user.clear(box("Name of decision 2"));
    await user.type(box("Name of decision 2"), "desks{Enter}");
    await user.clear(box("Coefficient of tables in labour"));
    await user.type(box("Coefficient of tables in labour"), "16{Enter}");
    release();
    await saved();
    expect(entry(service.model, "constraints", 1)).toMatchObject({
      linear: { chairs: 10, desks: 16 },
    });
    release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove limit wood" }));
    await user.clear(box("Limit of labour"));
    await user.type(box("Limit of labour"), "451{Enter}");
    release();
    await saved();
    expect(service.model.constraints).toHaveLength(1);
    expect(entry(service.model, "constraints", 0)).toMatchObject({ id: "labour", rhs: 451 });
  });

  it("is told when its row is the one removed", async () => {
    const { fake, user } = await open(mix());
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove limit wood" }));
    await user.clear(box("Limit of wood"));
    await user.type(box("Limit of wood"), "500{Enter}");
    release();
    expect(
      await screen.findByText('Not saved: Limit of wood, "500". It was removed.'),
    ).toBeVisible();
  });

  it("is told with the service's reason when refused, and the ones after it are saved", async () => {
    const { fake, service, user } = await open(mix());
    const release = fake.holdWrites();
    await user.type(box("Time limit (optional)"), "10 min{Enter}");
    release();
    await saved();
    const take = (body: unknown) => {
      const { edits } = body as { edits: { path: string; value: unknown }[] };
      if (edits[0]?.path === "/solver/mip_gap")
        return { status: 400, body: errorBody("E180", "No such gap.") };
      service.revision += 1;
      service.model = structuredClone(service.model);
      const limit = entry(service.model, "constraints", 0);
      if (limit) limit.rhs = edits[0]?.value;
      return { status: 200, body: { model: service.model, revision: service.revision } };
    };
    fake.on(`POST ${EDITS}`, take);
    await user.type(box("Gap limit (optional)"), "0.01{Enter}");
    await user.clear(box("Limit of wood"));
    await user.type(box("Limit of wood"), "500{Enter}");
    await waitFor(() => expect(entry(service.model, "constraints", 0)).toMatchObject({ rhs: 500 }));
    await saved();
    const notice = screen.getByText('Not saved: Gap limit, "0.01". No such gap.');
    expect(notice).toBeVisible();
    const line = notice.closest(".notice") as HTMLElement;
    await user.click(within(line).getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(/Not saved/)).toBeNull();
  });

  it("is told when another client changes the plan first, typed or waiting", async () => {
    const { fake, outside, user } = await open(mix());
    const release = fake.holdWrites();
    await user.type(box("Time limit (optional)"), "10 min{Enter}");
    await user.type(box("Gap limit (optional)"), "0.01{Enter}");
    outside((model) => {
      model.objective = { sense: "minimize", linear: {} };
    });
    release();
    const why = "Another client changed the model. Make the change again.";
    expect(await screen.findByText(`Not saved: Time limit, "10 min". ${why}`)).toBeVisible();
    expect(screen.getByText(`Not saved: Gap limit, "0.01". ${why}`)).toBeVisible();
    await saved();
    await user.clear(box("Limit of wood"));
    await user.type(box("Limit of wood"), "50");
    outside((model) => {
      model.objective = { sense: "maximize", linear: {} };
    });
    expect(await screen.findByText(`Not saved: Limit of wood, "50". ${why}`)).toBeVisible();
    expect(box("Limit of wood")).toHaveValue("400");
  });

  it("is kept in the Parameters panel, and in its form for a new one", async () => {
    const { fake, service, user } = await open(coffeeShop());
    const release = fake.holdWrites();
    await user.clear(tills("Value"));
    await user.type(tills("Value"), "2");
    await user.tab();
    await user.clear(tills("Min (optional)"));
    await user.tab();
    await user.clear(tills("Max (optional)"));
    await user.type(tills("Max (optional)"), "9{Enter}");
    await user.selectOptions(
      screen.getAllByRole("combobox", { name: "Type" })[0] as HTMLElement,
      "number",
    );
    release();
    await saved();
    expect(service.model.parameters).toEqual({ tills: { value: 2, type: "number", max: 9 } });

    const again = fake.holdWrites();
    const form = within(screen.getByRole("form", { name: "Add parameter" }));
    await user.clear(tills("Value"));
    await user.type(tills("Value"), "3{Enter}");
    await user.type(form.getByRole("textbox", { name: "Id" }), "rate");
    await user.type(form.getByRole("textbox", { name: "Value" }), "4{Enter}");
    again();
    await waitFor(() => expect(service.model.parameters).toHaveProperty("rate"));
    expect(service.model.parameters).toMatchObject({ tills: { value: 3 }, rate: { value: 4 } });
  });

  it("does not make a removed parameter again", async () => {
    const model = coffeeShop();
    for (const component of model.components ?? []) {
      if (component.id === "till") component.params.capacity = 1;
    }
    const { fake, service, user } = await open(model);
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove tills" }));
    await user.clear(tills("Value"));
    await user.type(tills("Value"), "3{Enter}");
    release();
    expect(
      await screen.findByText('Not saved: Value of tills, "3". It was removed.'),
    ).toBeVisible();
    expect(service.model.parameters).toEqual({});
  });
});

describe("the place of a row after a write", () => {
  const rows = (...ids: string[]) => ids.map((id) => ({ id }));
  it.each([
    ["a rename", rows("a", "b", "c"), rows("a", "x", "c"), [0, 1, 2]],
    ["a removal", rows("a", "b", "c"), rows("b", "c"), [-1, 0, 1]],
    ["an addition", rows("a", "b"), rows("a", "b", "c"), [0, 1]],
    ["two of one name", rows("a", "a", "b"), rows("a", "x", "b"), [0, 1, 2]],
    ["another order", rows("a", "b"), rows("b", "a"), [1, 0]],
    ["a place another took", rows("a", "b"), rows("b", "c"), [-1, 0]],
    ["an entry with no id", [{ id: "a" }, 3], [{ id: "a" }, 3], [0, 1]],
  ])("follows %s", (_, before, after, places) => {
    expect(followRows(before, after)).toEqual(places);
  });
});
