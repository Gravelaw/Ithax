/**
 * Says that editing a model needs a wide window (issue 845; `docs/design/design-system.md`
 * "Spacing and layout"): on the screens that change the model, where the window is so narrow for
 * its text that little of the drawing is left. Nothing is taken away, and once it is dismissed it
 * stays away until the interface is opened again.
 */
import { useState } from "react";
import { Notice } from "../components/Notice";
import { CRAMPED_REM, useNarrow } from "./narrow";
import type { Screen } from "./router";

const EDITING: readonly Screen[] = ["canvas", "data", "experiment"];

export const WIDE_WORDS =
  "Editing a model needs a wide window, and this one is narrow for the size of its text. Results reads well here.";

export function WideNotice({ screen }: { screen: Screen }) {
  const cramped = useNarrow(CRAMPED_REM);
  const [dismissed, setDismissed] = useState(false);
  if (!cramped || dismissed || !EDITING.includes(screen)) return null;
  return <Notice onDismiss={() => setDismissed(true)}>{WIDE_WORDS}</Notice>;
}
