/**
 * The templates the Home gallery lists, read from the service under test: those whose model
 * the interface can open (`OPENABLE_DOMAINS`, issue 537), in id order. The end-to-end tests count
 * and name the gallery's cards from this, not from a number of their own (issue 442).
 */
import { canOpen, OPENABLE_DOMAINS, type Template } from "../src/api/types";
import type { Service } from "./service";

export async function galleryTitles(
  service: Pick<Service, "api">,
): Promise<string[]> {
  const { body } = await service.api("GET", "/v1/templates");
  const shown = (body as Template[])
    .filter(canOpen)
    .map((template) => template.title);
  if (shown.length === 0)
    throw new Error(`no template of ${OPENABLE_DOMAINS.join(", ")}`);
  return shown;
}
