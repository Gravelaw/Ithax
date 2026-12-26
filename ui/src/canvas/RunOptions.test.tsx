import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { coffeeShop } from "../test/fakeModel";
import { NextRun, RunOptions } from "./RunOptions";
import type { TargetChoice } from "./RunTarget";

const here: TargetChoice = { host: null, picked: null, choose: vi.fn() };
const LISTED = [{ id: "rush" }, { id: "base" }];
const options = () => screen.getByRole("button", { name: /^Run options/ });

it("opens the options, and closes them by its button, Escape, a press outside and Tab", async () => {
  const user = userEvent.setup();
  render(
    <>
      <RunOptions
        model={coffeeShop()}
        experiments={{ listed: LISTED, shown: "base", onChoose: vi.fn() }}
        where={here}
      />
      <button type="button">After</button>
    </>,
  );
  const list = () => screen.queryByRole("group", { name: "Run options" });
  expect(options()).toHaveAttribute("aria-expanded", "false");
  expect(list()).toBeNull();
  await user.click(options());
  expect(list()).toBeVisible();
  expect(options()).toHaveAttribute("aria-expanded", "true");
  await user.click(options());
  expect(list()).toBeNull();

  await user.click(options());
  await user.tab();
  expect(screen.getByRole("combobox", { name: "Experiment" })).toHaveFocus();
  await user.keyboard("{Escape}");
  expect(list()).toBeNull();
  expect(options()).toHaveFocus();

  await user.keyboard("{Enter}");
  await user.tab();
  await user.tab();
  expect(screen.getByRole("button", { name: "After" })).toHaveFocus();
  expect(list()).toBeNull();

  await user.click(options());
  await user.click(document.body);
  expect(list()).toBeNull();
});

it("says beside Run what is not as usual", async () => {
  const model = { ...coffeeShop(), run: { target: "remote", fidelity: "sketch" } };
  const choices = {
    model,
    experiments: { listed: LISTED, shown: "rush", onChoose: vi.fn() },
    where: { ...here, host: "me@build-1" },
  };
  render(
    <>
      <NextRun {...choices} />
      <RunOptions {...choices} />
    </>,
  );
  expect(options()).toHaveAccessibleName("Run options: rush, Sketch, me@build-1");
  expect(options()).toHaveTextContent("");
  expect(screen.getByText("Next run: rush, Sketch, me@build-1")).toBeVisible();
});

it("says where a plan runs while there is no remote host, and nothing of a usual run", async () => {
  render(
    <>
      <NextRun model={coffeeShop()} where={here} />
      <RunOptions model={coffeeShop()} where={here} />
    </>,
  );
  expect(screen.queryByText(/^Next run/)).toBeNull();
  await userEvent.click(options());
  expect(screen.getByRole("group")).toHaveTextContent("Runs go on this computer.");
});
