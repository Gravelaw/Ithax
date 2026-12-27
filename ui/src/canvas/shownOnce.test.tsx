/** An issue is shown once beside its field, and in the panel's list only where no field shows it
 * (spec 3 "Shown once"; issue 596). */
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import type { Issue } from "../api/types";
import { useUnclaimed } from "../issues/claims";
import { issue } from "../test/fakes";
import { FieldIssues } from "./SettingFields";

const FIELD = issue("X001", "Of a field.", "/components/0/params/capacity");
const BLOCK = issue("X002", "Of the block.", "/components/0");

function Panel({ all, fields }: { all: Issue[]; fields: Issue[][] }) {
  const { rest, claiming } = useUnclaimed(all);
  return (
    <>
      <ul aria-label="Of no field">
        {rest.map(({ message }) => (
          <li key={message}>{message}</li>
        ))}
      </ul>
      {claiming(fields.map((issues, at) => <FieldIssues key={String(at)} issues={issues} />))}
    </>
  );
}

const listed = () => screen.getByRole("list", { name: "Of no field" }).textContent;

it("lists only the issues that no field shows, as fields come and go", () => {
  const all = [FIELD, BLOCK];
  const { rerender } = render(<Panel all={all} fields={[[]]} />);
  expect(listed()).toBe("Of a field.Of the block.");
  rerender(<Panel all={all} fields={[[FIELD]]} />);
  expect(listed()).toBe("Of the block.");
  expect(screen.getAllByText("Of a field.")).toHaveLength(1);
  // Two fields may show one issue, and one of them may go.
  rerender(<Panel all={all} fields={[[FIELD], [FIELD]]} />);
  expect(listed()).toBe("Of the block.");
  rerender(<Panel all={all} fields={[[], [FIELD]]} />);
  expect(listed()).toBe("Of the block.");
  rerender(<Panel all={all} fields={[[], []]} />);
  expect(listed()).toBe("Of a field.Of the block.");
});
