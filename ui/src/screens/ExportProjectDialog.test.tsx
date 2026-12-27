/** What "Export project" says and leaves out (issue 825). */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Project } from "../api/types";
import { errorBody, FakeService } from "../test/fakes";
import { ExportProjectDialog } from "./ExportProjectDialog";

const saved: string[] = [];
vi.mock("../results/save", async (original) => ({
  ...(await original<typeof import("../results/save")>()),
  saveFile: (_blob: Blob, name: string) => saved.push(name),
}));

const PROJECT = { id: "p1", name: "Clinic", available: true, path: "/p" } as Project;
const files = (...names: string[]) => ({ count: names.length, names });
const CONTENTS = "GET /v1/projects/p1/export/contents";

function show(data: unknown, runs: number, other = files()) {
  const fake = new FakeService()
    .answer(CONTENTS, { data, runs, other })
    .answer("GET /v1/projects/p1/export", {});
  const onClose = vi.fn();
  render(<ExportProjectDialog client={fake.client()} project={PROJECT} onClose={onClose} />);
  return { fake, onClose, user: userEvent.setup() };
}

afterEach(() => saved.splice(0));

describe("Export project", () => {
  it("names the data files and the others, and counts the runs", async () => {
    show(files("a.csv", "b.csv", "c.csv", "d.csv"), 2, files("staff.xlsx"));
    expect(await screen.findByText(/which are sent as well: staff\.xlsx\./)).toBeInTheDocument();
    expect(await screen.findByText("a.csv, b.csv, c.csv and 1 more")).toBeInTheDocument();
    expect(await screen.findByText("2 runs, with the results")).toBeInTheDocument();
  });

  it("offers nothing that the project does not have", async () => {
    const { user, fake, onClose } = show(files(), 0);
    expect(screen.getByText(/holds the model\./)).toBeInTheDocument();
    const make = screen.getByRole("button", { name: "Export" });
    await waitFor(() => expect(make).not.toHaveAttribute("aria-disabled"));
    expect(make).toHaveFocus();
    expect(screen.queryByRole("checkbox")).toBeNull();
    await user.click(make);
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(saved).toEqual(["Clinic.zip"]);
    expect(fake.requests.at(-1)?.path).toBe("/v1/projects/p1/export");
  });

  it("leaves out what is not ticked, and says that the runs hold data", async () => {
    const { user, fake } = show(files("patients.csv"), 1);
    await user.click(await screen.findByRole("checkbox", { name: /Data files/ }));
    expect(screen.getByText(/Each past run still holds the columns/)).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /Past runs/ }));
    expect(screen.queryByText(/Each past run still holds the columns/)).toBeNull();
    await user.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(fake.requests.at(-1)?.search).toBe("?data=false&runs=false");
  });

  it("offers both and says so when the service cannot say what there is", async () => {
    const fake = new FakeService().answer(CONTENTS, errorBody("E187", "It failed."), 500);
    render(<ExportProjectDialog client={fake.client()} project={PROJECT} onClose={vi.fn()} />);
    expect(await screen.findAllByRole("checkbox", { checked: true })).toHaveLength(2);
    expect(screen.getByText(/could not list what is in/)).toBeInTheDocument();
  });

  it("stays open with the reason when the project cannot be exported", async () => {
    const { user, fake, onClose } = show(files(), 0);
    fake.answer("GET /v1/projects/p1/export", errorBody("E186", "It cannot be read."), 400);
    const make = screen.getByRole("button", { name: "Export" });
    await waitFor(() => expect(make).not.toHaveAttribute("aria-disabled"));
    await user.click(make);
    expect(await screen.findByRole("alert")).toHaveTextContent("It cannot be read.");
    expect(onClose).not.toHaveBeenCalled();
  });
});
