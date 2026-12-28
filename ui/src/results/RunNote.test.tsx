/** The note kept with a run (issue 1144). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it } from "vitest";
import type { ApiClient } from "../api/client";
import { errorBody, FakeService } from "../test/fakes";
import { aRun, RID } from "../test/runs";
import { RunNote } from "./RunNote";

function Shown({ client, first }: { client: ApiClient; first: string | null }) {
  const [note, setNote] = useState(first);
  return <RunNote client={client} rid={RID} note={note} onKept={setNote} />;
}

function show(fake: FakeService, first: string | null = null) {
  render(<Shown client={fake.client()} first={first} />);
  return userEvent.setup();
}

it("is written, saved and changed, the focus going with it", async () => {
  const fake = new FakeService().answer(
    `PATCH /v1/runs/${RID}`,
    aRun({ note: "Two tills: no queue." }),
  );
  const user = show(fake);
  await user.click(screen.getByRole("button", { name: "Add a note" }));
  const field = screen.getByRole("textbox", { name: "Note on this run" });
  expect(field).toHaveFocus();
  await user.type(field, " Two tills: no queue. ");
  await user.click(screen.getByRole("button", { name: "Save the note" }));
  expect(await screen.findByText("Two tills: no queue.")).toBeVisible();
  expect(fake.requested("PATCH", `/v1/runs/${RID}`)[0]?.body).toEqual({
    note: " Two tills: no queue. ",
  });
  const change = screen.getByRole("button", { name: "Change the note" });
  expect(change).toHaveFocus();
  await user.click(change);
  expect(screen.getByRole("textbox")).toHaveValue("Two tills: no queue.");
});

it("stays as typed when it cannot be saved, and as it was when it is left", async () => {
  const fake = new FakeService();
  const refused = errorBody("E186", "The note cannot be written.");
  fake.on(`PATCH /v1/runs/${RID}`, () => ({ status: 400, body: refused }));
  const user = show(fake, "One till.");
  await user.click(screen.getByRole("button", { name: "Change the note" }));
  await user.type(screen.getByRole("textbox"), " Then two.");
  await user.click(screen.getByRole("button", { name: "Save the note" }));
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(screen.getByRole("textbox")).toHaveValue("One till. Then two.");
  await user.click(screen.getByRole("button", { name: "Leave it as it was" }));
  expect(screen.getByText("One till.")).toBeVisible();
});

it("takes no more words while it is being saved, and is not left then", async () => {
  let answer = (_: unknown) => {};
  const client = {
    changeRun: () =>
      new Promise((resolve) => {
        answer = resolve;
      }),
  } as unknown as ApiClient;
  render(<Shown client={client} first="Old." />);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Change the note" }));
  await user.type(screen.getByRole("textbox"), " New.");
  await user.click(screen.getByRole("button", { name: "Save the note" }));
  await user.type(screen.getByRole("textbox"), " More.");
  await user.click(screen.getByRole("button", { name: "Leave it as it was" }));
  expect(screen.getByRole("textbox")).toHaveValue("Old. New.");
  answer({ kind: "ok", data: aRun({ note: "Old. New." }) });
  expect(await screen.findByText("Old. New.", { selector: "p" })).toBeVisible();
});
