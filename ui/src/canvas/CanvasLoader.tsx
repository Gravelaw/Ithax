/**
 * The Canvas screen, loaded when it is first opened (issue 704): React Flow is a large part of
 * what the interface would otherwise load at start (`ui/plugins/budget.ts`), and only the
 * Canvas uses it.
 *
 * The styles stay in the start's stylesheet: other screens use rules of `canvas.css`, and the
 * order of the stylesheets does not depend on which screen was opened first.
 */
import "@xyflow/react/dist/style.css";
import "./canvas.css";
import type { ComponentProps } from "react";
import { LoadedWhenShown, partOf } from "../components/LoadedWhenShown";

const CANVAS = partOf(() => import("./CanvasScreen").then((module) => module.CanvasScreen));

export function CanvasLoader(props: ComponentProps<typeof import("./CanvasScreen").CanvasScreen>) {
  return (
    <LoadedWhenShown part={CANVAS} props={props}>
      <p className="canvas-message" role="status">
        Opening the project…
      </p>
    </LoadedWhenShown>
  );
}
