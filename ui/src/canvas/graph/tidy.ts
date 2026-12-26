/** Tidy: every item goes where the layout puts it, as if the model held no place for any. */
import type { Component, Model } from "../../api/types";
import { components, type Point } from "../model";
import { own } from "../own";
import type { GraphNotation } from "./types";

/** A component without its places; a size the user gave it stays. */
function unplaced({ ui, ...rest }: Component): Component {
  const sizes = ["width", "height"].flatMap((key) => {
    const size = own(ui, key);
    return typeof size === "number" ? [[key, size] as const] : [];
  });
  return sizes.length === 0 ? rest : { ...rest, ui: Object.fromEntries(sizes) };
}

/** The new place of each item that is not where the layout puts it. */
export function tidied(graph: Pick<GraphNotation, "places">, model: Model): Map<string, Point> {
  const now = graph.places(model);
  const laid = graph.places({ ...model, components: components(model).map(unplaced) });
  return new Map(
    [...laid]
      .filter(([id, { x, y }]) => now.get(id)?.x !== x || now.get(id)?.y !== y)
      .map(([id, { x, y }]) => [id, { x, y }]),
  );
}
