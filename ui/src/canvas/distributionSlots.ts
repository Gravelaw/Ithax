/**
 * The one walk over a component type's distribution slots (reviews of PR 402): a
 * distribution setting, a distribution field of an object setting (a failure's
 * `preventive` `duration`), and each entry of a named object whose values are
 * distributions (a source's `attributes`), each with its dimension from the service's
 * catalogue. The Data screen's targets and the dimension test both walk through here, so
 * they cannot differ on which slots exist or what they take.
 */
import type { SettingDescription } from "../api/types";

export interface DistributionSlot {
  /** The slot's path in the block's `params`. Without `params` a named entry is
   * `<name>`, the name the catalogue gives its values. */
  path: string[];
  /** The distribution's description, its `dimension` included. */
  setting: SettingDescription;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Each distribution slot of `settings`. With `params`, a block's own: an object setting's
 * fields only when the block holds the object, and a named object's entries by the names
 * it holds. Without `params`, every slot the type can have.
 */
export function distributionSlots(
  settings: readonly SettingDescription[],
  params?: Readonly<Record<string, unknown>>,
): DistributionSlot[] {
  const found: DistributionSlot[] = [];
  for (const setting of settings) {
    const held = params?.[setting.name];
    if (setting.kind === "distribution") {
      found.push({ path: [setting.name], setting });
    } else if (setting.kind === "object" && setting.many !== true) {
      if (params !== undefined && (!isObject(held) || held === null)) continue;
      if (setting.values?.kind === "distribution") {
        const names = params === undefined ? [`<${setting.values.name}>`] : Object.keys(held ?? {});
        for (const name of names)
          found.push({ path: [setting.name, name], setting: setting.values });
      }
      for (const field of setting.fields ?? []) {
        if (field.kind === "distribution")
          found.push({ path: [setting.name, field.name], setting: field });
      }
    }
  }
  return found;
}
