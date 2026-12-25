import { describe, expect, it } from "vitest";
import { focusedSelection } from "./focused";

const NODES = [
  { id: "till", selected: true },
  { id: "exit" },
  { id: "ghost:shut", selectable: false },
];
const EDGES = [
  { id: "a", type: "connection", data: { index: 3 } },
  { id: "b", type: "connection", data: { index: 4 }, selected: true },
];

/** The element inside an item of the drawing that has the focus. */
function inside(kind: "node" | "edge", id: string): Element {
  const item = document.createElement("div");
  item.className = `react-flow__${kind}`;
  item.dataset.id = id;
  const port = document.createElement("button");
  item.append(port);
  return port;
}

describe("focusedSelection", () => {
  it("is the item with the focus, or one that holds it, when it is not selected", () => {
    const port = inside("node", "exit");
    const expected = { blocks: ["exit"], connections: [] };
    expect(focusedSelection(port, NODES, EDGES)).toEqual(expected);
    expect(focusedSelection(port.parentElement, NODES, EDGES)).toEqual(expected);
    expect(focusedSelection(inside("edge", "a"), NODES, EDGES)).toEqual({
      blocks: [],
      connections: [3],
    });
  });

  it("is nothing on a selected item, so that a key acts on the whole selection", () => {
    expect(focusedSelection(inside("node", "till"), NODES, EDGES)).toBeNull();
    expect(focusedSelection(inside("edge", "b"), NODES, EDGES)).toBeNull();
  });

  it("is nothing away from the items", () => {
    expect(focusedSelection(document.createElement("div"), NODES, EDGES)).toBeNull();
    expect(focusedSelection(inside("node", "ghost:shut"), NODES, EDGES)).toBeNull();
    expect(focusedSelection(inside("node", "gone"), NODES, EDGES)).toBeNull();
    expect(focusedSelection(null, NODES, EDGES)).toBeNull();
  });
});
