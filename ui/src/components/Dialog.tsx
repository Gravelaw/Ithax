/**
 * A modal dialog (`docs/design/design-system.md` "Confirmation dialog";
 * `docs/design/accessibility.md` "Focus order").
 *
 * It renders on a scrim at the end of `document.body` and makes everything else `inert`,
 * so neither the pointer nor Tab can leave it (no keyboard trap: the dialog's own controls
 * close it). Opening moves focus to `initialFocus`, else to the first control; closing
 * returns focus to where it was. Escape calls `onEscape` when given. Inside `Presence` a
 * closed dialog fades, and by then the page is usable and has its focus back.
 */
import { type ReactNode, type RefObject, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { useLeaving } from "./Presence";

const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export interface DialogProps {
  labelledBy: string;
  describedBy?: string;
  onEscape?: () => void;
  initialFocus?: RefObject<HTMLElement | null>;
  children: ReactNode;
}

export function Dialog({ labelledBy, describedBy, onEscape, initialFocus, children }: DialogProps) {
  const host = useRef<HTMLDivElement | null>(null);
  if (host.current === null && typeof document !== "undefined") {
    host.current = document.createElement("div");
    host.current.className = "dialog-host";
  }
  const panel = useRef<HTMLDivElement>(null);
  const { leaving, hold } = useLeaving();

  useEffect(() => {
    const element = host.current;
    if (element === null) return;
    document.body.append(element);
    hold(element);
    return () => element.remove();
  }, [hold]);

  useEffect(() => {
    const element = host.current;
    if (element === null || leaving) return;
    const before = document.activeElement as HTMLElement | null;
    const made: Element[] = [];
    for (const sibling of Array.from(document.body.children)) {
      if (sibling !== element && !sibling.hasAttribute("inert")) {
        sibling.setAttribute("inert", "");
        made.push(sibling);
      }
    }
    const target =
      initialFocus?.current ?? panel.current?.querySelector<HTMLElement>(FOCUSABLE) ?? null;
    target?.focus();
    return () => {
      for (const sibling of made) sibling.removeAttribute("inert");
      before?.focus();
    };
  }, [initialFocus, leaving]);

  if (host.current === null) return null;
  return createPortal(
    <div className={leaving ? "scrim leaving" : "scrim"} inert={leaving}>
      <div
        ref={panel}
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-describedby={describedBy}
        onKeyDown={(event) => {
          if (event.key === "Escape" && onEscape !== undefined) {
            event.stopPropagation();
            onEscape();
          }
        }}
      >
        {children}
      </div>
    </div>,
    host.current,
  );
}
