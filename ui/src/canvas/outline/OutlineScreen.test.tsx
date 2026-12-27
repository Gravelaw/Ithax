/** The outline's rows, in a domain that no notation draws, when they are chosen, turned through and written from outside (issue 581). */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ComponentType, Issue, Model, Project } from "../../api/types";
import { SettingsProvider } from "../../settings/SettingsContext";
import { ModelService, PID } from "../../test/fakeModel";
import { FakeService, issue, SETTINGS } from "../../test/fakes";
import { CanvasScreen } from "../CanvasScreen";

const PROJECT = { id: PID, name: "Tank", available: true } as Project;
const expression = (name: string) => ({ name, kind: "expression", required: true });
const TYPES = {
  stock: { type: "stock", domain: "tanks", settings: [expression("initial")] },
  flow: {
    type: "flow",
    domain: "tanks",
    settings: [
      { name: "from", kind: "identifier", required: true, refers_to: ["stock"] },
      expression("rate"),
    ],
  },
} as unknown as Record<string, ComponentType>;

const stocks = (count: number, prefix = "s") =>
  Array.from({ length: count }, (_, index) => ({
    id: `${prefix}${index}`,
    type: "stock",
    params: { initial: "0" },
  }));
const tank = (more: Partial<Model>): Model => ({
  format_version: "0.18",
  meta: { name: "Tank" },
  domain: "tanks",
  time_unit: "h",
  ...more,
});

async function open(model: Model, issues: Issue[] = []) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model, revision: 1, validate: () => issues });
  fake.answer("GET /v1/schema", { "x-component-types": TYPES });
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <CanvasScreen client={client} project={PROJECT} toolbar={toolbar} onGo={vi.fn()} />
    </SettingsProvider>,
  );
  await screen.findByRole("heading", { name: "Tank" });
  const outsideWrite = (change: (model: Model) => void) => {
    service.outsideWrite(change);
    act(() =>
      fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "script" }),
    );
  };
  return { outsideWrite, user: userEvent.setup() };
}

const row = (id: string) => screen.queryByRole("button", { name: id, current: true });
const problem = (text: string) => screen.findByRole("button", { name: new RegExp(text) });
const next = (what: string) => screen.getByRole("button", { name: `Next ${what}` });

describe("a row chosen from elsewhere", () => {
  it("is shown from the last page, which is shorter than the others", async () => {
    const at = issue("E403", "Broken here.", "/components/30");
    const { user } = await open(tank({ components: stocks(60) }), [at]);
    await user.click(next("components"));
    await user.click(next("components"));
    expect(screen.getByRole("button", { name: "s59" })).toBeVisible();
    await user.click(await problem("Broken here"));
    await waitFor(() => expect(row("s30")).toHaveFocus());
  });

  it("is shown inside a model that was closed, on its page", async () => {
    const at = issue("E403", "Broken inside.", "/models/0/model/components/40/params/initial");
    const chain: Model = {
      meta: { name: "Tank" },
      domain: "chain",
      models: [{ id: "one", model: tank({ components: stocks(60) }) }],
    };
    const { user } = await open(chain, [at]);
    await user.click(await problem("Broken inside"));
    await waitFor(() => expect(row("s40")).toHaveFocus());
  });

  it("takes the focus once, and not when its page is turned to again", async () => {
    const { user } = await open(tank({ components: stocks(60) }));
    await user.click(screen.getByRole("button", { name: "s3" }));
    expect(row("s3")).toHaveFocus();
    await user.click(next("components"));
    await user.click(screen.getByRole("button", { name: "Previous components" }));
    expect(row("s3")).toBeVisible();
    expect(screen.getByRole("button", { name: "Previous components" })).toHaveFocus();
  });
});

describe("a change made by a script", () => {
  it("leaves the selection on its component when an earlier one goes", async () => {
    const { outsideWrite, user } = await open(tank({ components: stocks(3) }));
    await user.click(screen.getByRole("button", { name: "s1" }));
    outsideWrite((model) => {
      model.components?.splice(0, 1);
    });
    await waitFor(() => expect(screen.queryByRole("button", { name: "s0" })).toBeNull());
    expect(row("s1")).toBeVisible();
    expect(screen.getByRole("heading", { name: "s1" })).toBeVisible();
  });

  it("is marked where the model's own values, its name and its connections are", async () => {
    const { outsideWrite, user } = await open(
      tank({ components: stocks(2), connections: [{ from: "s0.out", to: "s1.in" }] }),
    );
    outsideWrite((model) => {
      model.time_unit = "d";
      model.meta = { name: "Vat" };
      model.connections = [{ from: "s0.out", to: "s0.in" }];
    });
    const main = await waitFor(() => {
      const found = screen.getByRole("region", { name: "Vat" });
      expect(within(found).getAllByText("Changed")).toHaveLength(3);
      return found;
    });
    await user.click(screen.getByRole("button", { name: /^Changed: time_unit/ }));
    expect(within(main).getByText("d")).toHaveFocus();
    await user.click(screen.getByRole("button", { name: /^Changed: meta/ }));
    expect(screen.getByRole("heading", { name: "Vat" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: /^Changed: connection/ }));
    expect(row("Connection 1")).toHaveFocus();
  });
});

describe("a change the outline shows in one place, or in none", () => {
  it("marks the name alone when it changed, in a project made from a template", async () => {
    const { outsideWrite, user } = await open(
      tank({ meta: { name: "Tank", template: "basin" }, components: stocks(1) }),
    );
    outsideWrite((model) => {
      model.meta = { name: "Vat", template: "basin" };
    });
    const main = await screen.findByRole("region", { name: "Vat" });
    expect(within(main).getAllByText("Changed")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /^Changed: meta/ }));
    expect(screen.getByRole("heading", { name: "Vat" })).toHaveFocus();
  });

  it("marks another value of the model's own details, and not its name", async () => {
    const { outsideWrite, user } = await open(
      tank({ meta: { name: "Tank", author: "Ada" }, components: stocks(1) }),
    );
    outsideWrite((model) => {
      model.meta = { name: "Tank", author: "Grace" };
    });
    await user.click(await screen.findByRole("button", { name: /^Changed: meta/ }));
    expect(screen.getByText("Grace")).toHaveFocus();
    const main = screen.getByRole("region", { name: "Tank" });
    expect(within(main).getAllByText("Changed")).toHaveLength(1);
  });

  it("offers no way to a list that was emptied", async () => {
    const chain = {
      meta: { name: "Tank" },
      domain: "chain",
      models: [{ id: "one", model: tank({ components: stocks(1) }) }],
      links: [{ from: { model: "one" }, to: { model: "one" } }],
    } as unknown as Model;
    const { outsideWrite } = await open(chain);
    outsideWrite((model) => {
      Object.assign(model, { links: [] });
    });
    expect(await screen.findByText(/^Changed: link /)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Changed: link / })).toBeNull();
  });
});

describe("the details of a row", () => {
  const details = () => screen.queryByRole("complementary", { name: "Row details" });
  const close = () => screen.getByRole("button", { name: "Close the side panel" });

  it("go with Close or Escape, and the keyboard stays on its name (#1064)", async () => {
    const { user } = await open(tank({ components: stocks(3) }));
    expect(details()).toBeNull();
    await user.click(screen.getByRole("button", { name: "s1" }));
    await user.click(close());
    expect(details()).toBeNull();
    expect(screen.getByRole("button", { name: "s1" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(details()).toBeVisible();
    await user.keyboard("{Escape}");
    expect(details()).toBeNull();
    expect(screen.getByRole("button", { name: "s1" })).toHaveFocus();
  });

  it("give the keyboard to the rows when its page was turned", async () => {
    const { user } = await open(tank({ components: stocks(60) }));
    await user.click(screen.getByRole("button", { name: "s3" }));
    await user.click(next("components"));
    await user.click(close());
    expect(details()).toBeNull();
    expect(screen.getByRole("region", { name: "Tank" })).toHaveFocus();
  });

  it("leave the keyboard where it is on Escape when none are shown", async () => {
    const { user } = await open(tank({ components: stocks(60) }));
    await user.click(next("components"));
    await user.keyboard("{Escape}");
    expect(next("components")).toHaveFocus();
  });

  it("go with a row that a script takes away, and do not come back with it", async () => {
    const { outsideWrite, user } = await open(tank({ components: stocks(3) }));
    await user.click(screen.getByRole("button", { name: "s1" }));
    act(() => close().focus());
    outsideWrite((model) => {
      model.components?.splice(1, 1);
    });
    await waitFor(() => expect(details()).toBeNull());
    expect(screen.getByRole("region", { name: "Tank" })).toHaveFocus();
    outsideWrite((model) => {
      Object.assign(model, { components: stocks(3) });
    });
    expect(await screen.findByRole("button", { name: "s1" })).toBeVisible();
    expect(details()).toBeNull();
  });

  it("say which rows use it, in an expression too", async () => {
    const { user } = await open(
      tank({
        parameters: { leak: { type: "number", value: 0.1 } },
        components: [
          ...stocks(2),
          { id: "drain", type: "flow", params: { from: "s0", rate: "$leak * s1" } },
        ],
      }),
    );
    for (const used of ["leak", "s1", "s0"]) {
      await user.click(screen.getAllByRole("button", { name: used })[0] as HTMLElement);
      const details = screen.getByRole("complementary", { name: "Row details" });
      expect(within(details).getByRole("heading", { name: used })).toBeVisible();
      expect(within(details).getByRole("button", { name: "drain" })).toBeVisible();
    }
  });

  it("goes to the part a problem of the model itself is in", async () => {
    const at = issue("E123", "No such unit.", "/time_unit");
    const { user } = await open(tank({ time_unit: "week", components: stocks(1) }), [at]);
    await user.click(await problem("No such unit"));
    expect(screen.getByText("week")).toHaveFocus();
  });
});
