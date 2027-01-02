/** "Save a problem report" (issue 829) against a fake service. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveFile } from "../results/save";
import { FakeService } from "../test/fakes";
import { ProblemReport } from "./ProblemReport";

vi.mock("../results/save", () => ({ saveFile: vi.fn() }));
beforeEach(() => vi.mocked(saveFile).mockClear());

const RUN = { created: "2027-01-02T10:00:00.000Z", state: "failed" };

function service() {
  return new FakeService()
    .answer("GET /v1/projects", [
      { id: "p1", name: "Shop", path: "/shop", available: true },
      { id: "p2", name: "Gone", path: "/gone", available: false },
    ])
    .answer("GET /v1/projects/p1/runs", [
      { ...RUN, run_id: "r1" },
      { ...RUN, run_id: "r2", created: "2027-01-02T11:00:00.000Z" },
    ])
    .on("GET /v1/problem-report", (_body, url) => {
      const run = url?.searchParams.get("run");
      return {
        status: 200,
        body: { name: "report.txt", text: run ? `with run ${run}` : "the versions" },
      };
    });
}

describe("A problem report", () => {
  it("shows the text it saves, and a chosen run in it", async () => {
    render(<ProblemReport client={service().client()} />);
    const user = userEvent.setup();
    expect(await screen.findByRole("region", { name: "The report" })).toHaveTextContent(
      "the versions",
    );
    await screen.findByRole("option", { name: "Shop" });
    expect(screen.queryByRole("option", { name: "Gone" })).toBeNull();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Add a run of the project" }),
      "Shop",
    );
    await waitFor(() => expect(screen.getAllByRole("option", { name: /failed/ })).toHaveLength(2));
    expect(screen.getAllByRole("option", { name: /failed/ })[0]).toHaveValue("r2");
    await user.selectOptions(screen.getByRole("combobox", { name: "Run" }), "r2");
    await screen.findByText("with run r2");
    expect(saveFile).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Save the file" }));
    const [blob, name] = vi.mocked(saveFile).mock.calls[0] as [Blob, string];
    expect([await blob.text(), name]).toEqual(["with run r2", "report.txt"]);
    expect(screen.getByText("Your browser saves it as report.txt.")).toBeVisible();
  });

  it("says why there is no report, and then offers no file", async () => {
    const fake = service().answer(
      "GET /v1/problem-report",
      { error: { code: "E187", message: "The service failed." }, issues: [], request_id: "a" },
      500,
    );
    render(<ProblemReport client={fake.client()} />);
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Save the file" })).toBeNull();
  });
});
