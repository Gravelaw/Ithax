/**
 * The side panel as an overlay when the window is narrow (#93; design-system.md "Spacing
 * and layout": "Below 1024 px wide the side panel becomes an overlay that opens on
 * selection"). It opens when a block or connection is selected, and in a lesson, whose
 * step card it holds; "Close the panel" closes it, and "Show the panel" in the top bar
 * opens it on the model's parameters, and "N changes to review" on the review list. Closed,
 * it is hidden and inert, so F6 passes it by and its fields keep what they hold. At the
 * designed width the same wrapper is `display: contents`, so the panel is the plain column
 * and crossing the width never remounts it, which would lose a draft (review of pull request 192).
 *
 * As a column it is a pane, which the user can resize and collapse (issue 714). A new
 * selection leaves a collapsed one as it is; a problem chosen, F2, the review list and a
 * lesson's start open it (`reveal`).
 */
import { SidebarSimpleIcon, XIcon } from "@phosphor-icons/react";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { Pane } from "../panes/Pane";
import { expanded } from "../panes/sizes";
import { useSettings } from "../settings/SettingsContext";

export interface Sheet {
  open: boolean;
  setOpen: (open: boolean) => void;
  /**
   * Opens the overlay, then moves the focus to the element `id` names once it can take it.
   * Every move of the focus into the side panel goes through here: a closed overlay is
   * hidden and inert, so a plain `focus()` would do nothing (review of pull request 192).
   */
  reveal: (id?: string) => void;
}

/** Whether the overlay is open: opened by each new selection, at a lesson's start, and by `reveal`. */
export function useSheet(learning: boolean, selected: string): Sheet {
  const { setPane } = useSettings();
  const [open, setOpen] = useState(learning);
  const [target, setTarget] = useState<{ id: string | null } | null>(null);
  useEffect(() => {
    if (selected !== "") setOpen(true);
  }, [selected]);
  useEffect(() => {
    const id = target?.id;
    if (id === undefined || id === null) return;
    // The settings of an item just chosen may still be on their way.
    let tries = 0;
    const look = () => {
      const element = document.getElementById(id);
      if (element !== null) element.focus();
      else if (tries++ < 30) frame = requestAnimationFrame(look);
    };
    let frame = requestAnimationFrame(look);
    return () => cancelAnimationFrame(frame);
  }, [target]);
  const reveal = useCallback(
    (id?: string) => {
      setOpen(true);
      setPane("side-panel", expanded);
      setTarget({ id: id ?? null });
    },
    [setPane],
  );
  // The lesson's step card is in the panel.
  useEffect(() => {
    if (learning) setPane("side-panel", expanded);
  }, [learning, setPane]);
  return { open, setOpen, reveal };
}

export function SideSheet(props: {
  narrow: boolean;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
}): ReactNode {
  const closed = props.narrow && !props.open;
  return (
    <div
      className={`side-sheet${props.narrow ? " narrow" : ""}${closed ? " closed" : ""}`}
      inert={closed}
    >
      {props.narrow ? (
        <div className="side-sheet-bar">
          <button
            type="button"
            className="icon-button"
            aria-label="Close the panel"
            onClick={props.onClose}
          >
            <XIcon aria-hidden="true" size={16} />
          </button>
        </div>
      ) : null}
      <Pane
        name="side-panel"
        side="right"
        called="the side panel"
        className="side-pane"
        over={props.narrow}
        title={<p className="muted small">Details</p>}
      >
        {props.children}
      </Pane>
    </div>
  );
}

export function ShowPanel(props: { onShow: () => void }): ReactNode {
  return (
    <button type="button" className="secondary" onClick={props.onShow}>
      <SidebarSimpleIcon aria-hidden="true" size={16} />
      Show the panel
    </button>
  );
}
