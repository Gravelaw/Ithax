/**
 * The Canvas screen, loaded when it is first opened (issue 704): React Flow is a large part of
 * what the interface would otherwise load at start (`ui/plugins/budget.ts`), and only the
 * Canvas uses it. Once loaded it is drawn at once.
 *
 * The styles stay in the start's stylesheet: other screens use rules of `canvas.css`, and the
 * order of the stylesheets does not depend on which screen was opened first.
 */
import "@xyflow/react/dist/style.css";
import "./canvas.css";
import { type ComponentProps, useEffect, useState } from "react";

type Screen = typeof import("./CanvasScreen").CanvasScreen;

let loaded: Screen | null = null;

/** A failed load reaches the screen's boundary, whose "Reload this screen" asks again. */
export function CanvasLoader(props: ComponentProps<Screen>) {
  const [Canvas, setCanvas] = useState<Screen | null>(() => loaded);
  const [failure, setFailure] = useState<{ error: unknown } | null>(null);
  useEffect(() => {
    if (loaded !== null) return;
    let live = true;
    import("./CanvasScreen").then(
      (module) => {
        loaded = module.CanvasScreen;
        if (live) setCanvas(() => module.CanvasScreen);
      },
      (error: unknown) => {
        if (live) setFailure({ error });
      },
    );
    return () => {
      live = false;
    };
  }, []);
  if (failure !== null) throw failure.error;
  if (Canvas === null) {
    return (
      <p className="canvas-message" role="status">
        Opening the project…
      </p>
    );
  }
  return <Canvas {...props} />;
}
