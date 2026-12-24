/**
 * An element that leaves (#712): kept until its motion ends, out of the way meanwhile. jsdom
 * draws nothing, so the test holds the animation; `e2e/motion.spec.ts` checks a real one.
 */
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Dialog } from "./Dialog";
import { Notice } from "./Notice";
import { Presence } from "./Presence";

let end: () => void = () => {};

beforeEach(() => {
  Element.prototype.getAnimations = vi.fn(function (this: Element) {
    if (this.querySelector(".leaving") === null && !this.classList.contains("leaving")) return [];
    return [{ finished: new Promise<void>((resolve) => (end = resolve)) } as unknown as Animation];
  });
});

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, "getAnimations");
});

function Page({ name }: { name: string | null }) {
  return (
    <>
      <button type="button">Behind</button>
      <Presence>
        {name !== null ? (
          <Dialog labelledBy="t">
            <h1 id="t">{name}</h1>
            <input aria-label="Field" />
          </Dialog>
        ) : null}
      </Presence>
    </>
  );
}

describe("Presence", () => {
  it("keeps a closed dialog as it was until it has faded, and gives the page back at once", async () => {
    const { container, rerender } = render(<Page name={null} />);
    screen.getByRole("button", { name: "Behind" }).focus();
    rerender(<Page name="First" />);
    expect(container).toHaveAttribute("inert");
    rerender(<Page name={null} />);
    const scrim = document.querySelector(".scrim");
    expect(scrim).toHaveClass("leaving");
    expect(scrim).toHaveAttribute("inert");
    expect(scrim).toHaveTextContent("First");
    expect(container).not.toHaveAttribute("inert");
    expect(screen.getByRole("button", { name: "Behind" })).toHaveFocus();
    await act(async () => end());
    expect(document.querySelector(".dialog-host")).toBeNull();
  });

  it("opens a new, empty dialog while the old one fades", () => {
    const { rerender } = render(<Page name="First" />);
    screen.getByLabelText<HTMLInputElement>("Field").value = "typed";
    rerender(<Page name={null} />);
    rerender(<Page name="Second" />);
    expect(document.querySelectorAll(".scrim")).toHaveLength(1);
    expect(document.querySelector(".scrim")).not.toHaveClass("leaving");
    expect(screen.getByLabelText("Field")).toHaveValue("");
    expect(screen.getByLabelText("Field")).toHaveFocus();
  });

  it("a dismissed notice is inert while it fades", async () => {
    const notice = (text: string | null) => (
      <Presence>{text !== null ? <Notice onDismiss={() => {}}>{text}</Notice> : null}</Presence>
    );
    const { rerender } = render(notice("Deleted till."));
    rerender(notice(null));
    expect(screen.getByText("Deleted till.").closest("p")).toHaveAttribute("inert");
    await act(async () => end());
    expect(screen.queryByText("Deleted till.")).toBeNull();
  });
});
