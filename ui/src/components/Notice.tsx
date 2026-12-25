/**
 * A one-line notice (docs/design/design-system.md "Controls"), with a close button when it
 * can be dismissed. Inside `Presence` it fades when it goes, out of the pointer's way.
 */
import { XIcon } from "@phosphor-icons/react";
import type { ReactNode } from "react";
import { useLeaving } from "./Presence";

export function Notice({
  kind,
  onDismiss,
  children,
}: {
  kind?: "error" | "outside";
  onDismiss?: () => void;
  children: ReactNode;
}) {
  const { leaving, hold } = useLeaving();
  return (
    <p
      ref={hold}
      className={`notice${kind ? ` notice-${kind}` : ""}${leaving ? " leaving" : ""}`}
      inert={leaving}
    >
      <span>{children}</span>
      {onDismiss ? (
        <button type="button" className="icon-button" aria-label="Dismiss" onClick={onDismiss}>
          <XIcon aria-hidden="true" size={14} />
        </button>
      ) : null}
    </p>
  );
}
