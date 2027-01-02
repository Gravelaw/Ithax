/**
 * The Data screen (spec 3 "Screens" 3; flows B5b to B7b; `03-data.svg`) against the fake
 * service: import, units, removal, the fit with its histogram and table, and "Use for" with
 * the waiting question, under the Canvas's rules. The chart itself is ECharts, drawn in the
 * end-to-end test; here it is a stand-in that shows its name and option.
 */

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { describe, expect, it, vi } from "vitest";
import { ApiClient, type Uploader } from "../api/client";
import type { ComponentType, DataFile, FitBody, Model, Project } from "../api/types";
import { WAIT_MODEL } from "../canvas/ModelFrame";
import type { Draw } from "../charts/theme";
import { SettingsProvider } from "../settings/SettingsContext";
import componentTypeFixture from "../test/component-types.json";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { errorBody, FakeService, issue, ORIGIN, SETTINGS, TOKEN } from "../test/fakes";
import {
  columnFits,
  DataScreen,
  type Filling,
  targetsOf,
  usedText,
  usedValue,
  WAITING_QUESTION,
  WAITING_WARNING,
} from "./DataScreen";
import screenSource from "./DataScreen.tsx?raw";

const componentTypes = componentTypeFixture as unknown as Record<string, ComponentType>;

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

const PROJECT: Project = {
  id: PID,
  name: "Coffee shop",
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
const DATA = `/v1/projects/${PID}/data`;
const EDITS = `/v1/projects/${PID}/model/edits`;

function entry(name: string, unit: string | null = null, sha256 = "a".repeat(64)): DataFile {
  return {
    name,
    format: "csv",
    sheet: null,
    encoding: "utf-8",
    delimiter: ",",
    size: 40,
    sha256,
    imported: "2026-11-08T10:00:00.000Z",
    rows: 3,
    columns: [
      { name: "day", type: "text", unit: null, largest: null },
      { name: "minutes", type: "number", unit, largest: 3 },
    ],
  };
}

const FIT: FitBody = {
  file: "times.csv",
  column: "minutes",
  unit: "min",
  values: 3,
  score: "ks",
  candidates: [
    { distribution: { dist: "exponential", mean: "2.0 min" }, score: 0.12 },
    { distribution: { dist: "normal", mean: "2.0 min", sd: "1.0 min" }, score: 0.2 },
  ],
  histogram: { edges: [1, 2, 3], counts: [2, 1] },
};

function renderScreen(
  options: {
    files?: DataFile[];
    model?: Model;
    strict?: boolean;
    upload?: Uploader;
    filling?: Filling;
  } = {},
) {
  const fake = new FakeService();
  const service = new ModelService(fake, { model: options.model ?? coffeeShop(), revision: 1 });
  let files = options.files ?? [];
  const units: (string | null)[] = [];
  fake
    .on(`GET ${DATA}`, () => ({ status: 200, body: files }))
    .on(`POST ${DATA}`, (body) => {
      const form = body as FormData;
      const file = form.get("file") as File;
      units.push((form.get("units") as string | null) ?? null);
      const declared = JSON.parse((form.get("units") as string | null) ?? "{}") as Record<
        string,
        string | null
      >;
      const made = entry(file.name, declared.minutes ?? null, "b".repeat(64));
      files = [...files.filter((item) => item.name !== made.name), made];
      return {
        status: 200,
        body: {
          ...made,
          // The service's answer: the file as listed, with its worksheets and first rows.
          sheets: null,
          preview: [
            ["Mon", 1],
            ["Tue", 3],
            [null, 2],
          ],
        },
      };
    })
    .on(`PATCH ${DATA}/times.csv`, (body) => {
      const change = (body as { units: Record<string, string | null> }).units;
      units.push(JSON.stringify(change));
      files = files.map((item) =>
        item.name === "times.csv"
          ? {
              ...item,
              columns: item.columns.map((column) =>
                column.name in change ? { ...column, unit: change[column.name] ?? null } : column,
              ),
            }
          : item,
      );
      return { status: 200, body: files.find((item) => item.name === "times.csv") };
    })
    .on(`DELETE ${DATA}/times.csv`, () => {
      files = files.filter((item) => item.name !== "times.csv");
      return { status: 200, body: files };
    })
    .on(`GET ${DATA}/times.csv/preview`, () => ({
      status: 200,
      body: { file: "times.csv", preview: [["Wed", 2]] },
    }))
    .on(`POST ${DATA}/times.csv/fit`, () => ({ status: 200, body: FIT }));
  const go = vi.fn();
  const client =
    options.upload === undefined
      ? fake.client()
      : new ApiClient({
          origin: ORIGIN,
          token: TOKEN,
          fetch: fake.fetch,
          webSocket: fake.webSocket,
          upload: options.upload,
        });
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  const shown = (
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <DataScreen
        client={client}
        project={PROJECT}
        toolbar={toolbar}
        onGo={go}
        filling={options.filling ?? null}
      />
    </SettingsProvider>
  );
  // StrictMode, as `main.tsx` renders the app: effects set up, clean up and set up again.
  render(options.strict ? <StrictMode>{shown}</StrictMode> : shown);
  return { fake, service, go, toolbar, units, user: userEvent.setup({ applyAccept: false }) };
}

async function settled(toolbar: HTMLElement) {
  await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved"));
}

const csv = () => new File(["day,minutes\nMon,1\nTue,3\n,2\n"], "times.csv", { type: "text/csv" });

async function importFile(user: ReturnType<typeof userEvent.setup>) {
  await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
  await screen.findByRole("heading", { name: "times.csv" });
}

describe("files", () => {
  it("imports a picked file, shows its columns and first rows, and lists it", async () => {
    const { fake, toolbar, user } = renderScreen();
    expect(await screen.findByText("No files imported yet.")).toBeVisible();
    await settled(toolbar);
    await importFile(user);
    const form = fake.requested("POST", DATA)[0]?.body as FormData;
    expect((form.get("file") as File).name).toBe("times.csv");
    expect(form.has("units")).toBe(false);
    expect(screen.getByRole("rowheader", { name: "minutes" })).toBeVisible();
    expect(screen.getByRole("cell", { name: "Mon" })).toBeVisible();
    expect(screen.getByRole("button", { name: /times\.csv 2 columns · 3 rows/ })).toHaveAttribute(
      "aria-current",
      "true",
    );
    // Validation is asked again: a data reference may now be met.
    await waitFor(() =>
      expect(fake.requested("POST", `/v1/projects/${PID}/validate`).length).toBeGreaterThan(1),
    );
  });

  const screenArea = () => document.querySelector(".data-screen") as HTMLElement;
  const dropInput = () => document.querySelector(".drop-cover input") as HTMLInputElement;
  const cover = () => screen.queryByText("Drop a CSV, Excel or Parquet file to import it");
  const enter = (types = ["Files"]) =>
    fireEvent.dragEnter(screenArea(), { dataTransfer: { types } });
  /** What a browser does when files are let go on the cover's file input. */
  function drop(...files: File[]) {
    fireEvent.drop(dropInput(), { dataTransfer: { types: ["Files"], files } });
    fireEvent.change(dropInput(), { target: { files } });
  }

  it("imports a file dropped on the screen by the button's route", async () => {
    const { fake, toolbar } = renderScreen();
    await screen.findByText("No files imported yet.");
    await settled(toolbar);
    enter();
    expect(cover()).toBeVisible();
    fireEvent.dragEnter(dropInput(), { dataTransfer: { types: ["Files"] } });
    fireEvent.dragLeave(dropInput());
    expect(cover()).toBeNull();
    // Off again when the drag goes on, or out, without ever reaching the input.
    const files = { dataTransfer: { types: ["Files"] } };
    enter();
    fireEvent.dragEnter(document.body, files);
    fireEvent.dragLeave(screenArea(), files);
    expect(cover()).toBeNull();
    enter();
    fireEvent.dragLeave(screenArea(), files);
    expect(cover()).toBeNull();
    // On while it goes from one child to the next.
    enter();
    fireEvent.dragEnter(screen.getByText("No files imported yet."), files);
    fireEvent.dragLeave(screenArea(), files);
    expect(cover()).toBeVisible();
    fireEvent.dragEnter(dropInput(), files);
    drop(csv());
    expect(cover()).toBeNull();
    // One request at a time, as with the button: no drop is taken until it is answered.
    enter();
    expect(cover()).toBeNull();
    expect(dropInput()).toBeDisabled();
    await screen.findByRole("heading", { name: "times.csv" });
    expect(screen.getByRole("cell", { name: "Mon" })).toBeVisible();
    const sent = fake.requested("POST", DATA);
    expect(sent.map(({ body }) => ((body as FormData).get("file") as File).name)).toEqual([
      "times.csv",
    ]);
  });

  it("says in words why a drop is not imported, and leaves other drags alone", async () => {
    const { fake, toolbar } = renderScreen();
    await settled(toolbar);
    drop(new File(["x"], "notes.pdf"));
    expect(
      await screen.findByText(
        "notes.pdf was not imported: it is not a CSV, Excel (.xlsx) or Parquet file.",
      ),
    ).toBeVisible();
    drop(csv(), csv());
    expect(
      await screen.findByText(
        "Nothing was imported: 2 files were dropped. Drop one file at a time.",
      ),
    ).toBeVisible();
    const folder = { webkitGetAsEntry: () => ({ isDirectory: true, name: "2026" }) };
    fireEvent.drop(dropInput(), { dataTransfer: { types: ["Files"], items: [folder] } });
    expect(
      await screen.findByText("Nothing was imported: 2026 is a folder. Drop one file at a time."),
    ).toBeVisible();
    enter(["text/plain"]);
    expect(cover()).toBeNull();
    // WebKitGTK shows a dragged file as its address alone.
    enter(["text/uri-list", "text/html"]);
    expect(cover()).toBeVisible();
    expect(fake.requested("POST", DATA)).toEqual([]);
  });

  it("changes a unit in the column index, not importing the file again, and undoes it", async () => {
    const { fake, units, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("min"),
    );
    expect(fake.requested("POST", DATA)).toHaveLength(1);
    expect(fake.requested("PATCH", `${DATA}/times.csv`)[0]?.body).toEqual({
      units: { minutes: "min" },
    });
    const told = screen.getByRole("status", { name: "" });
    expect(told).toHaveTextContent("The unit of minutes is now");
    await user.click(within(told).getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue(""),
    );
    expect(units).toEqual([null, '{"minutes":"min"}', '{"minutes":null}']);
  });

  it("drops the unit's Undo when the file is imported again (review of pull request 490)", async () => {
    const { user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    expect(await screen.findByText(/The unit of/)).toBeVisible();
    await importFile(user);
    await waitFor(() => expect(screen.queryByText(/The unit of/)).toBeNull());
  });

  it("drops the unit's Undo when the file is removed, though the same entry is listed again", async () => {
    // Review of pull request 490: another window imports the same file again, so the
    // listing read on the data event matches the Undo's entry; only the removal clears it.
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    expect(await screen.findByText(/The unit of/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Remove times.csv" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remove" }));
    await screen.findByText("No files imported yet.");
    fake.on(`GET ${DATA}`, () => ({
      status: 200,
      body: [entry("times.csv", "min", "b".repeat(64))],
    }));
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    await screen.findByRole("heading", { name: "times.csv" });
    expect(screen.queryByText(/The unit of/)).toBeNull();
  });

  it("keeps the unit's Undo through its own data event, and drops it for another window's", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    expect(await screen.findByText(/The unit of/)).toBeVisible();
    const socket = fake.sockets.find((item) => item.url.endsWith("/events"));
    socket?.emit({ type: "data", file: "times.csv", change: "units", client: "ui" });
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(2));
    expect(screen.getByText(/The unit of/)).toBeVisible();
    fake.on(`GET ${DATA}`, () => ({
      status: 200,
      body: [entry("times.csv", "h", "b".repeat(64))],
    }));
    socket?.emit({ type: "data", file: "times.csv", change: "units", client: "ui" });
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("h"),
    );
    expect(screen.queryByText(/The unit of/)).toBeNull();
  });

  it("changes a unit of a file imported elsewhere, with no file picked", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv")] });
    await screen.findByRole("heading", { name: "times.csv" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "h");
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("h"),
    );
    expect(fake.requested("POST", DATA)).toHaveLength(0);
    expect(fake.requested("PATCH", `${DATA}/times.csv`)).toHaveLength(1);
  });

  it("shows the service's refusal of a file as its issue", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    fake.answer(
      `POST ${DATA}`,
      errorBody("E189", "Row 2 has a cell beyond the header.", [
        issue("E189", "Row 2 has a cell beyond the header.", "/file"),
      ]),
      400,
    );
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    expect(await screen.findByRole("alert")).toHaveTextContent("E189");
    expect(screen.getByText("Row 2 has a cell beyond the header.")).toBeVisible();
    expect(screen.getByText("No files imported yet.")).toBeVisible();
  });

  it("offers no fit for a plan, and says where its numbers go (issue 822)", async () => {
    const model = { ...coffeeShop(), domain: "optimization" };
    const { user, go } = renderScreen({ files: [entry("old.csv")], model });
    await screen.findByRole("heading", { name: "old.csv" });
    expect(screen.queryByText(/[Ff]it a distribution/)).toBeNull();
    expect(screen.queryByRole("radio", { name: /^Fit / })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Fit" })).toBeNull();
    expect(screen.getByText(/paste them into the plan/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Go to the model" }));
    expect(go).toHaveBeenCalled();
  });

  it("names the file a problem is about, over the one shown (issue 754)", async () => {
    const { fake, user } = renderScreen({ files: [entry("old.csv")] });
    await screen.findByRole("heading", { name: "old.csv" });
    const refusal = errorBody("E189", "It has no rows.", [
      issue("E189", "It has no rows.", "/file"),
    ]);
    fake.answer(`POST ${DATA}`, refusal, 400);
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    expect(await screen.findByText("times.csv was not imported.")).toBeVisible();
    fake.answer(`POST ${DATA}/old.csv/fit`, refusal, 400);
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByText("old.csv has no fit of minutes.")).toBeVisible();
    fake.answer(`PATCH ${DATA}/old.csv`, refusal, 400);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    expect(await screen.findByText("old.csv keeps the unit of minutes it had.")).toBeVisible();
    fake.answer(`DELETE ${DATA}/old.csv`, refusal, 400);
    await user.click(screen.getByRole("button", { name: "Remove old.csv" }));
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("old.csv was not removed.")).toBeVisible();
    // With no answer, what became of the file is not known, and is not said.
    fake.on(`POST ${DATA}`, () => "unreachable");
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    expect(await screen.findByText("The service did not answer about times.csv.")).toBeVisible();
    expect(screen.queryByText(/was not imported/)).toBeNull();
  });

  const pressed = (name: string) => screen.getByRole("button", { name });
  it.each<[string, string, (user: ReturnType<typeof userEvent.setup>) => Promise<void>]>([
    ["a fit", `POST ${DATA}/old.csv/fit`, (user) => user.click(pressed("Fit a distribution"))],
    [
      "a unit change",
      `PATCH ${DATA}/old.csv`,
      (user) =>
        user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min"),
    ],
    [
      "a removal",
      `DELETE ${DATA}/old.csv`,
      async (user) => {
        await user.click(pressed("Remove old.csv"));
        await user.click(pressed("Remove"));
      },
    ],
  ])("says a file is no longer imported when %s does not find it (issue 754)", async (...row) => {
    const [, route, act] = row;
    const { fake, user } = renderScreen({ files: [entry("old.csv")] });
    await screen.findByRole("heading", { name: "old.csv" });
    fake.answer(route, errorBody("E185", "The project has no imported file 'old.csv'."), 404);
    await act(user);
    expect(await screen.findByText("old.csv is no longer imported.")).toBeVisible();
    expect(screen.queryByText(/has no fit|keeps the unit|was not removed/)).toBeNull();
  });

  it("lists a file imported in another window when the data event comes (issue 266)", async () => {
    const { fake } = renderScreen();
    await screen.findByText("No files imported yet.");
    fake.on(`GET ${DATA}`, () => ({ status: 200, body: [entry("times.csv")] }));
    const socket = fake.sockets.find((item) => item.url.endsWith("/events"));
    socket?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    expect(await screen.findByRole("heading", { name: "times.csv" })).toBeVisible();
    expect(fake.requested("GET", DATA)).toHaveLength(2);
  });

  it("shows how much of the file is sent, then that it is read (issue 117)", async () => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    let progress: (sent: number, total: number) => void = () => undefined;
    // The screen's fake service, once it is drawn; the upload sends through it when released.
    let service: FakeService | undefined;
    const upload: Uploader = async (url, init, onProgress) => {
      progress = onProgress;
      await held;
      return (service as FakeService).fetch(url, init);
    };
    const { fake, user } = renderScreen({ upload });
    service = fake;
    await screen.findByText("No files imported yet.");
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    const bar = await screen.findByRole("progressbar", { name: "Sending times.csv" });
    expect(bar).toHaveAttribute("value", "0");
    act(() => progress(13, 26));
    expect(bar).toHaveAttribute("value", "13");
    const share = screen.getByText("50%");
    expect(share).toBeVisible();
    // One status while it sends, as "Waiting for the service…" was; the share is not in it,
    // nor inside it, or each step would be announced (review of PR 543).
    const sending = screen
      .getAllByRole("status")
      .filter((status) => status.textContent?.startsWith("Sending"));
    expect(sending.map((status) => status.textContent)).toEqual(["Sending times.csv"]);
    expect(share.closest('[role="status"]')).toBeNull();
    act(() => progress(26, 26));
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(screen.getByText("Reading times.csv…")).toBeVisible();
    release();
    await screen.findByRole("heading", { name: "times.csv" });
    expect(screen.queryByText("Reading times.csv…")).toBeNull();
  });

  it("says the service is waited for after an import or a re-read, not the file read (review of PR 543)", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const waitsAfter = async (unit: string) => {
      // The next action, a unit change held by the service, says it waits for it.
      const release = fake.hold(`PATCH ${DATA}/times.csv`);
      await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), unit);
      expect(await screen.findByText("Waiting for the service…")).toBeVisible();
      expect(screen.queryByText(/^Reading times\.csv/)).toBeNull();
      release();
      await waitFor(() => expect(screen.queryByText("Waiting for the service…")).toBeNull());
    };
    await importFile(user);
    await waitsAfter("min");
    await user.selectOptions(screen.getByRole("combobox", { name: "Encoding" }), "windows-1252");
    // The re-read, then its units sent again: two imports, then nothing pending.
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(3));
    await waitFor(() => expect(screen.queryByText(/^Reading times\.csv/)).toBeNull());
    await waitsAfter("h");
  });

  it("reads a CSV again in a chosen encoding, keeping its delimiter, without its units", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    const encoding = screen.getByRole("combobox", { name: "Encoding" });
    expect(encoding).toHaveValue("utf-8");
    expect(screen.getByRole("combobox", { name: "Delimiter" })).toHaveValue(",");
    await user.selectOptions(encoding, "windows-1252");
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(2));
    const form = fake.requested("POST", DATA)[1]?.body as FormData;
    expect(form.get("encoding")).toBe("windows-1252");
    expect(form.get("delimiter")).toBe(",");
    expect(form.has("units")).toBe(false);
  });

  it("offers to read a refused CSV again with an encoding chosen", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const message =
      "The file is not UTF-8 text, so it cannot be read without choosing its encoding.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    const choice = await screen.findByRole("group", { name: "Read times.csv as" });
    expect(within(choice).getByRole("combobox", { name: "Encoding" })).toHaveValue("");
    fake.on(`POST ${DATA}`, () => ({
      status: 200,
      body: { ...entry("times.csv"), encoding: "windows-1252", preview: [["Mon", 1]] },
    }));
    await user.selectOptions(
      within(choice).getByRole("combobox", { name: "Encoding" }),
      "windows-1252",
    );
    await screen.findByRole("heading", { name: "times.csv" });
    const form = fake.requested("POST", DATA)[1]?.body as FormData;
    expect(form.get("encoding")).toBe("windows-1252");
    expect(form.has("delimiter")).toBe(false);
    expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull();
    expect(screen.getByRole("group", { name: "Read as" })).toBeVisible();
    // The offer's select had the focus; it moves to the listed file's (WCAG 2.4.3, review
    // of pull request 488).
    expect(document.activeElement).toBe(
      within(screen.getByRole("group", { name: "Read as" })).getByRole("combobox", {
        name: "Encoding",
      }),
    );
  });

  it.each([
    ["is refused", { status: 400, body: errorBody("E186", "The project cannot be written.", []) }],
    ["cannot reach the service", "unreachable" as const],
  ])(
    "moves the focus to the import control when a read from the offer %s",
    async (_what, answer) => {
      // Review of pull request 488: whichever way the offer goes, its select had the focus.
      const { fake, user } = renderScreen();
      await screen.findByText("No files imported yet.");
      const message = "The file is not UTF-8 text.";
      fake.answer(
        `POST ${DATA}`,
        errorBody("E189", message, [issue("E189", message, "/file")]),
        400,
      );
      await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
      const choice = await screen.findByRole("group", { name: "Read times.csv as" });
      fake.on(`POST ${DATA}`, () => answer);
      await user.selectOptions(within(choice).getByRole("combobox", { name: "Encoding" }), "utf-8");
      await waitFor(() =>
        expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull(),
      );
      expect(document.activeElement).toBe(screen.getByLabelText("Import CSV, Excel or Parquet"));
    },
  );

  it("moves the focus to the import control, not a listed file's encoding, after a refused read", async () => {
    // Review of pull request 488: a listed CSV has an encoding select to go to, but a refused
    // read leaves the user with its problem, so the focus goes to the import control.
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    const message = "The file is not UTF-8 text.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    const choice = await screen.findByRole("group", { name: "Read times.csv as" });
    fake.answer(`POST ${DATA}`, errorBody("E186", "The project cannot be written.", []), 400);
    await user.selectOptions(within(choice).getByRole("combobox", { name: "Encoding" }), "utf-8");
    await waitFor(() =>
      expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull(),
    );
    expect(screen.getByRole("group", { name: "Read as" })).toBeVisible();
    expect(document.activeElement).toBe(screen.getByLabelText("Import CSV, Excel or Parquet"));
  });

  it("drops the offer when the listed file's unit is changed", async () => {
    // Review of pull request 488: the unit change lists the file anew, so a read from the
    // offer would replace the file whose unit was just set.
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    const message = "The file is not UTF-8 text.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    await screen.findByRole("group", { name: "Read times.csv as" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() => expect(fake.requested("PATCH", `${DATA}/times.csv`)).toHaveLength(1));
    await waitFor(() =>
      expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull(),
    );
  });

  it("drops the offer to read a refused CSV again when another file is refused", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    fake.answer(`POST ${DATA}`, errorBody("E189", "No.", [issue("E189", "No.", "/file")]), 400);
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), csv());
    await screen.findByRole("group", { name: "Read times.csv as" });
    fake.answer(`POST ${DATA}`, errorBody("E189", "No.", [issue("E189", "No.", "/file")]), 400);
    const workbook = new File(["PK"], "log.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), workbook);
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(2));
    await waitFor(() =>
      expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull(),
    );
  });

  it("keeps the choice a refused re-read sent in its offer (review of pull request 488)", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    const message = "The file is not text in the encoding shift_jis.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    await user.selectOptions(screen.getByRole("combobox", { name: "Encoding" }), "shift_jis");
    const choice = await screen.findByRole("group", { name: "Read times.csv as" });
    expect(within(choice).getByRole("combobox", { name: "Encoding" })).toHaveValue("shift_jis");
    expect(within(choice).getByRole("combobox", { name: "Delimiter" })).toHaveValue(",");
  });

  it("offers no re-read when a unit change is refused", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    const message = "The unit of the column 'minutes' is not one of s, min, h, d or null.";
    fake.answer(
      `PATCH ${DATA}/times.csv`,
      errorBody("E184", message, [issue("E184", message, "/units/minutes")]),
      400,
    );
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    expect(await screen.findByRole("alert")).toHaveTextContent("E184");
    expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull();
  });

  it("keeps the units when a byte order mark decides the encoding over the choice", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() => expect(fake.requested("PATCH", `${DATA}/times.csv`)).toHaveLength(1));
    // The service reads the file as its byte order mark says, with the same columns.
    fake.on(`POST ${DATA}`, (body) => {
      const units = (body as FormData).get("units") as string | null;
      const minutes = units === null ? null : (JSON.parse(units) as { minutes: string }).minutes;
      return {
        status: 200,
        body: { ...entry("times.csv", minutes), encoding: "utf-16-le", preview: [["Mon", 1]] },
      };
    });
    await user.selectOptions(screen.getByRole("combobox", { name: "Encoding" }), "windows-1252");
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(3));
    const again = fake.requested("POST", DATA)[2]?.body as FormData;
    expect(again.get("units")).toBe('{"minutes":"min"}');
    expect(
      await screen.findByText(/starts with a byte order mark.*the encoding chosen was not used/),
    ).toBeVisible();
    expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("min");
  });

  it("keeps the units when the file is read from the offer after a refused re-read", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() => expect(fake.requested("PATCH", `${DATA}/times.csv`)).toHaveLength(1));
    const message = "The file is not text in the encoding shift_jis.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    await user.selectOptions(screen.getByRole("combobox", { name: "Encoding" }), "shift_jis");
    const choice = await screen.findByRole("group", { name: "Read times.csv as" });
    fake.on(`POST ${DATA}`, (body) => {
      const units = (body as FormData).get("units") as string | null;
      const minutes = units === null ? null : (JSON.parse(units) as { minutes: string }).minutes;
      return { status: 200, body: { ...entry("times.csv", minutes), preview: [["Mon", 1]] } };
    });
    await user.selectOptions(within(choice).getByRole("combobox", { name: "Encoding" }), "utf-8");
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(4));
    const read = fake.requested("POST", DATA)[3]?.body as FormData;
    expect(read.get("units")).toBe('{"minutes":"min"}');
  });

  it("applies the read when sending the units again is refused", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() => expect(fake.requested("PATCH", `${DATA}/times.csv`)).toHaveLength(1));
    const message = "The units could not be taken.";
    fake.on(`POST ${DATA}`, (body) =>
      (body as FormData).has("units")
        ? {
            status: 400,
            body: errorBody("E184", message, [issue("E184", message, "/units/minutes")]),
          }
        : {
            status: 200,
            body: { ...entry("times.csv"), delimiter: ";", preview: [["Mon", 1]] },
          },
    );
    await user.selectOptions(screen.getByRole("combobox", { name: "Delimiter" }), ";");
    expect(await screen.findByRole("alert")).toHaveTextContent("E184");
    // The read was applied: the listing shows how it was read, and no re-read is offered.
    expect(screen.getByRole("combobox", { name: "Delimiter" })).toHaveValue(";");
    expect(screen.queryByRole("group", { name: "Read times.csv as" })).toBeNull();
    expect(screen.getByText("times.csv was read without its units.")).toBeVisible();
  });

  it("clears the offer of a decomposed file name when the file is listed composed", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const message = "The file is not UTF-8 text.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    const decomposed = new File(["minutes\n1\n"], "zeita\u0308.csv", { type: "text/csv" });
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), decomposed);
    const choice = await screen.findByRole("group", { name: "Read zeit\u00e4.csv as" });
    fake.on(`POST ${DATA}`, () => ({
      status: 200,
      body: { ...entry("zeit\u00e4.csv"), encoding: "windows-1252", preview: [["Mon", 1]] },
    }));
    await user.selectOptions(
      within(choice).getByRole("combobox", { name: "Encoding" }),
      "windows-1252",
    );
    await screen.findByRole("heading", { name: "zeit\u00e4.csv" });
    expect(screen.queryByRole("group", { name: /^Read zeit/ })).toBeNull();
  });

  it("sends no units when another file picked under a listed name is read from the offer", async () => {
    // Review of pull request 488: the listed units belong to the bytes they were imported
    // with, not to another file of the same name.
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() => expect(fake.requested("PATCH", `${DATA}/times.csv`)).toHaveLength(1));
    const message = "The file is not UTF-8 text.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    const other = new File(["minutes\n1\n"], "times.csv", { type: "text/csv" });
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), other);
    const choice = await screen.findByRole("group", { name: "Read times.csv as" });
    fake.on(`POST ${DATA}`, () => ({
      status: 200,
      body: { ...entry("times.csv"), preview: [["Mon", 1]] },
    }));
    await user.selectOptions(within(choice).getByRole("combobox", { name: "Encoding" }), "utf-8");
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(3));
    await screen.findByRole("heading", { name: "times.csv" });
    const sent = fake.requested("POST", DATA).slice(1);
    expect(sent.map((request) => (request.body as FormData).get("file"))).toEqual([other, other]);
    expect(sent.map((request) => (request.body as FormData).has("units"))).toEqual([false, false]);
  });

  // Every refusal no encoding or delimiter changes: a new one belongs in this table and in
  // `readsAnotherWay` (reviews of pull request 488).
  it.each([
    ["a file name the service refuses", "E184", "/file", 400, 0, "times.csv"],
    ["a project that cannot be used", "E186", "", 400, 0, "times.csv"],
    ["a file larger than 64 MiB", "E189", "/file", 400, 64 * 2 ** 20 + 1, "times.csv"],
    ["a workbook whose sheet cannot be read", "E189", "/file", 400, 0, "log.xlsx"],
  ])(
    "offers no re-read for %s, which no encoding changes",
    async (_what, code, path, status, size, name) => {
      const { fake, user } = renderScreen();
      await screen.findByText("No files imported yet.");
      const message = "The file cannot be taken.";
      const issues = path === "" ? [] : [issue(code, message, path)];
      const body = errorBody(code, message, issues);
      // A workbook's refusal names its worksheets, as the service's does (#489).
      const sent = name.endsWith(".xlsx") ? { ...body, sheets: ["Notes", "Repairs"] } : body;
      fake.answer(`POST ${DATA}`, sent, status);
      const picked = name.endsWith(".xlsx")
        ? new File(["PK"], name, {
            type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          })
        : csv();
      if (size > 0) Object.defineProperty(picked, "size", { value: size });
      await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), picked);
      expect(await screen.findByRole("alert")).toHaveTextContent(code);
      expect(screen.queryByRole("group", { name: /^Read .+ as$/ })).toBeNull();
    },
  );

  it("sends every request as an action or a read of its order (review of pull request 496; issue 589)", () => {
    // A request sent past `act` or `read` would let a listing put back what it changed.
    expect(screenSource).toMatch(/client\.listData\(/);
    expect(screenSource).not.toMatch(/client\.\w+\([^)]*\)\s*\.then\(|void client\./);
  });

  it("asks for the file again to read a file imported elsewhere another way", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv")] });
    await screen.findByRole("heading", { name: "times.csv" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Delimiter" }), ";");
    expect(
      screen.getByText("To read times.csv another way, import it again in this window first."),
    ).toBeVisible();
    expect(fake.requested("POST", DATA)).toHaveLength(0);
  });

  it("offers no encoding and no worksheet for a Parquet file (issue 117)", async () => {
    renderScreen({
      files: [
        {
          ...entry("log.parquet"),
          format: "parquet",
          sheet: null,
          encoding: null,
          delimiter: null,
        },
      ],
    });
    await screen.findByRole("heading", { name: "log.parquet" });
    expect(screen.queryByRole("group", { name: "Read as" })).toBeNull();
    expect(screen.queryByText(/worksheet/)).toBeNull();
    expect(screen.getByLabelText("Import CSV, Excel or Parquet")).toHaveAttribute(
      "accept",
      expect.stringContaining(".parquet"),
    );
  });

  it("offers no encoding for an Excel file", async () => {
    renderScreen({
      files: [
        { ...entry("log.xlsx"), format: "xlsx", sheet: "Log", encoding: null, delimiter: null },
      ],
    });
    await screen.findByRole("heading", { name: "log.xlsx" });
    expect(screen.queryByRole("group", { name: "Read as" })).toBeNull();
  });

  it("reads a workbook again from another worksheet its import named (issue 260)", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const workbook = (sheet: string) => ({
      ...entry("log.xlsx"),
      format: "xlsx",
      sheet,
      encoding: null,
      delimiter: null,
      sheets: ["Log", "Summary"],
      preview: [["Mon", 1]],
    });
    fake.on(`POST ${DATA}`, (body) => ({
      status: 200,
      body: workbook(((body as FormData).get("sheet") as string | null) ?? "Log"),
    }));
    const file = new File(["PK"], "log.xlsx");
    await user.upload(screen.getByLabelText("Import CSV, Excel or Parquet"), file);
    const choice = await screen.findByRole("group", { name: "Read from" });
    const sheet = within(choice).getByRole("combobox", { name: "Worksheet" });
    expect(sheet).toHaveValue("Log");
    expect(
      within(sheet)
        .getAllByRole("option")
        .map((item) => item.textContent),
    ).toEqual(["Log", "Summary"]);
    expect(screen.queryByRole("combobox", { name: "Encoding" })).toBeNull();
    await user.selectOptions(sheet, "Summary");
    await waitFor(() => expect(fake.requested("POST", DATA)).toHaveLength(2));
    const form = fake.requested("POST", DATA)[1]?.body as FormData;
    expect(form.get("sheet")).toBe("Summary");
    expect(form.has("encoding") || form.has("delimiter") || form.has("units")).toBe(false);
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Worksheet" })).toHaveValue("Summary"),
    );
  });

  it("ends what this window's import gave when another window imports the file (review of PR 534)", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const workbook = {
      ...entry("log.xlsx"),
      format: "xlsx" as const,
      sheet: "Log",
      encoding: null,
      delimiter: null,
    };
    fake.on(`POST ${DATA}`, () => ({
      status: 200,
      body: { ...workbook, sheets: ["Log", "Summary"], preview: [["Mon", 1]] },
    }));
    await user.upload(
      screen.getByLabelText("Import CSV, Excel or Parquet"),
      new File(["PK"], "log.xlsx"),
    );
    expect(await screen.findByRole("combobox", { name: "Worksheet" })).toHaveValue("Log");
    expect(screen.getByRole("cell", { name: "Mon" })).toBeVisible();
    const socket = fake.sockets.find((item) => item.url.endsWith("/events"));
    // This window's own import, listed by its data event: what it gave stays.
    fake.on(`GET ${DATA}`, () => ({ status: 200, body: [workbook] }));
    const asked = fake.requested("GET", DATA).length;
    socket?.emit({ type: "data", file: "log.xlsx", change: "imported", client: "ui" });
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(asked + 1));
    expect(screen.getByRole("combobox", { name: "Worksheet" })).toHaveValue("Log");
    // Another window imports another log.xlsx, read from its second worksheet.
    const theirs = { ...workbook, sheet: "Week 2", sha256: "c".repeat(64) };
    fake.on(`GET ${DATA}`, () => ({ status: 200, body: [theirs] }));
    socket?.emit({ type: "data", file: "log.xlsx", change: "imported", client: "mcp" });
    expect(
      await screen.findByText(/To read another, import the file again in this window\./),
    ).toBeVisible();
    expect(screen.queryByRole("combobox", { name: "Worksheet" })).toBeNull();
    expect(screen.getByText("Week 2", { selector: ".mono" })).toBeVisible();
    // Its preview and the file picked here go too: nothing re-imports the older file.
    expect(screen.queryByRole("cell", { name: "Mon" })).toBeNull();
    expect(fake.requested("POST", DATA)).toHaveLength(1);
  });

  it("ends this window's import when another window imports the same bytes again", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    // This window's import answered with b*64; the other window's has the same bytes, read
    // from another worksheet, at a later time (second review of pull request 534).
    const workbook = {
      ...entry("log.xlsx", null, "b".repeat(64)),
      format: "xlsx" as const,
      sheet: "Log",
      encoding: null,
      delimiter: null,
    };
    fake.on(`POST ${DATA}`, () => ({
      status: 200,
      body: { ...workbook, sheets: ["Log", "Week 2"], preview: [["Mon", 1]] },
    }));
    await user.upload(
      screen.getByLabelText("Import CSV, Excel or Parquet"),
      new File(["PK"], "log.xlsx"),
    );
    expect(await screen.findByRole("combobox", { name: "Worksheet" })).toHaveValue("Log");
    const again = { ...workbook, sheet: "Week 2", imported: "2026-11-09T10:00:00.000Z" };
    fake.on(`GET ${DATA}`, () => ({ status: 200, body: [again] }));
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "log.xlsx", change: "imported", client: "mcp" });
    expect(
      await screen.findByText(/To read another, import the file again in this window\./),
    ).toBeVisible();
    expect(screen.queryByRole("combobox", { name: "Worksheet" })).toBeNull();
    expect(screen.queryByRole("cell", { name: "Mon" })).toBeNull();
  });

  it("shows the first rows of a file listed before this visit (issue 888)", async () => {
    const { fake } = renderScreen({ files: [entry("times.csv")] });
    expect(await screen.findByRole("cell", { name: "Wed" })).toBeVisible();
    expect(fake.requested("GET", `${DATA}/times.csv/preview`)).toHaveLength(1);
  });

  it("says why the first rows of a listed file are not shown (issue 888)", async () => {
    renderScreen({ files: [entry("other.csv")] });
    expect(await screen.findByText("The first rows of other.csv were not read.")).toBeVisible();
  });

  it("asks for the file again to read a CSV another window imported anew", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    fake.on(`GET ${DATA}`, () => ({
      status: 200,
      body: [{ ...entry("times.csv"), imported: "2026-11-09T10:00:00.000Z" }],
    }));
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "times.csv", change: "imported", client: "mcp" });
    expect(await screen.findByRole("cell", { name: "Wed" })).toBeVisible();
    await user.selectOptions(screen.getByRole("combobox", { name: "Delimiter" }), ";");
    expect(
      screen.getByText("To read times.csv another way, import it again in this window first."),
    ).toBeVisible();
    expect(fake.requested("POST", DATA)).toHaveLength(1);
  });

  it("names the worksheet of a workbook imported elsewhere, and how to read another", async () => {
    renderScreen({
      files: [
        { ...entry("log.xlsx"), format: "xlsx", sheet: "Log", encoding: null, delimiter: null },
      ],
    });
    await screen.findByRole("heading", { name: "log.xlsx" });
    expect(screen.queryByRole("combobox", { name: "Worksheet" })).toBeNull();
    expect(
      screen.getByText(/To read another, import the file again in this window\./),
    ).toBeVisible();
    expect(screen.getByText("Log", { selector: ".mono" })).toBeVisible();
  });

  it("offers the worksheets a refused workbook names, and reads the one chosen", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const message = "The first worksheet, 'Notes', holds no table.";
    fake.answer(
      `POST ${DATA}`,
      {
        ...errorBody("E189", message, [issue("E189", message, "/file")]),
        sheets: ["Notes", "Log"],
      },
      400,
    );
    await user.upload(
      screen.getByLabelText("Import CSV, Excel or Parquet"),
      new File(["PK"], "log.xlsx"),
    );
    const choice = await screen.findByRole("group", { name: "Read log.xlsx from" });
    const sheet = within(choice).getByRole("combobox", { name: "Worksheet" });
    expect(sheet).toHaveValue("");
    expect(within(sheet).getByRole("option", { name: "Choose a worksheet" })).toBeInTheDocument();
    fake.on(`POST ${DATA}`, () => ({
      status: 200,
      body: {
        ...entry("log.xlsx"),
        format: "xlsx",
        sheet: "Log",
        encoding: null,
        delimiter: null,
        sheets: ["Notes", "Log"],
        preview: [["Mon", 1]],
      },
    }));
    await user.selectOptions(sheet, "Log");
    await screen.findByRole("heading", { name: "log.xlsx" });
    const sent = fake.requested("POST", DATA)[1]?.body as FormData;
    expect(sent.get("sheet")).toBe("Log");
    expect(screen.queryByRole("group", { name: "Read log.xlsx from" })).toBeNull();
    expect(screen.getByRole("combobox", { name: "Worksheet" })).toHaveValue("Log");
  });

  it("offers no worksheet for a refused workbook whose refusal names none", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    const message = "The file is not a workbook.";
    fake.answer(`POST ${DATA}`, errorBody("E189", message, [issue("E189", message, "/file")]), 400);
    await user.upload(
      screen.getByLabelText("Import CSV, Excel or Parquet"),
      new File(["PK"], "log.xlsx"),
    );
    await screen.findByText(message);
    expect(screen.queryByRole("group", { name: /^Read log\.xlsx/ })).toBeNull();
  });

  it("shows why the files cannot be listed", async () => {
    const fake = new FakeService();
    new ModelService(fake, { model: coffeeShop(), revision: 1 });
    fake.answer(`GET ${DATA}`, errorBody("E186", "The project cannot be read.", []), 400);
    const client = fake.client();
    render(
      <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
        <DataScreen client={client} project={PROJECT} toolbar={null} onGo={vi.fn()} />
      </SettingsProvider>,
    );
    expect(await screen.findByText("The project cannot be read.")).toBeVisible();
  });

  it("lists the files under StrictMode (review of pull request 496)", async () => {
    renderScreen({ files: [entry("times.csv")], strict: true });
    expect(await screen.findByRole("heading", { name: "times.csv" })).toBeVisible();
  });

  it("takes away the listing's problem once a later listing reads (review of pull request 496)", async () => {
    const { fake } = renderScreen();
    fake.answer(`GET ${DATA}`, errorBody("E186", "The project cannot be read.", []), 400);
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    expect(await screen.findByText("The project cannot be read.")).toBeVisible();
    fake.answer(`GET ${DATA}`, [entry("times.csv")]);
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    expect(await screen.findByRole("heading", { name: "times.csv" })).toBeVisible();
    expect(screen.queryByText("The project cannot be read.")).toBeNull();
  });

  it("removes a file after asking, and Cancel keeps it", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv")] });
    await screen.findByRole("heading", { name: "times.csv" });
    await user.click(screen.getByRole("button", { name: "Remove times.csv" }));
    const dialog = screen.getByRole("dialog", { name: "Remove times.csv?" });
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(fake.requested("DELETE", `${DATA}/times.csv`)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Remove times.csv" }));
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("No files imported yet.")).toBeVisible();
    expect(fake.requested("DELETE", `${DATA}/times.csv`)).toHaveLength(1);
  });
});

describe("the fit", () => {
  it("lists the candidates best first and draws the histogram, with a table of it", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv", "min")] });
    await screen.findByRole("heading", { name: "times.csv" });
    // The first number column is chosen.
    expect(screen.getByRole("radio", { name: "Fit minutes" })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByRole("rowheader", { name: "exponential" })).toBeVisible();
    expect(fake.requested("POST", `${DATA}/times.csv/fit`)[0]?.body).toEqual({
      column: "minutes",
    });
    expect(screen.getByRole("cell", { name: "0.120 (best)" })).toBeVisible();
    expect(
      screen.getByRole("columnheader", { name: "How well it fits (lower is better)" }),
    ).toHaveAttribute("title", expect.stringContaining("Kolmogorov"));
    const chart = screen.getByRole("img", {
      name: /^Histogram of minutes with the fitted exponential/,
    });
    expect(chart).toHaveAttribute("data-series", "Your data,Fitted exponential");
    await user.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByRole("table", {
      name: "The histogram of minutes and the fitted exponential",
    });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(within(table).getByRole("columnheader", { name: "From (minutes)" })).toBeVisible();
    // Choosing another candidate draws its curve.
    await user.click(screen.getByRole("radio", { name: "Choose normal" }));
    expect(screen.getByRole("img", { name: /fitted normal/ })).toBeVisible();
  });

  it("drops a fit when the unit changes, until the column is fitted again", async () => {
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("min"),
    );
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByRole("rowheader", { name: "exponential" })).toBeVisible();
    // The unit changed in the index: the hash is unchanged, the fit is not valid.
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "s");
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("s"),
    );
    expect(screen.queryByRole("rowheader", { name: "exponential" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Use for" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Use it" })).toBeNull();
    expect(fake.requested("POST", `${DATA}/times.csv/fit`)).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByRole("rowheader", { name: "exponential" })).toBeVisible();
  });

  it("keeps a fit through the data event of an import made in this window", async () => {
    // Review of pull request 496: the import's answer carries `sheets` and `preview`, which
    // the listing does not; the entry kept is the listed one, so the listings are equal.
    const { fake, user } = renderScreen();
    await screen.findByText("No files imported yet.");
    await importFile(user);
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByRole("rowheader", { name: "exponential" })).toBeVisible();
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(2));
    expect(screen.getByRole("rowheader", { name: "exponential" })).toBeVisible();
  });

  it("keeps a fit when a data event brings the same listing (this window's own import)", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv", "min")] });
    await screen.findByRole("heading", { name: "times.csv" });
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByRole("rowheader", { name: "exponential" })).toBeVisible();
    const socket = fake.sockets.find((item) => item.url.endsWith("/events"));
    socket?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(2));
    expect(screen.getByRole("rowheader", { name: "exponential" })).toBeVisible();
  });

  it("shows the service's refusal of a fit, such as a column of text", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv")] });
    await screen.findByRole("heading", { name: "times.csv" });
    fake.answer(
      `POST ${DATA}/times.csv/fit`,
      errorBody("E189", "The column 'day' of 'times.csv' holds text.", [
        issue("E189", "The column 'day' of 'times.csv' holds text.", "/column"),
      ]),
      400,
    );
    await user.click(screen.getByRole("radio", { name: "Fit day" }));
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByText("The column 'day' of 'times.csv' holds text.")).toBeVisible();
    expect(screen.queryByRole("img", { name: /Histogram/ })).toBeNull();
  });
});

describe("Use for", () => {
  async function fitted(fit: FitBody = FIT, filling?: Filling) {
    const rendered = renderScreen({
      files: [entry("times.csv", "min")],
      ...(filling && { filling }),
    });
    rendered.fake.on(`POST ${DATA}/times.csv/fit`, () => ({ status: 200, body: fit }));
    await screen.findByRole("heading", { name: "times.csv" });
    await settled(rendered.toolbar);
    await rendered.user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    await screen.findByRole("rowheader", { name: "exponential" });
    return rendered;
  }

  it("lists every distribution setting of the model's blocks", () => {
    const model = coffeeShop();
    model.components?.push({ id: "fix", type: "failure", params: {} });
    expect(targetsOf(model, componentTypes).map((item) => [item.key, item.work])).toEqual([
      ["arrivals/interarrival", false],
      ["till/service", true],
      ["till/patience", false],
      ["fix/time_to_failure", false],
      ["fix/time_to_repair", false],
    ]);
    expect(usedValue("data", FIT, null)).toEqual({
      dist: "empirical",
      data: { file: "times.csv", column: "minutes" },
    });
    expect(usedValue("fitted", FIT, null)).toBeNull();
  });

  it("says what it set with a key the user named as written (review of PR 521)", () => {
    const target = { id: "arrivals", setting: "service_time of attributes" };
    expect(usedText(target, "exponential, mean 2.0 min")).toBe(
      "Set service_time of attributes of arrivals to exponential, mean 2.0 min.",
    );
    expect(usedText(target, { column: "minutes" })).toBe(
      "Set service_time of attributes of arrivals to use the data of minutes as it is.",
    );
  });

  it("offers a column without a unit to a source's attribute and a minutes column to a time (PR 402)", () => {
    const model = coffeeShop();
    model.components?.push({
      id: "tagged",
      type: "source",
      params: {
        interarrival: { dist: "exponential", mean: "1 min" },
        attributes: { kind: { dist: "constant", value: 1 } },
      },
    });
    const targets = targetsOf(model, componentTypes);
    const fitting = (unit: string | null) =>
      targets.filter((item) => columnFits(item, unit)).map((item) => item.key);
    expect(fitting(null)).toEqual(["tagged/attributes/kind"]);
    // A key the user named keeps its form, in the picker and in the notice (review of PR 521).
    const attribute = targets.find((item) => item.key === "tagged/attributes/kind");
    expect(attribute?.setting).toBe("kind of attributes");
    expect(fitting("min")).toContain("till/service");
    expect(fitting("min")).not.toContain("tagged/attributes/kind");
  });

  it("lists a distribution inside an object setting the block holds", () => {
    const model = coffeeShop();
    model.components?.push({
      id: "wear",
      type: "failure",
      params: { target: "till", preventive: { age: "6 h" } },
    });
    model.components?.push({ id: "fix", type: "failure", params: { target: "till" } });
    const keys = targetsOf(model, componentTypes).map((item) => item.key);
    expect(keys).toContain("wear/preventive/duration");
    // Not offered while the block holds no `preventive`: its `age` would be missing.
    expect(keys).not.toContain("fix/preventive/duration");
  });

  it("lists the times of a server's item types (issue 1164)", () => {
    const model = coffeeShop();
    const service = { dist: "constant", value: "1 min" };
    model.components?.push({
      id: "oven",
      type: "server",
      params: {
        service,
        types: {
          attribute: "product",
          each: { bread: { equals: 1, setup_after: { service } }, service: { equals: 2 } },
        },
      },
    });
    const found = targetsOf(model, componentTypes).filter(({ id }) => id === "oven");
    expect(found.map(({ key, work }) => [key.slice("oven/".length), work])).toEqual([
      ["service", true],
      ["patience", false],
      ["types/setup", false],
      ["types/each/bread/service", true],
      ["types/each/bread/setup", false],
      ["types/each/bread/setup_after/service", false],
      ["types/each/service/service", true],
      ["types/each/service/setup", false],
    ]);
    expect(found[3]?.setting).toBe("service time of bread");
  });

  it("sets a failure's preventive duration, a nested setting, to the candidate", async () => {
    const model = coffeeShop();
    model.components?.push({
      id: "wear",
      type: "failure",
      params: { target: "till", preventive: { age: "6 h" } },
      ui: { x: 0, y: 200 },
    });
    const rendered = renderScreen({ files: [entry("times.csv", "min")], model });
    await screen.findByRole("heading", { name: "times.csv" });
    await settled(rendered.toolbar);
    await rendered.user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    await screen.findByRole("rowheader", { name: "exponential" });
    await rendered.user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "wear/preventive/duration",
    );
    await rendered.user.click(screen.getByRole("button", { name: "Use it" }));
    await settled(rendered.toolbar);
    expect(rendered.fake.requested("POST", EDITS).at(-1)?.body).toMatchObject({
      edits: [
        {
          edit: "set_setting",
          id: "wear",
          path: "/preventive/duration",
          value: { dist: "exponential", mean: "2.0 min" },
        },
      ],
    });
    expect(rendered.service.component("wear")?.params.preventive).toEqual({
      age: "6 h",
      duration: { dist: "exponential", mean: "2.0 min" },
    });
    // A nested setting in words, its parts from the innermost out (issue 264).
    expect(
      screen.getByText("Set duration of preventive of wear to exponential, mean 2 min."),
    ).toBeVisible();
    expect(
      within(rendered.toolbar).getByRole("button", {
        name: "Undo: use minutes for duration of preventive of wear",
      }),
    ).toBeVisible();
  });

  it("sets an interarrival time to the candidate, with no question", async () => {
    const { fake, service, toolbar, user } = await fitted();
    const use = screen.getByRole("button", { name: "Use it" });
    expect(use).toHaveAttribute("aria-disabled", "true");
    expect(use).toHaveAccessibleDescription("Choose a block setting first.");
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "arrivals/interarrival",
    );
    expect(screen.queryByText(WAITING_QUESTION)).toBeNull();
    await user.click(screen.getByRole("button", { name: "Use it" }));
    await settled(toolbar);
    expect(fake.requested("POST", EDITS).at(-1)?.body).toMatchObject({
      edits: [
        {
          edit: "set_setting",
          id: "arrivals",
          path: "/interarrival",
          value: { dist: "exponential", mean: "2.0 min" },
        },
      ],
    });
    expect(service.component("arrivals")?.params.interarrival).toEqual({
      dist: "exponential",
      mean: "2.0 min",
    });
    expect(
      screen.getByText("Set interarrival of arrivals to exponential, mean 2 min."),
    ).toBeVisible();
    // The form went with the model it was filled against.
    expect(screen.getByRole("combobox", { name: "Block setting" })).toHaveValue("");
  });

  it("says beside Use it what was set, rounded, until it is no longer so (issue 797)", async () => {
    const mean = { dist: "exponential", mean: "299.1474239962869 s" };
    const { service, toolbar, user } = await fitted({
      ...FIT,
      candidates: [{ distribution: mean, score: 0.004 }],
    });
    const picker = screen.getByRole("combobox", { name: "Block setting" });
    const form = screen.getByRole("region", { name: "Use for" });
    await user.selectOptions(picker, "arrivals/interarrival");
    await user.click(screen.getByRole("button", { name: "Use it" }));
    await settled(toolbar);
    // The model keeps the number the fit gave; the words round it.
    expect(service.component("arrivals")?.params.interarrival).toEqual(mean);
    const said = "Set interarrival of arrivals to exponential, mean 299.1 s.";
    expect(within(form).getByRole("status")).toHaveTextContent(said);
    expect(screen.getAllByText(said)).toHaveLength(1);
    // The emptied form does not read as a refusal.
    expect(screen.queryByText("Choose a block setting first.")).toBeNull();
    // Another setting chosen: the confirmation goes; it is back when that is cancelled.
    await user.selectOptions(picker, "till/service");
    expect(within(form).getByRole("status")).toBeEmptyDOMElement();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(within(form).getByRole("status")).toHaveTextContent(said);
    // Undone, it is not so any more.
    await user.click(within(toolbar).getByRole("button", { name: /^Undo/ }));
    await settled(toolbar);
    expect(within(form).getByRole("status")).toBeEmptyDOMElement();
    expect(screen.getByText("Choose a block setting first.")).toBeVisible();
  });

  it("fills the number that Your numbers asked for, and goes back to it (issue 599)", async () => {
    const label = "Serving one customer takes …";
    const { go, service, user } = await fitted(FIT, { key: "till/service", label });
    expect(screen.getByText(/It fills in/)).toHaveTextContent(label);
    expect(screen.getByRole("combobox", { name: "Block setting" })).toHaveValue("till/service");
    await user.click(screen.getByRole("radio", { name: "No" }));
    expect(go).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Use it" }));
    await waitFor(() => expect(go).toHaveBeenCalledWith({ screen: "numbers", projectId: PID }));
    expect(service.component("till")?.params.service).toEqual(FIT.candidates[0]?.distribution);
  });

  it("asks whether a service time includes waiting before setting it", async () => {
    const { fake, service, toolbar, user } = await fitted();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "till/service",
    );
    expect(screen.getByText(WAITING_QUESTION)).toBeVisible();
    expect(screen.getByRole("button", { name: "Use it" })).toHaveAccessibleDescription(
      "Answer the question about waiting first.",
    );
    await user.click(screen.getByRole("button", { name: "Use it" }));
    expect(fake.requested("POST", EDITS)).toHaveLength(0);
    await user.click(screen.getByRole("radio", { name: "Yes" }));
    expect(screen.getByRole("alert")).toHaveTextContent(WAITING_WARNING);
    await user.click(screen.getByRole("radio", { name: "Not sure" }));
    expect(screen.getByRole("alert")).toHaveTextContent(WAITING_WARNING);
    // The column itself, as it is.
    await user.click(screen.getByRole("radio", { name: /Use the data as it is/ }));
    await user.click(screen.getByRole("button", { name: "Use it anyway" }));
    await settled(toolbar);
    expect(service.component("till")?.params.service).toEqual({
      dist: "empirical",
      data: { file: "times.csv", column: "minutes" },
    });
    expect(
      screen.getByText("Set service of till to use the data of minutes as it is."),
    ).toBeVisible();
    // Its Undo step names the setting in words, not a path (issue 264).
    expect(
      within(toolbar).getByRole("button", { name: "Undo: use minutes for service of till" }),
    ).toBeVisible();
    // No: set at once with "Use it".
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "till/service",
    );
    await user.click(screen.getByRole("radio", { name: "No" }));
    expect(screen.queryByRole("alert")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Use it" }));
    await settled(toolbar);
    expect(service.component("till")?.params.service).toEqual({
      dist: "exponential",
      mean: "2.0 min",
    });
    // Cancel clears the form.
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "till/service",
    );
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText(WAITING_QUESTION)).toBeNull();
  });

  it("shows the service's issues of the setting it set", async () => {
    const rendered = renderScreen({ files: [entry("times.csv", "min")] });
    await screen.findByRole("heading", { name: "times.csv" });
    rendered.service.validateIssues = (model) =>
      JSON.stringify(model).includes("empirical")
        ? [
            issue(
              "E162",
              "The column has no unit.",
              "/components/0/params/interarrival/data/column",
            ),
          ]
        : [];
    await settled(rendered.toolbar);
    await rendered.user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    await screen.findByRole("rowheader", { name: "exponential" });
    await rendered.user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "arrivals/interarrival",
    );
    await rendered.user.click(screen.getByRole("radio", { name: /Use the data as it is/ }));
    await rendered.user.click(screen.getByRole("button", { name: "Use it" }));
    expect(await screen.findByText(/^The column .* of times\.csv cannot be used/)).toBeVisible();
  });

  it("is refused while a write awaits its answer, and goes with an outside change", async () => {
    const { fake, service, toolbar, user } = await fitted();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "arrivals/interarrival",
    );
    const release = fake.holdWrites();
    await user.click(screen.getByRole("button", { name: "Use it" }));
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "till/service",
    );
    await user.click(screen.getByRole("radio", { name: "No" }));
    await user.click(screen.getByRole("button", { name: "Use it" }));
    expect(screen.getByText(WAIT_MODEL)).toBeVisible();
    release();
    await settled(toolbar);
    expect(fake.requested("POST", EDITS)).toHaveLength(1);
    // Another client's write: the form's draft goes, and the change is listed.
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Block setting" }),
      "till/service",
    );
    service.outsideWrite((model) => {
      model.components = model.components?.filter((item) => item.id !== "exit");
    });
    act(() =>
      fake.sockets[0]?.emit({ type: "model", revision: service.revision, client: "script" }),
    );
    expect(await screen.findByText(/The model was changed by a script \(script\)/)).toBeVisible();
    expect(screen.getByRole("combobox", { name: "Block setting" })).toHaveValue("");
    expect(screen.getByRole("region", { name: "1 change to review" })).toBeVisible();
  });

  it("goes to the canvas, and says when the model has no time to set", async () => {
    const model = coffeeShop();
    model.components = [];
    const { go, user } = renderScreen({ files: [entry("times.csv", "min")], model });
    await screen.findByRole("heading", { name: "times.csv" });
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(
      await screen.findByText(/The model has no block that takes a distribution/),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Go to the model" }));
    expect(go).toHaveBeenCalledWith({ screen: "canvas", projectId: PID });
  });
});

describe("the listing a data event reads (review of pull request 496)", () => {
  // One request at a time: a listing read on a data event and this window's own actions never
  // overlap, so no answer is applied against a state a newer action has changed.
  // The orders themselves are the tests of `components/requestOrder.test.ts` (issue 589).
  it("sets aside a listing that answers after an action started, and asks again", async () => {
    const files = [entry("times.csv")];
    const { fake, user } = renderScreen({ files });
    await screen.findByRole("heading", { name: "Files" });
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(1));
    // The listing out when the action starts answers with the files before it.
    let asked = 0;
    fake.on(`GET ${DATA}`, () => {
      asked += 1;
      return { status: 200, body: asked === 1 ? files : [entry("times.csv", "min")] };
    });
    const release = fake.hold(`GET ${DATA}`);
    fake.sockets
      .find((item) => item.url.endsWith("/events"))
      ?.emit({ type: "data", file: "times.csv", change: "imported", client: "ui" });
    await waitFor(() => expect(fake.heldOn(`GET ${DATA}`)).toBe(1));
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    release();
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(3));
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("min"),
    );
    expect(screen.getByText(/The unit of/)).toBeVisible();
  });

  it("reads the listing a data event asks for only once this window's request is answered", async () => {
    const { fake, user } = renderScreen({ files: [entry("times.csv")] });
    await screen.findByRole("heading", { name: "times.csv" });
    const release = fake.hold(`PATCH ${DATA}/times.csv`);
    await user.selectOptions(screen.getByRole("combobox", { name: "Unit of minutes" }), "min");
    await waitFor(() => expect(fake.heldOn(`PATCH ${DATA}/times.csv`)).toBe(1));
    await act(async () => {
      fake.sockets
        .find((item) => item.url.endsWith("/events"))
        ?.emit({ type: "data", file: "times.csv", change: "units", client: "ui" });
    });
    // No listing is asked for while the change is out.
    expect(fake.requested("GET", DATA)).toHaveLength(1);
    release();
    await waitFor(() => expect(fake.requested("GET", DATA)).toHaveLength(2));
    const order = fake.requests.map((request) => `${request.method} ${request.path}`);
    expect(order.lastIndexOf(`GET ${DATA}`)).toBeGreaterThan(
      order.indexOf(`PATCH ${DATA}/times.csv`),
    );
    // The listing read after the change shows it, and its Undo stays.
    expect(screen.getByRole("combobox", { name: "Unit of minutes" })).toHaveValue("min");
    expect(screen.getByText(/The unit of/)).toBeVisible();
  });
});

describe("which column to fit (issue 694)", () => {
  /** A file with an id before its other columns. */
  const calls = (): DataFile => {
    const file = entry("times.csv");
    const id = { name: "call_id", type: "number", unit: null, largest: 3 } as const;
    return { ...file, columns: [{ ...id, evenly_rising: true }, ...file.columns] };
  };
  const row = (name: string) =>
    screen.getByRole("rowheader", { name }).closest("tr") as HTMLTableRowElement;

  it("passes over a column that looks like an id, and says so of one chosen", async () => {
    const { user } = renderScreen({ files: [calls()] });
    await screen.findByRole("heading", { name: "Fit a distribution to minutes" });
    expect(screen.queryByText(/looks like an id/)).toBeNull();
    await user.click(screen.getByRole("radio", { name: "Fit call_id" }));
    expect(screen.getByText(/looks like an id/)).toHaveTextContent(/^call_id looks like an id/);
  });

  it("chooses none when every number column looks like an id, and says what to do", async () => {
    const file = calls();
    const { fake, user } = renderScreen({
      files: [{ ...file, columns: file.columns.filter((item) => item.name !== "minutes") }],
    });
    const fit = await screen.findByRole("button", { name: "Fit a distribution" });
    await screen.findByRole("heading", { name: "times.csv" });
    expect(screen.getByText("Choose a column of numbers in the table first.")).toBeVisible();
    expect(fit).toHaveAttribute("aria-disabled", "true");
    await user.click(fit);
    expect(fake.requested("POST", `${DATA}/times.csv/fit`)).toHaveLength(0);
  });

  it("chooses the column by a press anywhere in its row but its unit", async () => {
    const { user } = renderScreen({ files: [calls()] });
    await screen.findByRole("heading", { name: "times.csv" });
    await user.click(within(row("call_id")).getByRole("cell", { name: "numbers" }));
    expect(screen.getByRole("radio", { name: "Fit call_id" })).toBeChecked();
    await user.click(screen.getByRole("combobox", { name: "Unit of minutes" }));
    expect(screen.getByRole("radio", { name: "Fit call_id" })).toBeChecked();
  });

  it("says a missing unit is why no setting takes the column, and sets it there", async () => {
    const { fake, units, user } = renderScreen({ files: [entry("times.csv")] });
    fake.on(`POST ${DATA}/times.csv/fit`, () => ({
      status: 200,
      body: { ...FIT, unit: units.length === 0 ? null : "min" },
    }));
    await screen.findByRole("heading", { name: "times.csv" });
    await user.click(screen.getByRole("button", { name: "Fit a distribution" }));
    expect(await screen.findByText(/has no unit, so the model/)).toBeVisible();
    expect(screen.queryByText(/The model has no block/)).toBeNull();
    await user.selectOptions(screen.getByRole("combobox", { name: "What minutes is in" }), "min");
    // The unit is changed and the column fitted again, so the settings are offered at once.
    const setting = await screen.findByRole("combobox", { name: "Block setting" });
    await waitFor(() =>
      expect(within(setting).getByRole("option", { name: /^till · service/ })).toBeVisible(),
    );
    expect(units).toEqual(['{"minutes":"min"}']);
    expect(fake.requested("POST", `${DATA}/times.csv/fit`)).toHaveLength(2);
    expect(screen.queryByText(/has no unit/)).toBeNull();
    expect(setting).toHaveFocus();
  });
});
