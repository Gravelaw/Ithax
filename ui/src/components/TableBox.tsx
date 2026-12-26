import type { ReactNode } from "react";

/** The box of a table that may be wider than the page: it scrolls, by the keyboard too. */
export function TableBox({
  label,
  className = "",
  children,
}: {
  /** What the table holds, for the reader who comes to the box by the keyboard. */
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section
      className={`table-wrap ${className}`.trim()}
      // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling region takes the focus, so the keyboard can scroll it (WCAG 2.1.1)
      tabIndex={0}
      aria-label={label}
    >
      {children}
    </section>
  );
}
