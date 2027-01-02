/**
 * Putting an item's name in the expression being written by clicking the item (spec 3 "System
 * dynamics models", Information links): the name goes to the draft at the caret, and nothing is
 * sent until the field is left. Where a name cannot stand, as after a finished number, the click
 * selects the item, as it does with no field in focus (issue 1025). The field listens for
 * `NAME_EVENT` (`SettingFields.tsx`).
 */
import { type MouseEvent, useRef } from "react";
import type { Model } from "../../api/types";
import { components } from "../model";
import { NAME_EVENT } from "../SettingFields";

/** Whether a name can stand where the caret is: in an empty field, after an operator, a bracket
 * or a comma, and before another or the end. A field reached with Tab has all its text chosen,
 * and the name then goes last (`insert` in `SettingFields.tsx`). */
export function nameFits(text: string, start: number, end: number): boolean {
  const all = start === 0 && end === text.length;
  const before = text.slice(0, all ? end : start);
  return /(^|[-+*/^(,<>=!])\s*$/.test(before) && /^\s*($|[-+*/^),<>=!])/.test(text.slice(end));
}

function takesName(field: Element): boolean {
  const box = field.querySelector("input, textarea") as HTMLInputElement | null;
  if (box === null) return false;
  const end = box.value.length;
  return nameFits(box.value, box.selectionStart ?? end, box.selectionEnd ?? end);
}

export function useNaming(isOn: boolean, model: Model, selected: readonly string[]) {
  const named = useRef(false);
  return {
    /** Takes a press on an item while an expression has the focus; whether it did. */
    press: (event: MouseEvent): boolean => {
      named.current = false;
      const field = document.activeElement?.closest(".expression:not([data-item])");
      if (!isOn || !field || event.button !== 0) return false;
      const node = (event.target as Element).closest<HTMLElement>(".react-flow__node");
      const id = node?.dataset.id;
      if (id === undefined || !components(model).some((item) => item.id === id)) return false;
      // An expression cannot use the item it belongs to, the one the side panel shows: a press on
      // that one leaves the field as it is.
      const own = selected.includes(id);
      if (!own && !takesName(field)) return false;
      // The focus stays in the field, and the item is neither dragged nor selected.
      event.preventDefault();
      event.stopPropagation();
      named.current = true;
      if (!own) field.dispatchEvent(new CustomEvent(NAME_EVENT, { detail: id }));
      return true;
    },
    click: (event: MouseEvent) => {
      if (named.current) event.stopPropagation();
      named.current = false;
    },
  };
}
