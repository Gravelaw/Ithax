/**
 * The templates the Home gallery lists, read from the service under test: those whose model
 * the interface can open (`isDrawn`, issue 537), in id order. The end-to-end tests count
 * and name the gallery's cards from this, not from a number of their own (issue 442).
 */
import type { Template } from "../src/api/types";
import { isDrawn, notationOf } from "../src/canvas/notations/registry";
import type { Service } from "./service";

export async function galleryTitles(service: Pick<Service, "api">): Promise<string[]> {
  const { body } = await service.api("GET", "/v1/templates");
  const shown = (body as Template[])
    .filter((template) => isDrawn(template.domain))
    .map((template) => template.title);
  if (shown.length === 0) throw new Error("no template of a domain the Canvas draws");
  return shown;
}

/** Whether a model is drawn as a graph with places: a plan is a table, and other models rows. */
export function isGraph(domain: unknown): boolean {
  return ["blocks", "stock-flow", "agents"].includes(notationOf(domain).canvas);
}
