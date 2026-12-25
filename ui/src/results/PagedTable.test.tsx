/** A long table of named rows: pages, "Show all", the filter and sorting (issue 693). */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { type PagedColumn, PagedTable } from "./PagedTable";

interface Row {
  name: string;
  value: number | null;
}
const COLUMNS: readonly PagedColumn<Row>[] = [
  { heading: "Value", value: ({ value }) => value, text: ({ value }) => String(value) },
];
const atZero = ({ value }: Row) => value === 0;

/** `count` rows named `x[1]`…, the odd ones at 0. */
const many = (count: number): Row[] =>
  Array.from({ length: count }, (_, at) => ({
    name: `x[${at + 1}]`,
    value: at % 2 === 0 ? 0 : at,
  }));

function show(rows: readonly Row[], zeros = true) {
  render(
    <PagedTable
      caption="The value of each decision"
      noun="decision"
      rows={rows}
      columns={COLUMNS}
      {...(zeros ? { atZero } : {})}
    />,
  );
  return userEvent.setup();
}
const names = () => screen.getAllByRole("rowheader").map((cell) => cell.textContent);
const status = () => screen.getByRole("status").textContent;

describe("a long table", () => {
  it("draws a page's rows of a hundred thousand, and turns to the next", async () => {
    const user = show(many(100_000));
    expect(names()).toHaveLength(25);
    expect(status()).toBe("1 to 25 of 50,000 decisions not at 0");
    const back = screen.getByRole("button", { name: "Previous decisions" });
    expect(back).toHaveAttribute("aria-disabled", "true");
    await user.click(back);
    await user.click(screen.getByRole("button", { name: "Next decisions" }));
    expect(status()).toBe("26 to 50 of 50,000 decisions not at 0");
    expect(names()[0]).toBe("x[52]");
  });

  it("stops at the last page", async () => {
    const user = show(many(40), false);
    const next = screen.getByRole("button", { name: "Next decisions" });
    await user.click(next);
    expect(status()).toBe("26 to 40 of 40 decisions");
    expect(next).toHaveAttribute("aria-disabled", "true");
    await user.click(next);
    expect(status()).toBe("26 to 40 of 40 decisions");
  });

  it("keeps what is at 0 behind Show all", async () => {
    const user = show(many(12));
    expect(names()).toEqual(["x[2]", "x[4]", "x[6]", "x[8]", "x[10]", "x[12]"]);
    expect(status()).toBe("6 decisions not at 0");
    await user.click(screen.getByRole("button", { name: "Show all 12" }));
    expect(names()).toHaveLength(12);
    expect(status()).toBe("12 decisions");
    await user.click(screen.getByRole("button", { name: "Hide the 6 at 0" }));
    expect(names()).toHaveLength(6);
  });

  it("filters by name from the first page, and says what matches at 0", async () => {
    const user = show(many(300));
    await user.click(screen.getByRole("button", { name: "Next decisions" }));
    const filter = screen.getByRole("searchbox", { name: "Filter decisions" });
    await user.type(filter, "[[1");
    expect(status()).toBe("1 to 25 of 55 decisions not at 0 match, and 56 at 0");
    await user.clear(filter);
    await user.type(filter, "X[[12]");
    expect(names()).toEqual(["x[12]"]);
    expect(status()).toBe("1 decision not at 0 matches");
    await user.clear(filter);
    await user.type(filter, "x[[11]");
    expect(screen.queryByRole("table")).toBeNull();
    expect(status()).toBe("No decision not at 0 matches; 1 at 0 does");
    await user.clear(filter);
    await user.type(filter, "nothing");
    expect(status()).toBe("No decision not at 0 matches");
  });

  it("sorts a number from the largest and a name in its number's order, an unknown last", async () => {
    const user = show([
      { name: "w10", value: 2 },
      { name: "w2", value: null },
      { name: "w1", value: -5 },
      { name: "w3", value: 7 },
    ]);
    const sort = (name: string) =>
      user.click(screen.getByRole("button", { name: new RegExp(`^${name}`) }));
    await sort("Value");
    expect(names()).toEqual(["w3", "w10", "w1", "w2"]);
    expect(screen.getByRole("columnheader", { name: /Value/ })).toHaveAttribute(
      "aria-sort",
      "descending",
    );
    await sort("Value");
    expect(names()).toEqual(["w1", "w10", "w3", "w2"]);
    await sort("Decision");
    expect(names()).toEqual(["w1", "w2", "w3", "w10"]);
    await sort("Decision");
    expect(names()).toEqual(["w10", "w3", "w2", "w1"]);
  });

  it("is a plain table when it is short, and says so when every row is at 0", () => {
    show([{ name: "chairs", value: 24 }]);
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("searchbox")).toBeNull();
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
  });

  it("offers every row when all are at 0", async () => {
    const user = show([{ name: "chairs", value: 0 }]);
    expect(status()).toBe("Every decision is at 0");
    await user.click(screen.getByRole("button", { name: "Show all 1" }));
    expect(names()).toEqual(["chairs"]);
  });
});
