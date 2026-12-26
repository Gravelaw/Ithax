import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { coffeeShop } from "../test/fakeModel";
import { RunOptions } from "./RunOptions";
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

it("says on its button what is not as usual", async () => {
  const model = { ...coffeeShop(), run: { target: "remote", fidelity: "sketch" } };
  render(
    <RunOptions
      model={model}
      experiments={{ listed: LISTED, shown: "rush", onChoose: vi.fn() }}
      where={{ ...here, host: "me@build-1" }}
    />,
  );
  expect(options()).toHaveAccessibleName("Run options: rush, Sketch, me@build-1");
  expect(options()).toHaveTextContent("rush, Sketch, me@build-1");
});

it("is not there with nothing to choose, as for a plan with no remote host", () => {
  const { container } = render(<RunOptions model={coffeeShop()} where={here} />);
  expect(container).toBeEmptyDOMElement();
});
