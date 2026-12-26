/** The remote host on Settings, and the choice of target beside Run (issue 591). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { RemoteHost as Stored } from "../api/types";
import { RunTargetPicker, type TargetChoice, targetSent } from "../canvas/RunTarget";
import { FakeService } from "../test/fakes";
import { checkText, hostText, RemoteHost } from "./RemoteHost";

const CHECK = "/v1/settings/remote/check";
const HOST: Stored = { destination: "me@build-1", python: "python3", folder: "ithax-runs" };

function shown(fake: FakeService, saved: Stored | null = null) {
  const onSave = vi.fn();
  render(
    <RemoteHost client={fake.client()} saved={saved} inUse={null} busy={false} onSave={onSave} />,
  );
  return { onSave, user: userEvent.setup() };
}

describe("the remote host", () => {
  it("is checked as typed, before it is saved, and the answer goes when it is changed", async () => {
    const works = { problem: null, cores: 16, lacks: [] };
    const fake = new FakeService().answer(`POST ${CHECK}`, works);
    const { onSave, user } = shown(fake);
    await user.type(screen.getByRole("textbox", { name: "Host" }), " me@build-1 ");
    await user.click(screen.getByRole("button", { name: "Check the host" }));
    expect(await screen.findByText("The host can run models, with 16 processors.")).toBeVisible();
    expect(fake.requested("POST", CHECK)[0]?.body).toEqual({ destination: "me@build-1" });
    expect(onSave).not.toHaveBeenCalled();
    await user.type(screen.getByRole("textbox", { name: "Folder there" }), "runs");
    expect(screen.queryByText(/^The host can run models/)).toBeNull();
    // It does not come back with the text it was of, as the host may have changed since (review).
    await user.clear(screen.getByRole("textbox", { name: "Folder there" }));
    expect(screen.queryByText(/^The host can run models/)).toBeNull();
    await user.type(screen.getByRole("textbox", { name: "Folder there" }), "runs");
    await user.click(screen.getByRole("button", { name: "Save the host" }));
    expect(onSave).toHaveBeenLastCalledWith({ destination: "me@build-1", folder: "runs" });
  });

  it("goes to the empty Host field, and sends nothing without it", async () => {
    const fake = new FakeService();
    const { onSave, user } = shown(fake);
    await user.click(screen.getByRole("button", { name: "Check the host" }));
    expect(screen.getByRole("textbox", { name: "Host" })).toHaveFocus();
    expect(fake.requested("POST", CHECK)).toHaveLength(0);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("is removed", async () => {
    const { onSave, user } = shown(new FakeService(), HOST);
    expect(screen.getByRole("textbox", { name: "Python there" })).toHaveValue("python3");
    await user.click(screen.getByRole("button", { name: "Remove the host" }));
    expect(onSave).toHaveBeenLastCalledWith(null);
  });

  it("keeps the keyboard's place when it is saved or removed (review)", async () => {
    const fake = new FakeService();
    const same = { client: fake.client(), inUse: null, busy: false, onSave: vi.fn() };
    const { rerender } = render(<RemoteHost {...same} saved={null} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("textbox", { name: "Host" }), "me@build-1");
    const save = screen.getByRole("button", { name: "Save the host" });
    await user.click(save);
    rerender(<RemoteHost {...same} saved={HOST} />);
    expect(screen.getByRole("textbox", { name: "Python there" })).toHaveValue("python3");
    expect(save).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Remove the host" }));
    rerender(<RemoteHost {...same} saved={null} />);
    expect(screen.getByRole("textbox", { name: "Host" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "Host" })).toHaveFocus();
  });

  it("keeps what is typed while it is saved (review)", async () => {
    const same = { client: new FakeService().client(), inUse: null, busy: false, onSave: vi.fn() };
    const { rerender } = render(<RemoteHost {...same} saved={null} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("textbox", { name: "Host" }), "me@build-1");
    await user.click(screen.getByRole("button", { name: "Save the host" }));
    rerender(<RemoteHost {...same} busy saved={null} />);
    await user.type(screen.getByRole("textbox", { name: "Folder there" }), "runs");
    // Pressed again before the answer, it is refused, and the first answer changes nothing typed.
    await user.click(screen.getByRole("button", { name: "Save the host" }));
    rerender(<RemoteHost {...same} saved={HOST} />);
    expect(screen.getByRole("textbox", { name: "Folder there" })).toHaveValue("runs");
  });

  it("says what an answer means", () => {
    const problem = "ssh could not connect or log in";
    expect(checkText({ problem, cores: null, lacks: [] })).toContain(problem);
    expect(checkText({ problem: null, cores: 1, lacks: ["highs"] })).toBe(
      "The host can run models, with 1 processor. It cannot run models of highs: that engine is not there, or in another version.",
    );
  });

  it("says which host is used until the restart", () => {
    expect(hostText(HOST, "me@build-1")).toMatch(/beside Run\. What is saved here is used from/);
    expect(hostText(HOST, undefined)).toMatch(/^What is saved here/);
    expect(hostText(HOST, null)).toBe(
      "Until the engine service starts again, no host is used; then me@build-1.",
    );
    expect(hostText(null, "me@old")).toBe(
      "Until the engine service starts again, me@old is used; then none.",
    );
  });
});

describe("the target beside Run", () => {
  const choice = (change: Partial<TargetChoice> = {}): TargetChoice => ({
    host: "me@build-1",
    picked: null,
    choose: vi.fn(),
    ...change,
  });
  const remote = { run: { target: "remote" } };

  it("is not there without a host", () => {
    render(<RunTargetPicker choice={choice({ host: null })} model={remote} />);
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("starts at the model's own", async () => {
    const own = choice();
    render(<RunTargetPicker choice={own} model={remote} />);
    const picker = screen.getByRole("combobox", { name: "Run on" });
    expect(picker).toHaveDisplayValue("me@build-1");
    await userEvent.selectOptions(picker, "this computer");
    expect(own.choose).toHaveBeenLastCalledWith("local");
  });

  it("is sent only when it is not the model's own", () => {
    expect(targetSent(choice(), remote)).toBeNull();
    expect(targetSent(choice({ picked: "remote" }), remote)).toBeNull();
    expect(targetSent(choice({ picked: "local" }), remote)).toBe("local");
    expect(targetSent(choice({ picked: "remote" }), {})).toBe("remote");
    expect(targetSent(choice({ picked: "local" }), {})).toBeNull();
  });
});
