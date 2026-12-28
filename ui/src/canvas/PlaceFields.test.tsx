/** The fields of a place: what is no number is told, and not after the place has changed. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { PlaceFields } from "./PlaceFields";

it("tells of text that is no number until the place changes, and not again when it is back", async () => {
  const user = userEvent.setup();
  const onCommit = vi.fn(() => true);
  const at = (x: number) => (
    <PlaceFields
      words="Position"
      at={{ x, y: 40, width: 1, height: 1 }}
      nth={0}
      readOnly={false}
      keeps={(axis) => ({ place: axis, words: axis })}
      onCommit={onCommit}
    />
  );
  const { rerender } = render(at(504));
  const x = screen.getByRole("textbox", { name: "x" });
  await user.clear(x);
  await user.type(x, "abc{Enter}");
  expect(screen.getByRole("alert")).toHaveTextContent("Type a number");
  expect(x).toHaveValue("504");
  expect(onCommit).not.toHaveBeenCalled();
  // Moved, and undone.
  rerender(at(600));
  expect(screen.queryByRole("alert")).toBeNull();
  rerender(at(504));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(x).not.toHaveAttribute("aria-invalid", "true");
});
