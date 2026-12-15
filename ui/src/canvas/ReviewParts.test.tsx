/**
 * The review's notice (sixth review of pull request 505): dismissing it goes to the
 * session, so a notice dismissed on one screen stays dismissed on every other.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ReviewNotice } from "./ReviewParts";

describe("the review's notice", () => {
  it("is dismissed in the session, not on the screen", async () => {
    const session = { dismissReviewNotice: vi.fn() };
    const notice = { text: "This change names exit.", seq: 1, refusal: true };
    const { rerender } = render(<ReviewNotice notice={notice} session={session} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Dismiss" }));
    expect(session.dismissReviewNotice).toHaveBeenCalledTimes(1);
    // The screen keeps no dismissal of its own: the same notice shows until the session drops it.
    rerender(<ReviewNotice notice={notice} session={session} />);
    expect(screen.getByText("This change names exit.")).toBeVisible();
    rerender(<ReviewNotice notice={null} session={session} />);
    expect(screen.queryByText("This change names exit.")).toBeNull();
  });
});
