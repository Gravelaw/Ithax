import { type ReactNode, useState } from "react";
import { TableBox } from "../components/TableBox";

/** A button that shows a chart's numbers, or whatever else `children` is, under it. While they are
 * not ready nothing is shown, and whether they were open is kept. */
export function ShowAsTable({
  label,
  isReady = true,
  children,
}: {
  label: string;
  isReady?: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  if (!isReady) return null;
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
      {open ? <TableBox label={label}>{children}</TableBox> : null}
    </>
  );
}
