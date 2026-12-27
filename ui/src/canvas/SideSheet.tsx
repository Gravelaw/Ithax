/**
 * The side panel over the drawing (issue 1064; design-system.md "Spacing and layout"). It is
 * shown only while it has a reason: something is selected, a lesson is open (it holds the step
 * card), "N changes to review" or a problem asks for it, or the project's name in the top bar
 * opens the model's facts and parameters. It goes when the selection does, and with its Close.
 * Closed, it is hidden and inert, so F6 passes it by and its fields keep what they hold; the
 * same elements stay at every width, so that none loses a draft (review of pull request 192).
 */
import { type ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Pane } from "../panes/Pane";

export interface Sheet {
  open: boolean;
  setOpen: (open: boolean) => void;
  /**
   * Opens the panel, then moves the focus to the element `id` names once it can take it.
   * Every move of the focus into the side panel goes through here: a closed panel is
   * hidden and inert, so a plain `focus()` would do nothing (review of pull request 192).
   */
  reveal: (id?: string) => void;
}

/**
 * Whether the panel is open. `selected` names the selection, "" for none; `starts` opens it on
 * the model at first.
 */
export function useSheet(learning: boolean, selected: string, starts: boolean): Sheet {
  const [open, setOpen] = useState(learning || starts);
  const [target, setTarget] = useState<{ id: string | null } | null>(null);
  // It was asked for in the change being drawn: a selection that ends with it leaves it open.
  const asked = useRef(starts);
  useEffect(() => {
    if (learning) setOpen(true);
  }, [learning]);
  // In a lesson it stays when the selection goes, until its Close. It goes before the next paint:
  // until then the panel, and the project's name, would say that it shows the model.
  useLayoutEffect(() => {
    if (selected !== "") setOpen(true);
    else if (!learning && !asked.current) setOpen(false);
  }, [learning, selected]);
  useEffect(() => {
    asked.current = false;
  });
  useEffect(() => {
    const id = target?.id;
    if (id === undefined || id === null) return;
    // The settings of an item just chosen may still be on their way.
    let tries = 0;
    const look = () => {
      const element = document.getElementById(id);
      if (element !== null) {
        // What is folded away cannot take the focus.
        const folded = element.closest("details");
        if (folded !== null) folded.open = true;
        element.focus();
      } else if (tries++ < 30) frame = requestAnimationFrame(look);
    };
    let frame = requestAnimationFrame(look);
    return () => cancelAnimationFrame(frame);
  }, [target]);
  const reveal = useCallback((id?: string) => {
    asked.current = true;
    setOpen(true);
    setTarget({ id: id ?? null });
  }, []);
  return { open, setOpen, reveal };
}

export function SideSheet(props: {
  narrow: boolean;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
}): ReactNode {
  return (
    <div className={`side-sheet${props.open ? "" : " closed"}`} inert={!props.open}>
      <Pane
        name="side-panel"
        side="right"
        called="the side panel"
        className="side-pane"
        collapses={false}
        over={props.narrow}
        onClose={props.onClose}
        title={<p className="muted small">Details</p>}
      >
        {props.children}
      </Pane>
    </div>
  );
}
