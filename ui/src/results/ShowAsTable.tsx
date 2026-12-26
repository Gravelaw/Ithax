import { type ReactNode, useState } from "react";

/** A button that shows a chart's numbers, or whatever else `children` is, under it. */
export function ShowAsTable({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="link"
        aria-expanded={open}
        aria-label={`${open ? "Hide the table" : "Show as table"}: ${label}`}
        onClick={() => setOpen((shown) => !shown)}
      >
        {open ? "Hide the table" : "Show as table"}
      </button>
      {open ? <div className="table-wrap">{children}</div> : null}
    </>
  );
}
