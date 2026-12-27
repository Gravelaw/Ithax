/** The screen of a routing model: its places as rows and its vehicles as forms (issue 627). */
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import template from "../../../../../templates/delivery_day/model.json";
import type { Issue, Model, Project } from "../../../api/types";
import { SettingsProvider } from "../../../settings/SettingsContext";
import { ModelService, PID } from "../../../test/fakeModel";
import { FakeService, issue, SETTINGS } from "../../../test/fakes";
import { CanvasScreen } from "../../CanvasScreen";

const PROJECT = { id: PID, name: "Round", available: true } as Project;
const DELIVERIES = template as unknown as Model;
const PARTS = template.components as unknown as NonNullable<Model["components"]>;

async function open(model: Model = DELIVERIES, issues: Issue[] = []) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model, revision: 1, validate: () => issues });
  fake.answer("GET /v1/schema", { "x-component-types": {} });
  const client = fake.client();
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <CanvasScreen client={client} project={PROJECT} toolbar={null} onGo={vi.fn()} />
    </SettingsProvider>,
  );
  await screen.findByRole("heading", { name: "Deliveries: stops, vehicles and depots" });
  return { fake, service, user: userEvent.setup() };
}

const box = (name: string) => screen.getByRole<HTMLInputElement>("textbox", { name });
const params = (service: ModelService, id: string) =>
  service.model.components?.find((part) => part.id === id)?.params;

describe("the screen of a routing model", () => {
  it("shows each stop with its times as times of day, and each depot and vehicle", async () => {
    await open();
    const stops = screen.getByRole("region", { name: /^Stops/ });
    expect(within(stops).getAllByRole("row")).toHaveLength(7);
    expect(box("Not before of cafe")).toHaveValue("8:30");
    expect(box("Not after of cafe")).toHaveValue("8:45");
    expect(box("Stay of cafe")).toHaveValue("10 min");
    expect(box("Not after of market")).toHaveValue("");
    expect(box("Not after of market")).toHaveAttribute("placeholder", "any time");
    const depots = screen.getByRole("region", { name: /^Depots/ });
    expect(within(depots).getAllByRole("row")).toHaveLength(2);
    const van = screen.getByRole("group", { name: "Vehicle van" });
    expect(within(van).getByLabelText("Starts at")).toHaveValue("bakery");
    expect(box("Capacity of van")).toHaveValue("10");
    expect(box("Speed, for each hour of van")).toHaveValue("30");
    expect(box("Leaves at or after of van")).toHaveValue("7:00");
  });

  it("saves what is typed in a row, as the model file writes it", async () => {
    const { service, user } = await open();
    const type = async (name: string, text: string) => {
      await user.clear(box(name));
      await user.type(box(name), `${text}{Enter}`);
    };
    await type("Not after of market", "9:15");
    await waitFor(() => expect(params(service, "market")?.latest).toBe("555 min"));
    await type("Stay of market", "5");
    await waitFor(() => expect(params(service, "market")?.service).toBe("5 min"));
    await type("Demand of market", "= trays");
    await waitFor(() => expect(params(service, "market")?.demand).toEqual({ $param: "trays" }));
    expect(box("Demand of market")).toHaveValue("= trays");
    await user.clear(box("Not after of market"));
    await user.tab();
    await waitFor(() => expect(params(service, "market")).not.toHaveProperty("latest"));
  });

  it("saves two cells typed one after the other, and keeps the focus through a new name", async () => {
    const { service, user } = await open();
    await user.clear(box("Name of cafe"));
    await user.type(box("Name of cafe"), "bistro");
    await user.tab();
    await user.keyboard("{Control>}a{/Control}4");
    await user.tab();
    await user.keyboard("{Control>}a{/Control}6");
    await user.tab();
    await waitFor(() => expect(params(service, "bistro")).toMatchObject({ x: 4, y: 6 }));
    expect(box("Demand of bistro")).toHaveFocus();
  });

  it("adds a stop, whose name takes the focus, and removes one", async () => {
    const { service, user } = await open();
    await user.click(screen.getByRole("button", { name: "Add stop" }));
    await waitFor(() => expect(box("Name of stop_1")).toHaveFocus());
    await user.click(screen.getByRole("button", { name: "Remove cafe" }));
    await waitFor(() => expect(params(service, "cafe")).toBeUndefined());
  });

  it("starts a new vehicle at the first depot", async () => {
    const { service, user } = await open();
    await user.click(screen.getByRole("button", { name: "Add vehicle" }));
    await waitFor(() => expect(params(service, "vehicle_1")).toEqual({ start: "bakery" }));
  });

  it("says what is missing in an empty model", async () => {
    await open({ ...DELIVERIES, components: [] });
    for (const said of ["No stops yet.", "No vehicles yet.", /^No depots yet\. Add one first/])
      expect(screen.getByText(said)).toBeVisible();
  });

  it("turns to the page of a stop with a problem, at its field", async () => {
    const stops = Array.from({ length: 60 }, (_, at) => ({
      id: `s${at}`,
      type: "stop",
      params: { x: at, y: 0 },
    }));
    const at = issue("E123", "Too small.", "/components/57/params/demand");
    const { user } = await open({ ...DELIVERIES, components: stops }, [at]);
    expect(screen.queryByRole("textbox", { name: "Name of s57" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: /Too small/ }));
    await waitFor(() => expect(box("Demand of s57")).toHaveFocus());
    expect(box("Demand of s57")).toHaveAttribute("aria-invalid", "true");
  });

  it("marks what another client added, changed and removed, each in its own list", async () => {
    const { fake, service } = await open();
    service.outsideWrite((model) => {
      const parts = (model.components ?? []).filter(({ id }) => id !== "cafe");
      model.components = [
        ...parts.map((part) =>
          part.id === "van" ? { ...part, params: { ...part.params, capacity: 12 } } : part,
        ),
        { id: "yard", type: "depot", params: { x: 1, y: 1 } },
      ];
    });
    act(() =>
      fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "script" }),
    );
    const inside = (name: RegExp) => within(screen.getByRole("region", { name }));
    expect(await inside(/^Stops/).findByText("Removed")).toBeVisible();
    expect(inside(/^Stops/).getByText("cafe")).toBeVisible();
    expect(inside(/^Vehicles/).getByText("Changed")).toBeVisible();
    expect(inside(/^Depots/).getByText("Added")).toBeVisible();
    expect(inside(/^Depots/).queryByText("Removed")).toBeNull();
  });

  it("says which of the distances and the times come from tables", async () => {
    const given = (params: Record<string, unknown>) =>
      PARTS.map((part) => (part.id === "bakery" ? { ...part, params } : part));
    const { service, fake } = await open({
      ...DELIVERIES,
      components: given({ distance_to: { cafe: 4, market: 9 } }),
    });
    expect(screen.getByText(/gives its distances in tables/)).toBeVisible();
    const depots = screen.getByRole("region", { name: /^Depots/ });
    expect(within(depots).getByRole("cell", { name: "2" })).toBeVisible();
    service.outsideWrite((model) => {
      model.components = given({ x: 0, y: 0, time_to: { cafe: "4 min" } });
    });
    act(() =>
      fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "script" }),
    );
    // The distances are still those of the coordinates.
    expect(await screen.findByText(/^Distances are straight lines.*times in tables/)).toBeVisible();
  });

  it("changes the first of two parts of one name alone, until it is renamed", async () => {
    const twin = { id: "cafe", type: "stop", params: { x: 50, y: 50 } };
    const at = issue("E123", "Too far.", "/components/8/params/x");
    const { service, user } = await open({ ...DELIVERIES, components: [...PARTS, twin] }, [at]);
    const [first, second] = screen.getAllByRole("textbox", { name: "East (x) of cafe" });
    expect(second).toHaveValue("50");
    expect(second).toHaveAttribute("readonly");
    await waitFor(() => expect(second).toHaveAttribute("aria-invalid", "true"));
    expect(first).not.toHaveAttribute("aria-invalid");
    expect(screen.getByText(/An earlier part is named cafe too/)).toBeVisible();
    // The problem leads to the second, whose value is wrong.
    await user.click(await screen.findByRole("button", { name: /Too far/ }));
    await waitFor(() => expect(second).toHaveFocus());
    const name = screen.getAllByRole("textbox", { name: "Name of cafe" })[0] as HTMLElement;
    await user.clear(name);
    await user.type(name, "bistro{Enter}");
    await waitFor(() => expect(box("East (x) of cafe")).not.toHaveAttribute("readonly"));
    await user.clear(box("East (x) of cafe"));
    await user.type(box("East (x) of cafe"), "9{Enter}");
    await waitFor(() => expect(params(service, "cafe")?.x).toBe(9));
    expect(params(service, "bistro")?.x).toBe(-3);
  });

  it("keeps what is typed in a vehicle's form while the model is being saved", async () => {
    const { fake, service, user } = await open();
    const release = fake.holdWrites();
    await user.clear(box("How many of van"));
    await user.type(box("How many of van"), "4");
    await user.tab();
    await user.keyboard("{Control>}a{/Control}15");
    await user.tab();
    release();
    await waitFor(() => expect(params(service, "van")).toMatchObject({ count: 4, capacity: 15 }));
    await user.clear(box("Speed, for each hour of van"));
    await user.type(box("Speed, for each hour of van"), "45{Enter}");
    await waitFor(() => expect(params(service, "van")?.speed).toBe("45 1/h"));
  });

  it("tells a number without its unit from one that has it, and gives it one", async () => {
    const bare = (part: (typeof PARTS)[number]) =>
      part.id === "van" ? { ...part, params: { ...part.params, speed: 30, max_time: "90" } } : part;
    const { service, user } = await open({ ...DELIVERIES, components: PARTS.map(bare) });
    expect(box("Longest time out of van")).toHaveValue("90 (no unit)");
    expect(box("Speed, for each hour of van")).toHaveValue("30 (no unit)");
    await user.clear(box("Speed, for each hour of van"));
    await user.type(box("Speed, for each hour of van"), "30{Enter}");
    await waitFor(() => expect(params(service, "van")?.speed).toBe("30 1/h"));
    await waitFor(() => expect(box("Speed, for each hour of van")).toHaveValue("30"));
  });

  it("asks for a place that was never given, and leads to it from Run", async () => {
    const parts = PARTS.map((part) => (part.id === "cafe" ? { ...part, params: { y: 2 } } : part));
    const at = parts.findIndex(({ id }) => id === "cafe");
    const lacks = issue("E122", "'cafe' is missing 'x'.", `/components/${at}/params/x`);
    const { user } = await open({ ...DELIVERIES, components: parts }, [lacks]);
    const cell = box("East (x) of cafe");
    await waitFor(() => expect(cell).toHaveAccessibleDescription("To fill in"));
    expect(cell).toBeRequired();
    expect(cell).not.toBeInvalid();
    await user.click(
      screen.getByRole("button", { name: "1 setting to fill in before you can run." }),
    );
    await waitFor(() => expect(cell).toHaveFocus());
  });

  it("leads from a problem of the whole fleet to what mends it", async () => {
    const whole = (code: string) => [issue(code, "It needs a vehicle.", "/components")];
    const first = await open(DELIVERIES, whole("W550"));
    await first.user.click(await screen.findByRole("button", { name: /The stops ask for more/ }));
    await waitFor(() => expect(box("Capacity of van")).toHaveFocus());
    cleanup();
    const components = PARTS.filter(({ type }) => type !== "vehicle");
    const { user } = await open({ ...DELIVERIES, components }, whole("E550"));
    await user.click(await screen.findByRole("button", { name: "Add a vehicle to run." }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Add vehicle" })).toHaveFocus());
  });

  it("asks for a depot when a vehicle has none to start at", async () => {
    const components = PARTS.filter(({ type }) => type !== "depot").map((part) =>
      part.type === "vehicle" ? { ...part, params: {} } : part,
    );
    const at = components.findIndex(({ type }) => type === "vehicle");
    const start = issue("E122", "'start' is required.", `/components/${at}/params/start`);
    const { user } = await open({ ...DELIVERIES, components }, [start]);
    const add = screen.getByRole("button", { name: "Add depot" });
    await user.click(await screen.findByRole("button", { name: "Add a depot to run." }));
    await waitFor(() => expect(add).toHaveFocus());
    const problem = screen.getByRole("button", { name: /van needs a depot to start at: add one/ });
    await user.click(problem);
    await waitFor(() => expect(add).toHaveFocus());
  });

  it("lists a part whose type is mistyped, to be removed", async () => {
    const parts = PARTS.map((part) => (part.id === "hotel" ? { ...part, type: "stpo" } : part));
    const at = issue("E120", "No type stpo.", "/components/4/type");
    const { service, user } = await open({ ...DELIVERIES, components: parts }, [at]);
    const others = within(screen.getByRole("region", { name: /^Other parts/ }));
    expect(await others.findByText("No type stpo.")).toBeVisible();
    await user.click(others.getByRole("button", { name: "Remove hotel" }));
    await waitFor(() => expect(params(service, "hotel")).toBeUndefined());
    expect(screen.queryByRole("region", { name: /^Other parts/ })).toBeNull();
  });

  it("has the parameters that a cell can take", async () => {
    await open();
    expect(screen.getByRole("heading", { name: "Parameters" })).toBeVisible();
  });
});
