/**
 * Says that editing a model needs a wide window (issue 845; `docs/design/design-system.md`
 * "Spacing and layout"): on the screens that change the model, in a window under 768 px. It is the
 * window that is counted and not its text: larger text narrows the layout too (`narrow.ts`), but a
 * wider window is no answer to give someone who needs it. Nothing is taken away, and once it is dismissed it
 * stays away until the interface is opened again.
 */
import { useEffect, useState } from "react";
import { Notice } from "../components/Notice";
import type { Screen } from "./router";

const EDITING: readonly Screen[] = ["canvas", "data", "experiment"];

/** Below this the drawing has less room than the panels round it, in px of the window. */
export const WIDE_ENOUGH = 768;

export const WIDE_WORDS =
  "Editing a model needs a wide window, and this one is narrow. Results reads well here.";

export function WideNotice({ screen }: { screen: Screen }) {
  const [cramped, setCramped] = useState(() => window.innerWidth < WIDE_ENOUGH);
  useEffect(() => {
    const update = () => setCramped(window.innerWidth < WIDE_ENOUGH);
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);
  const [dismissed, setDismissed] = useState(false);
  if (!cramped || dismissed || !EDITING.includes(screen)) return null;
  return <Notice onDismiss={() => setDismissed(true)}>{WIDE_WORDS}</Notice>;
}
