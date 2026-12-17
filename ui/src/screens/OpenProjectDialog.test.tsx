/**
 * "Open a project folder" with the desktop shell's native folder picker (#271): the button is
 * there only in the shell, a chosen folder fills the path, and cancelling or a picker that
 * cannot open leaves the typed path as it was.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { shellPicker } from "../app/folderPicker";
import { FakeService } from "../test/fakes";
import { runIn } from "../test/projects";
import { OpenProjectDialog } from "./OpenProjectDialog";

function show(pickFolder?: (() => Promise<string | null>) | null) {
  const client = new FakeService().client();
  render(
    <OpenProjectDialog
      projects={runIn(client)}
      onOpened={async () => undefined}
      onCancel={() => undefined}
      {...(pickFolder === undefined ? {} : { pickFolder })}
    />,
  );
  return userEvent.setup();
}

afterEach(() => {
  Reflect.deleteProperty(window, "__TAURI_INTERNALS__");
});

describe("the folder picker of Open a project folder", () => {
  it("is not offered in a browser, where the folder is typed", () => {
    expect(shellPicker()).toBeNull();
    show();
    expect(screen.queryByRole("button", { name: "Choose folder…" })).toBeNull();
  });

  it("is offered in the shell, whose IPC bridge is in the page", () => {
    Object.defineProperty(window, "__TAURI_INTERNALS__", { value: {}, configurable: true });
    expect(shellPicker()).not.toBeNull();
    show();
    expect(screen.getByRole("button", { name: "Choose folder…" })).toBeVisible();
  });

  it("puts the chosen folder in the path, and keeps the typed one when none is chosen", async () => {
    const pick = vi
      .fn<() => Promise<string | null>>()
      .mockResolvedValueOnce("/home/me/Coffee shop")
      .mockResolvedValueOnce(null);
    const user = show(pick);
    const folder = screen.getByRole("textbox", { name: "Folder" });
    await user.click(screen.getByRole("button", { name: "Choose folder…" }));
    expect(folder).toHaveValue("/home/me/Coffee shop");
    await user.click(screen.getByRole("button", { name: "Choose folder…" }));
    expect(folder).toHaveValue("/home/me/Coffee shop");
    expect(pick).toHaveBeenCalledTimes(2);
  });

  it("says so when the picker cannot open, and the path can still be typed", async () => {
    const user = show(() => Promise.reject(new Error("denied")));
    await user.type(screen.getByRole("textbox", { name: "Folder" }), "/p");
    await user.click(screen.getByRole("button", { name: "Choose folder…" }));
    expect(
      await screen.findByText("The folder picker could not open. Type the folder's path instead."),
    ).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Folder" })).toHaveValue("/p");
  });
});
