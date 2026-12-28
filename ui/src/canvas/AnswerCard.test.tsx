/** What the card over the drawing says of the last run (issue 1064). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { STEP_TOO_LONG } from "../results/report";
import { FakeService } from "../test/fakes";
import { aRun, LINE_FINDINGS, lineSummary, optionsSummary, RID, STEP_WARNING } from "../test/runs";
import { AnswerCard, LastAnswerCard } from "./AnswerCard";
import type { LastAnswer } from "./ModelAbout";

function card(
  body: Partial<LastAnswer["body"]> = {},
  options = ["default"],
  option = options[0],
  hasMarks = true,
  run = aRun(),
) {
  const calls = { onOption: vi.fn(), onShow: vi.fn(), onGo: vi.fn() };
  const drawn = (isShown: boolean) => (
    <AnswerCard
      answer={{
        run,
        body: { summary: lineSummary(), findings: LINE_FINDINGS, issues: [], ...body },
      }}
      option={option ?? ""}
      projectId="p1"
      {...{ options, hasMarks, isShown, ...calls }}
    />
  );
  const { rerender } = render(drawn(true));
  return { ...calls, show: (isShown: boolean) => rerender(drawn(isShown)) };
}

describe("the answer card", () => {
  it("gives the headline and the run, and opens the results", async () => {
    const { onGo } = card();
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(
      LINE_FINDINGS[0]?.text ?? "none",
    );
    expect(screen.getByText(/^Run of 8 Nov 2026/)).toBeVisible();
    expect(screen.queryByRole("combobox")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "See all results" }));
    expect(onGo).toHaveBeenCalledWith({ screen: "results", projectId: "p1", runId: RID });
  });

  it("says of a preview that it is one (issue 595)", () => {
    const [first] = LINE_FINDINGS;
    if (first === undefined) throw new Error("a finding");
    const text = "A sketch preview: 5 replications of the 30 asked for.";
    card({ findings: [{ ...first, rule: "sketch_preview", text }, ...LINE_FINDINGS] });
    expect(screen.getByText(text)).toBeVisible();
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(first.text);
  });

  it("puts the run's warnings before an answer that waits for them (issue 1017)", () => {
    card({ summary: { ...lineSummary(), warnings: [STEP_WARNING] }, findings: [] });
    expect(screen.getByText(/The results depend on the step/)).toBeVisible();
    expect(screen.getByRole("heading", { name: STEP_TOO_LONG })).toBeVisible();
    expect(screen.queryByText(/average wait/)).toBeNull();
  });

  it("asks which option only when there are several", async () => {
    const { onOption } = card({ summary: optionsSummary() }, ["default", "faster"], "faster");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Option" }), "default");
    expect(onOption).toHaveBeenCalledWith("default");
  });

  it("asks for no option where the choice would change nothing", () => {
    card({ summary: optionsSummary() }, ["default", "faster"], "faster", false);
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("keeps the keyboard on the button that hides and shows (review)", async () => {
    const { onShow, show } = card();
    await userEvent.click(screen.getByRole("button", { name: "Hide the run" }));
    expect(onShow).toHaveBeenCalledWith(false);
    show(false);
    expect(screen.getByRole("button", { name: "Show the last run" })).toHaveFocus();
    expect(screen.queryByRole("heading")).toBeNull();
    show(true);
    expect(screen.getByRole("button", { name: "Hide the run" })).toHaveFocus();
  });

  it("says which model of a chain it is of, and opens the chain's results", async () => {
    const members = ["training", "shop"].map((id) => ({
      id,
      run_id: `run_${id}`,
      experiment_id: "base",
      reused: false,
    }));
    const { onGo } = card({}, undefined, undefined, false, aRun({ chain: { members } }));
    expect(screen.getByText("shop, the last model of the chain")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "See all results" }));
    expect(onGo).toHaveBeenCalledWith({ screen: "results", projectId: "p1", runId: RID });
  });

  it("says that the model has changed since", () => {
    card({ model_changed: true });
    expect(screen.getByText(/^The model has changed since the run of/)).toBeVisible();
  });
});

describe("the card of a plan and of the outline", () => {
  it("asks for the run once the model is first checked, and then stays (issue 1107)", async () => {
    const service = new FakeService()
      .answer("GET /v1/projects/p1/runs", [aRun()])
      .answer(`GET /v1/runs/${RID}/summary`, {
        summary: lineSummary(),
        findings: LINE_FINDINGS,
        issues: [],
      });
    const client = service.client();
    const drawn = (checking: boolean) => (
      <LastAnswerCard
        {...{ client, checking }}
        projectId="p1"
        revision={1}
        onGo={vi.fn()}
        region="plan"
      />
    );
    const { rerender } = render(drawn(true));
    expect(service.requests).toEqual([]);
    rerender(drawn(false));
    expect(await screen.findByRole("button", { name: "See all results" })).toBeVisible();
    rerender(drawn(true));
    expect(screen.getByRole("button", { name: "See all results" })).toBeVisible();
  });
});
