/**
 * The words and the icon of what is to fill in (`toFillIn.ts`; `design-system.md` "Block states"),
 * on a block, beside a field and on a plan. After a press of Run it has the look of an error.
 */
import { PencilSimpleIcon } from "@phosphor-icons/react";
import type { Issue } from "../api/types";
import { isTried, TO_FILL_IN } from "./toFillIn";

export const unsetClass = (isPressed: boolean): string => `unset${isPressed ? " unset-tried" : ""}`;

export function UnsetWords() {
  return (
    <>
      <PencilSimpleIcon aria-hidden="true" size={14} />
      {TO_FILL_IN}
    </>
  );
}

/** Beside the field that `of` is about, for the control to be described by. */
export function UnsetMark({ id, of }: { id?: string; of: readonly Issue[] }) {
  return (
    <p {...(id === undefined ? {} : { id })} className={unsetClass(of.some(isTried))}>
      <UnsetWords />
    </p>
  );
}
