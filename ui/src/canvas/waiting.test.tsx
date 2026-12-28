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
import type { RowKeys } from "./rows";
import { type Commit, planField, stillUnsaved, unsaved } from "./waiting";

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
  else await drawn(model.components?.[0]?.id ?? "");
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

  /** Two limits of one name, `wood`, before a third. */
  function twoOfOneName(): Model {
    const model = mix();
    const [wood, labour] = model.constraints as Record<string, unknown>[];
    model.constraints = [wood, { ...labour, id: "wood" }, { ...labour, id: "x" }];
    return model;
  }
  const limits = () => screen.getAllByRole("textbox", { name: "Limit of wood" });
  async function typeLimit(user: ReturnType<typeof userEvent.setup>, at: number, value: string) {
    const field = limits()[at] as HTMLElement;
    await user.clear(field);
    await user.type(field, `${value}{Enter}`);
  }

  it("is still told when the field of another row of that name is saved after it", async () => {
    const { fake, service, user } = await open(twoOfOneName());
    const release = fake.holdWrites();
    await user.click(screen.getAllByRole("button", { name: "Remove limit wood" })[0] as Element);
    await typeLimit(user, 0, "77");
    await typeLimit(user, 1, "88");
    release();
    await waitFor(() => expect(entry(service.model, "constraints", 0)?.rhs).toBe(88));
    await saved();
    expect(screen.getByText('Not saved: Limit of wood, "77". It was removed.')).toBeVisible();
  });

  it("is told no more once its row is back and the field is saved", async () => {
    const { fake, service, user } = await open(mix());
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove limit wood" }));
    await typeLimit(user, 0, "500");
    release();
    expect(await screen.findByText(/^Not saved: Limit of wood, "500"/)).toBeVisible();
    await saved();
    await user.click(screen.getByRole("button", { name: /^Undo/ }));
    await waitFor(() => expect(entry(service.model, "constraints", 0)?.id).toBe("wood"));
    await saved();
    await typeLimit(user, 0, "500");
    await waitFor(() => expect(entry(service.model, "constraints", 0)?.rhs).toBe(500));
    await waitFor(() => expect(screen.queryByText(/^Not saved/)).toBeNull());
  });

  it.each(["being saved", "waiting", "still typed"])(
    "is told no more once it is saved, though its row could not be followed (%s)",
    async (how) => {
      const { fake, outside, service, user } = await open(twoOfOneName());
      const release = fake.holdWrites();
      if (how !== "being saved") await user.type(box("Time limit (optional)"), "10 min{Enter}");
      if (how === "still typed") await typeIn(user, limits()[0] as HTMLElement, "77");
      else await typeLimit(user, 0, "77");
      outside((model) => {
        (model.constraints as Record<string, unknown>[]).splice(1, 1, { id: "wood", op: "<=" });
      });
      release();
      expect(await screen.findByText(/^Not saved: Limit of wood, "77"/)).toBeVisible();
      await saved();
      await typeLimit(user, 0, "77");
      await waitFor(() => expect(entry(service.model, "constraints", 0)?.rhs).toBe(77));
      await waitFor(() => expect(screen.queryByText(/^Not saved: Limit of wood/)).toBeNull());
    },
  );

  it("is still told when a new row takes its name and is saved", async () => {
    const { fake, outside, user } = await open(mix());
    const release = fake.holdWrites();
    await typeLimit(user, 0, "77");
    outside((model) => {
      model.objective = { sense: "minimize", linear: {} };
    });
    release();
    expect(await screen.findByText(/^Not saved: Limit of wood, "77"/)).toBeVisible();
    await saved();
    await user.click(screen.getByRole("button", { name: "Add limit" }));
    await saved();
    const name = box("Name of limit 3");
    await user.clear(name);
    await user.type(name, "wood{Enter}");
    await waitFor(() => expect(limits()).toHaveLength(2));
    await saved();
    await typeLimit(user, 1, "88");
    await saved();
    expect(screen.getByText(/^Not saved: Limit of wood, "77"/)).toBeVisible();
  });

  it("is told for each of two rows of one name", async () => {
    const { fake, outside, user } = await open(twoOfOneName());
    const release = fake.holdWrites();
    await typeLimit(user, 0, "77");
    await typeLimit(user, 1, "88");
    outside((model) => {
      model.objective = { sense: "minimize", linear: {} };
    });
    release();
    expect(await screen.findByText(/^Not saved: Limit of wood, "88"/)).toBeVisible();
    await saved();
    expect(screen.getByText(/^Not saved: Limit of wood, "77"/)).toBeVisible();
  });

  it("is still told when another value is saved in one of two rows that could not be followed", async () => {
    const { fake, outside, service, user } = await open(twoOfOneName());
    const release = fake.holdWrites();
    await typeLimit(user, 0, "77");
    await typeLimit(user, 1, "88");
    outside((model) => {
      (model.constraints as Record<string, unknown>[])[2] = { id: "x", op: "<=", rhs: 1 };
    });
    release();
    expect(await screen.findByText(/^Not saved: Limit of wood, "88"/)).toBeVisible();
    await saved();
    await typeLimit(user, 1, "88");
    await waitFor(() => expect(entry(service.model, "constraints", 1)?.rhs).toBe(88));
    await waitFor(() => expect(screen.queryByText(/^Not saved: Limit of wood, "88"/)).toBeNull());
    expect(screen.getByText(/^Not saved: Limit of wood, "77"/)).toBeVisible();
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

/** Types `text` into `field`, and leaves the focus in it. */
async function typeIn(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, text: string) {
  await user.clear(field);
  await user.type(field, text);
}

const GONE = "It was removed.";
const THEIRS = "Another client changed the model. Make the change again.";

describe("the row a value was typed for", () => {
  it("is not the one Reject all puts in its place", async () => {
    const { fake, service, outside, user } = await open(mix());
    outside((model) => {
      const list = model.constraints as unknown[];
      list[0] = { id: "steel", linear: { chairs: 1 }, op: "<=", rhs: 9 };
    });
    await screen.findByRole("textbox", { name: "Limit of steel" });
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Reject all" }));
    await typeIn(user, box("Limit of steel"), "77{Enter}");
    release();
    expect(await screen.findByText(`Not saved: Limit of steel, "77". ${GONE}`)).toBeVisible();
    await saved();
    expect(service.model.constraints).toEqual(mix().constraints);
  });

  it.each([
    ["first", 0, "is told"],
    ["second", 1, "is saved in it"],
  ])("is the %s of two with one name when the first is removed", async (_, at, outcome) => {
    const model = mix();
    const limits = model.constraints as Record<string, unknown>[];
    if (limits[1]) limits[1].id = "wood";
    const { fake, service, user } = await open(model);
    const release = fake.holdWrites();
    const nth = (list: HTMLElement[], place: number) => list[place] as HTMLElement;
    await user.click(nth(screen.getAllByRole("button", { name: "Remove limit wood" }), 0));
    const field = nth(screen.getAllByRole("textbox", { name: "Limit of wood" }), at);
    await typeIn(user, field, "77{Enter}");
    release();
    await waitFor(() => expect(service.model.constraints).toHaveLength(1));
    if (outcome === "is told") {
      expect(await screen.findByText(`Not saved: Limit of wood, "77". ${GONE}`)).toBeVisible();
      expect(entry(service.model, "constraints", 0)).toMatchObject({ rhs: 450 });
    } else {
      await waitFor(() =>
        expect(entry(service.model, "constraints", 0)).toMatchObject({ rhs: 77 }),
      );
      expect(screen.queryByText(/Not saved/)).toBeNull();
    }
  });

  it("is followed through undo and redo, and told when it is the one undone", async () => {
    const model = mix();
    const limits = model.constraints as Record<string, unknown>[];
    if (limits[1]) limits[1].id = "wood";
    const { fake, service, user } = await open(model);
    const first = () => screen.getAllByRole("button", { name: "Remove limit wood" })[0];
    await user.click(first() as HTMLElement);
    await saved();
    let release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: /^Undo/ }));
    await typeIn(user, box("Limit of wood"), "77{Enter}");
    release();
    await waitFor(() => expect(entry(service.model, "constraints", 1)).toMatchObject({ rhs: 77 }));
    expect(entry(service.model, "constraints", 0)).toMatchObject({ rhs: 400 });
    await saved();
    await user.click(screen.getByRole("button", { name: "Add limit" }));
    await screen.findByRole("textbox", { name: "Limit of limit_1" });
    await saved();
    release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: /^Undo/ }));
    await typeIn(user, box("Limit of limit_1"), "5{Enter}");
    release();
    expect(await screen.findByText(`Not saved: Limit of limit_1, "5". ${GONE}`)).toBeVisible();
  });
});

describe("a value still being typed when its row goes", () => {
  it("is told as removed when the user removed it, in a plan and in the panel", async () => {
    const { fake, user } = await open(mix());
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove limit wood" }));
    await typeIn(user, box("Limit of wood"), "500");
    release();
    expect(await screen.findByText(`Not saved: Limit of wood, "500". ${GONE}`)).toBeVisible();
  });

  it("is told as removed in the Parameters panel", async () => {
    const model = coffeeShop();
    for (const component of model.components ?? []) {
      if (component.id === "till") component.params.capacity = 1;
    }
    const { fake, user } = await open(model);
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove tills" }));
    await typeIn(user, tills("Value"), "3");
    release();
    expect(await screen.findByText(`Not saved: Value of tills, "3". ${GONE}`)).toBeVisible();
  });

  it("is told as another client's change when that removed it", async () => {
    const { outside, user } = await open(mix());
    await typeIn(user, box("Limit of wood"), "500");
    outside((model) => {
      (model.constraints as unknown[]).shift();
    });
    expect(await screen.findByText(`Not saved: Limit of wood, "500". ${THEIRS}`)).toBeVisible();
  });

  it("is told as another client's change in the Parameters panel", async () => {
    const { outside, user } = await open(coffeeShop());
    await typeIn(user, tills("Value"), "3");
    outside((model) => {
      model.parameters = {};
    });
    expect(await screen.findByText(`Not saved: Value of tills, "3". ${THEIRS}`)).toBeVisible();
  });

  it("is saved when only its page of the panel is turned", async () => {
    const model = coffeeShop();
    for (let at = 0; at < 25; at += 1)
      model.parameters = { ...model.parameters, [`p${at}`]: { value: at, type: "number" } };
    const { fake, service, user } = await open(model);
    const form = within(screen.getByRole("form", { name: "Add parameter" }));
    const release = fake.holdWrites();
    await user.type(form.getByRole("textbox", { name: "Id" }), "rate");
    await user.type(form.getByRole("textbox", { name: "Value" }), "4{Enter}");
    await typeIn(user, tills("Value"), "3");
    release();
    await waitFor(() => expect(service.model.parameters?.tills).toMatchObject({ value: 3 }));
    expect(screen.queryByRole("group", { name: "tills" })).toBeNull();
    expect(screen.queryByText(/Not saved/)).toBeNull();
  });
});

describe("a block's setting typed while another is saved (issue 872)", () => {
  /** The coffee shop with a rota of three shifts and a second server. */
  function rota(): Model {
    const model = coffeeShop();
    const more = [
      {
        id: "rota",
        type: "schedule",
        params: { shifts: [{ capacity: 1 }, { capacity: 2 }, { capacity: 3 }] },
        ui: { x: 0, y: 200 },
      },
      {
        id: "desk",
        type: "server",
        params: { service: { dist: "exponential", mean: "1 s" } },
        ui: { x: 0, y: 300 },
      },
    ];
    return { ...model, components: [...(model.components ?? []), ...more] } as Model;
  }

  const params = (model: Model, id: string) =>
    model.components?.find((block) => block.id === id)?.params;
  const type = async (
    user: ReturnType<typeof userEvent.setup>,
    field: HTMLElement,
    text: string,
  ) => {
    await user.clear(field);
    await user.type(field, `${text}{Enter}`);
  };

  it("is saved after a rename of its block, in the block of the new name", async () => {
    const { fake, service, user } = await open(rota());
    fireEvent.click(await drawn("desk"));
    const release = fake.holdWrites();
    await type(user, await screen.findByRole("textbox", { name: "Id" }), "window");
    await type(user, box("Mean"), "4");
    await user.selectOptions(pick("Unit of Mean"), "min");
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    release();
    await saved();
    await waitFor(() => expect(fake.requested("POST", EDITS)).toHaveLength(3));
    await saved();
    expect(params(service.model, "window")).toMatchObject({
      service: { dist: "exponential", mean: "4 min" },
    });
    expect(screen.queryByText(/Not saved/)).toBeNull();
  });

  it("is told when its distribution has no such field any more", async () => {
    const { fake, service, user } = await open(rota());
    fireEvent.click(await drawn("desk"));
    await screen.findByRole("textbox", { name: "Id" });
    const release = fake.holdWrites();
    await user.selectOptions(
      within(screen.getByRole("group", { name: "Service" })).getByRole("combobox", {
        name: "Distribution",
      }),
      "triangular",
    );
    await type(user, box("Mean"), "4");
    release();
    expect(
      await screen.findByText(/^Not saved: mean of service of desk, "4"\. It was removed\./),
    ).toBeVisible();
    expect(JSON.stringify(params(service.model, "desk"))).not.toContain("mean");
  });

  /** The capacity of a shift, and those saved. */
  const shift = (at: number) =>
    within(screen.getByRole("group", { name: `Shift ${at}` })).getByRole("textbox", {
      name: "Capacity",
    });
  const capacities = (model: Model) =>
    ((params(model, "rota")?.shifts ?? []) as { capacity: number }[]).map(
      ({ capacity }) => capacity,
    );

  it("goes to its own row when a row after it or before it is removed", async () => {
    const { fake, service, user } = await open(rota());
    fireEvent.click(await drawn("rota"));
    await screen.findByRole("group", { name: "Shift 2" });
    let release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove shift 3" }));
    await type(user, shift(2), "9");
    release();
    await waitFor(() => expect(capacities(service.model)).toEqual([1, 9]));
    await saved();
    release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove shift 1" }));
    await type(user, shift(2), "7");
    release();
    await waitFor(() => expect(capacities(service.model)).toEqual([7]));
    // The row that is removed takes no value, and one typed for it is told.
    await saved();
    release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove shift 1" }));
    await type(user, shift(1), "5");
    release();
    expect(
      await screen.findByText(/^Not saved: capacity of shift 1 of rota, "5"\. It was removed\./),
    ).toBeVisible();
    expect(capacities(service.model)).toEqual([]);
  });

  it("goes to its own row when it is still being typed as a row before it is removed", async () => {
    const { fake, service, user } = await open(rota());
    fireEvent.click(await drawn("rota"));
    await screen.findByRole("group", { name: "Shift 2" });
    let release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove shift 1" }));
    await user.clear(shift(2));
    await user.type(shift(2), "9");
    release();
    await waitFor(() => expect(screen.queryByRole("group", { name: "Shift 3" })).toBeNull());
    // The box moved up with its row, with the focus and what is typed in it.
    expect(shift(1)).toHaveFocus();
    expect(shift(1)).toHaveValue("9");
    await user.tab();
    await waitFor(() => expect(capacities(service.model)).toEqual([9, 3]));
    await saved();
    // Undo twice, the second time while another shift is typed in.
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.keyDown(document.body, { key: "z", ctrlKey: true });
    await waitFor(() => expect(capacities(service.model)).toEqual([2, 3]));
    await saved();
    release = fake.holdWrites();
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.keyDown(document.body, { key: "z", ctrlKey: true });
    await user.clear(shift(1));
    await user.type(shift(1), "77");
    release();
    await screen.findByRole("group", { name: "Shift 3" });
    await user.tab();
    await waitFor(() => expect(capacities(service.model)).toEqual([1, 77, 3]));
  });

  it("goes to its own state while a state before it is removed", async () => {
    const people = {
      id: "people",
      type: "population",
      params: { size: 100, states: ["s", "i", "r"], initial: { s: 90, i: 10 } },
    };
    const model = { ...coffeeShop(), domain: "agent", components: [people], connections: [] };
    const { fake, service, user } = await open(model as unknown as Model);
    fireEvent.click(await drawn("people"));
    await screen.findByRole("textbox", { name: "How many start i" });
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Remove s" }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }),
    );
    await user.clear(box("How many start i"));
    await user.type(box("How many start i"), "55");
    release();
    await waitFor(() => expect(params(service.model, "people")?.states).toEqual(["i", "r"]));
    await user.tab();
    await waitFor(() => expect(params(service.model, "people")?.initial).toEqual({ i: 55 }));
  });

  it("keeps the focus in the panel of a state that was renamed (issue 1143)", async () => {
    const people = { id: "people", type: "population", params: { size: 100, states: [] } };
    const model = { ...coffeeShop(), domain: "agent", components: [people], connections: [] };
    const { service, user } = await open(model as unknown as Model);
    const add = within(await drawn("people")).getByRole("button", { name: "Add state" });
    fireEvent.click(add);
    const name = await screen.findByRole("textbox", { name: "Name" });
    await user.clear(name);
    await user.type(name, "waiting");
    await user.tab();
    const start = screen.getByRole("textbox", { name: /^How many start here/ });
    expect(start).toHaveFocus();
    await waitFor(() => expect(params(service.model, "people")?.states).toEqual(["waiting"]));
    await screen.findByRole("heading", { name: /^waiting/ });
    expect(start).toHaveFocus();
    await user.keyboard("500");
    await user.tab();
    await waitFor(() => expect(params(service.model, "people")?.initial).toEqual({ waiting: 500 }));
  });

  it("is not saved in the row that a Reject puts in the place of its own", async () => {
    const { fake, service, outside, user } = await open(rota());
    outside((model) => {
      const block = model.components?.find(({ id }) => id === "rota");
      if (block) block.params = { shifts: [{ capacity: 2 }, { capacity: 3 }, { capacity: 4 }] };
    });
    fireEvent.click(await drawn("rota"));
    await waitFor(() => expect(shift(1)).toHaveValue("2"));
    const release = fake.holdWrites();
    await user.click(
      screen.getAllByRole("button", { name: /^Reject the change/ })[0] as HTMLElement,
    );
    await type(user, shift(1), "20");
    release();
    await waitFor(() => expect(capacities(service.model)).toEqual([1, 20, 3]));
  });

  it("takes its notice away when the id or the label is typed again and saved", async () => {
    const { fake, outside, user } = await open(rota());
    fireEvent.click(await drawn("desk"));
    await screen.findByRole("textbox", { name: "Id" });
    const release = fake.holdWrites();
    await type(user, box("Mean"), "2");
    await type(user, box("Label (optional)"), "Window");
    await type(user, box("Id"), "wdw");
    outside((model) => {
      model.meta = { name: "Other" };
    });
    release();
    expect(await screen.findByText(/^Not saved: Label of desk, "Window"/)).toBeVisible();
    expect(screen.getByText(/^Not saved: Id of desk, "wdw"/)).toBeVisible();
    await saved();
    await type(user, box("Label (optional)"), "Window");
    await saved();
    await type(user, box("Id"), "wdw");
    await waitFor(() => expect(screen.queryByText(/^Not saved: (Id|Label)/)).toBeNull());
  });

  it("is told no more once the value the model holds is typed in its field again", async () => {
    const { fake, user } = await open(rota());
    fireEvent.click(await drawn("desk"));
    await screen.findByRole("textbox", { name: "Id" });
    const release = fake.holdWrites();
    await type(user, box("Label (optional)"), "Window");
    await type(user, box("Mean"), "4");
    fake.answer(`POST ${EDITS}`, errorBody("E186", "No.", []), 400);
    release();
    const notice = /^Not saved: mean of service of desk, "4"/;
    expect(await screen.findByText(notice)).toBeVisible();
    await type(user, box("Mean"), "1");
    expect(screen.queryByText(notice)).toBeNull();
  });
});

describe("the notice a saved value answers", () => {
  // Decisions d1, d2 and limits c1, c2 were shown when 77 was typed for d1 in c1.
  const before: RowKeys = {
    components: [],
    variables: ["d1", "d2"],
    constraints: ["c1", "c2"],
    sets: {},
    inside: {},
    lost: new Set(),
  };
  const cell = (keys: RowKeys, variables: number, constraints: number, typed: string): Commit => ({
    field: planField(keys, "/constraints/0/linear/chairs", "Coefficient", {
      variables,
      constraints,
    }),
    typed,
    plan: () => null,
    gone: () => null,
  });
  const told = unsaved(cell(before, 0, 0, "77").field, "77", "Why.");
  const back = (variables: string[], constraints: string[]): RowKeys => ({
    ...before,
    variables,
    constraints,
  });

  it.each([
    ["the same field", before, 0, 0, "88", true],
    ["another limit", before, 0, 1, "77", false],
    ["another decision", before, 1, 0, "77", false],
    ["the decision back", back(["d3", "d2"], ["c1", "c2"]), 0, 0, "77", true],
    ["the limit back", back(["d1", "d2"], ["c3", "c2"]), 0, 0, "77", true],
    ["both back", back(["d3", "d2"], ["c3", "c2"]), 0, 0, "77", true],
    ["the decision back, another value", back(["d3", "d2"], ["c1", "c2"]), 0, 0, "88", false],
    ["the decision back, another limit", back(["d3", "d2"], ["c1", "c2"]), 0, 1, "77", false],
    ["the limit back, another decision", back(["d1", "d2"], ["c3", "c2"]), 1, 0, "77", false],
    ["the other limit, its own gone", back(["d1", "d2"], ["c2"]), 0, 0, "77", false],
    ["a new limit beside it", back(["d1", "d2"], ["c1", "c2", "c3"]), 0, 2, "77", false],
  ] as const)("%s", (_, keys, variable, limit, typed, answered) => {
    const left = stillUnsaved(cell(keys, variable, limit, typed), [told], keys);
    expect(left).toEqual(answered ? [] : [told]);
  });

  it("is one of two that read alike", () => {
    const other = unsaved(cell(before, 0, 1, "77").field, "77", "Why.");
    const keys = back(["d1", "d2"], ["c3", "c4"]);
    expect(stillUnsaved(cell(keys, 0, 1, "77"), [told, other], keys)).toHaveLength(1);
    expect(stillUnsaved(cell(before, 0, 1, "77"), [told, other], before)).toEqual([told]);
  });

  it("is not the goal's for a limit named the goal that has gone, or another way round", () => {
    const words = "Coefficient of chairs in the goal";
    const after = back(["d1", "d2"], ["c3", "c2"]);
    const goal = (keys: RowKeys) =>
      planField(keys, "/objective/linear/chairs", words, { variables: 0 });
    const limit = (keys: RowKeys) =>
      planField(keys, "/constraints/0/linear/chairs", words, { variables: 0, constraints: 0 });
    for (const [kept, field] of [
      [limit(before), goal(after)],
      [goal(before), limit(after)],
    ] as const) {
      const notice = unsaved(kept, "77", "Why.");
      const saved = { ...cell(after, 0, 0, "77"), field };
      expect(stillUnsaved(saved, [notice], after)).toEqual([notice]);
    }
  });
});
