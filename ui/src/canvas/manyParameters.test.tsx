/**
 * A model of thousands of parameters and as many problems (issue 752): the side panel and the
 * problems list draw a page of each, a filter finds a parameter, and a parameter added or whose
 * problem is chosen is turned to.
 */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Issue, Model, Project } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { drawn } from "../test/canvas";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { FakeService, SETTINGS } from "../test/fakes";
import { CanvasScreen } from "./CanvasScreen";
import { issuesByParameter } from "./model";

const COUNT = 9001;
const PROJECT = { id: PID, name: "Shop", path: "/p1", available: true } as Project;

function many(count: number): Model {
  const parameters = Object.fromEntries(
    Array.from({ length: count }, (_, at) => [
      `p${at + 1}`,
      { type: "integer", value: 5, min: 1, max: 3 },
    ]),
  );
  return { ...coffeeShop(), parameters } as Model;
}

const outOfRange = (id: string, field = "value"): Issue => ({
  code: "E151",
  severity: "error",
  component: null,
  path: `/parameters/${id}/${field}`,
  message: `The 'value' of parameter '${id}' is 5, above its 'max', 3.`,
  hint: "Set it within its range.",
});

async function open(count: number, issues: Issue[] = []) {
  const fake = new FakeService();
  const service = new ModelService(fake, {
    model: many(count),
    revision: 3,
    validate: () => issues,
  });
  fake.on("PUT /v1/settings", () => ({ status: 200, body: { settings: SETTINGS, issues: [] } }));
  const client = fake.client();
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <CanvasScreen client={client} project={PROJECT} toolbar={null} onGo={vi.fn()} />
    </SettingsProvider>,
  );
  await drawn("till");
  return Object.assign(userEvent.setup(), { fake, service });
}
/** The parameters drawn, by their ids. */
const shown = () =>
  within(screen.getByRole("region", { name: "Parameters" }))
    .getAllByRole("group")
    // "Add a parameter" opens a group too, which has no legend.
    .flatMap((group) => group.querySelector("legend")?.textContent ?? []);
const panel = () => within(screen.getByRole("region", { name: "Parameters" }));

describe("a model of 9,001 parameters", () => {
  it("draws a page of them and of their problems, and turns the page", async () => {
    const issues = Array.from({ length: 5873 }, (_, at) => outOfRange(`p${at + 1}`));
    const user = await open(COUNT, issues);
    await screen.findByText("5,873 errors");
    expect(shown()).toHaveLength(25);
    expect(panel().getByRole("status")).toHaveTextContent("1 to 25 of 9,001 parameters");
    const problems = within(screen.getByRole("region", { name: "Problems" }));
    expect(problems.getAllByRole("listitem")).toHaveLength(25);
    expect(problems.getByText("1 to 25 of 5,873 problems")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next parameters" }));
    expect(shown()[0]).toBe("p26");
    expect(screen.getByRole("button", { name: "Next parameters" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Next problems" }));
    expect(problems.getAllByRole("listitem")[0]).toHaveTextContent("'p26'");
  });

  it("finds a parameter by its id, wherever it is", async () => {
    const user = await open(COUNT);
    await user.type(screen.getByRole("searchbox", { name: "Filter parameters" }), "p900");
    expect(shown()).toEqual(["p900", "p9000", "p9001"]);
    expect(panel().getByRole("status")).toHaveTextContent("3 parameters match");
    await user.type(screen.getByRole("searchbox", { name: "Filter parameters" }), "x");
    expect(panel().getByRole("status")).toHaveTextContent("No parameter matches");
  });

  it("turns to the parameter of a problem chosen and focuses the field it is about", async () => {
    const user = await open(100, [outOfRange("p90", "max"), outOfRange("p60")]);
    await user.type(screen.getByRole("searchbox", { name: "Filter parameters" }), "p1");
    await user.click(await screen.findByRole("button", { name: /'p90'/ }));
    await waitFor(() =>
      expect(
        within(screen.getByRole("group", { name: "p90" })).getByLabelText("Max (optional)"),
      ).toHaveFocus(),
    );
    expect(shown()[0]).toBe("p76");
    await user.click(await screen.findByRole("button", { name: /'p60'/ }));
    await waitFor(() =>
      expect(
        within(screen.getByRole("group", { name: "p60" })).getByLabelText("Value"),
      ).toHaveFocus(),
    );
  });

  it("turns to a parameter just added", async () => {
    const user = await open(100);
    const form = within(screen.getByRole("form", { name: "Add parameter" }));
    await user.type(form.getByLabelText("Id"), "tills");
    await user.type(form.getByLabelText("Value"), "2");
    await user.click(form.getByRole("button", { name: "Add parameter" }));
    await waitFor(() => expect(shown()).toEqual(["tills"]));
  });

  it("has no filter or pages for a list of one page", async () => {
    await open(25);
    expect(shown()).toHaveLength(25);
    expect(screen.queryByRole("searchbox", { name: "Filter parameters" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Next parameters" })).toBeNull();
  });

  it("shows every row of a list that falls to one page while a filter is typed", async () => {
    const { fake, service, ...user } = await open(26);
    await user.type(screen.getByRole("searchbox", { name: "Filter parameters" }), "p26");
    expect(shown()).toEqual(["p26"]);
    service.outsideWrite((model) => {
      model.parameters = many(25).parameters;
    });
    act(() => fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "mcp" }));
    await waitFor(() =>
      expect(screen.queryByRole("searchbox", { name: "Filter parameters" })).toBeNull(),
    );
    expect(shown()).toHaveLength(25);
  });
});

it("finds the parameter of an issue by its whole id", () => {
  const at = (path: string): Issue => ({ ...outOfRange("p1"), path });
  const issues = [at("/parameters/p1/value"), at("/parameters/p11"), at("/parameters/a~1b/min")];
  issues.push(at("/parameters"), at("/components/0"));
  expect([...issuesByParameter(issues).keys()]).toEqual(["p1", "p11", "a/b"]);
});
