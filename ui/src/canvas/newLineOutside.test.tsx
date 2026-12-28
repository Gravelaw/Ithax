/**
 * A connection made while its line is outside the view (#712): React Flow does not mount the
 * line, so it never says that it is drawn. The stand-in below never says so either.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { SettingsProvider } from "../settings/SettingsContext";
import { drawn, node, settled } from "../test/canvas";
import { coffeeShop, ModelService, PID } from "../test/fakeModel";
import { FakeService, SETTINGS } from "../test/fakes";
import { CanvasScreen } from "./CanvasScreen";

vi.mock("./NewLine", () => ({ NewLine: () => <g className="new-line" /> }));

it("is a plain line soon after, whether it was drawn or not", async () => {
  const fake = new FakeService();
  new ModelService(fake, { model: coffeeShop(), revision: 3 });
  const client = fake.client();
  const toolbar = document.createElement("div");
  document.body.append(toolbar);
  const project = {
    id: PID,
    name: "Shop",
    created: "2026-11-08T10:00:00Z",
    layout_version: 1,
    model_revision: 3,
    path: "/p1",
    available: true,
    opened: null,
    template: null,
    lesson_step: null,
    edited: null,
    problem: null,
  };
  render(
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      <CanvasScreen client={client} project={project} toolbar={toolbar} onGo={vi.fn()} />
    </SettingsProvider>,
  );
  const user = userEvent.setup();
  fireEvent.click(await drawn("till"));
  await settled(toolbar);
  fireEvent.keyDown(node("till"), { key: "c" });
  const dialog = await screen.findByRole("dialog", { name: "Connect till" });
  await user.selectOptions(within(dialog).getByRole("combobox", { name: "Goes to" }), "till.in");
  await user.click(within(dialog).getByRole("button", { name: "Connect" }));
  await waitFor(() => expect(document.querySelector(".new-line")).not.toBeNull());
  await waitFor(() => expect(document.querySelector(".new-line")).toBeNull());
});
