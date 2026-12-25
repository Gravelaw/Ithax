/**
 * Putting an item's name in the expression being written by clicking the item (spec 3 "System
 * dynamics models", Information links): the name goes to the draft at the caret, and nothing is
 * sent until the field is left. The field listens for `NAME_EVENT` (`SettingFields.tsx`).
 */
import { type MouseEvent, useRef } from "react";
import type { Model } from "../../api/types";
import { components } from "../model";
import { NAME_EVENT } from "../SettingFields";

export function useNaming(isOn: boolean, model: Model, selected: readonly string[]) {
  const named = useRef(false);
  return {
    /** Takes a press on an item while an expression has the focus; whether it did. */
    press: (event: MouseEvent): boolean => {
      named.current = false;
      const field = document.activeElement?.closest(".expression");
      if (!isOn || !field || event.button !== 0) return false;
      const node = (event.target as Element).closest<HTMLElement>(".react-flow__node");
      const id = node?.dataset.id;
      if (id === undefined || !components(model).some((item) => item.id === id)) return false;
      // The focus stays in the field, and the item is neither dragged nor selected.
      event.preventDefault();
      event.stopPropagation();
      named.current = true;
      // An expression cannot use the item it belongs to, the one the side panel shows.
      if (!selected.includes(id)) field.dispatchEvent(new CustomEvent(NAME_EVENT, { detail: id }));
      return true;
    },
    click: (event: MouseEvent) => {
      if (named.current) event.stopPropagation();
      named.current = false;
    },
  };
}
