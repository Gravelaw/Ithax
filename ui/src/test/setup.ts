import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
  window.location.hash = "";
});

// React Flow measures its nodes; jsdom lays nothing out (React Flow's guide to testing).
class ResizeObserverStub {
  constructor(private readonly callback: ResizeObserverCallback) {}
  observe(target: Element): void {
    this.callback([{ target } as ResizeObserverEntry], this as unknown as ResizeObserver);
  }
  unobserve(): void {}
  disconnect(): void {}
}

class DOMMatrixReadOnlyStub {
  m22: number;
  constructor(transform?: string) {
    const scale = transform?.match(/scale\(([0-9.]+)\)/)?.[1];
    this.m22 = scale !== undefined ? Number(scale) : 1;
  }
}

Object.assign(globalThis, {
  ResizeObserver: ResizeObserverStub,
  DOMMatrixReadOnly: DOMMatrixReadOnlyStub,
});
// A block is 211 × 96 px, another item of a drawing 176 × 64 px; the panes over the drawing take none of it; every other element (the
// flow's panes) is 1,000 × 600 px.
Object.defineProperties(HTMLElement.prototype, {
  offsetHeight: {
    get(this: HTMLElement) {
      if (this.classList.contains("react-flow__node-block")) return 96;
      if (this.classList.contains("react-flow__node")) return 64;
      return this.style.height.endsWith("px") ? Number.parseFloat(this.style.height) : 600;
    },
  },
  offsetWidth: {
    get(this: HTMLElement) {
      if (this.classList.contains("react-flow__node-block")) return 211;
      if (this.classList.contains("react-flow__node")) return 176;
      if (this.matches(".palette, .side-sheet")) return 0;
      return this.style.width.endsWith("px") ? Number.parseFloat(this.style.width) : 1000;
    },
  },
});
(SVGElement.prototype as unknown as { getBBox: () => DOMRect }).getBBox = () =>
  ({ x: 0, y: 0, width: 0, height: 0 }) as DOMRect;
// Nor does it measure a line: each is out of reach until a test says where it runs.
Object.assign(SVGElement.prototype, {
  getTotalLength: () => 0,
  getPointAtLength: () => ({ x: Number.POSITIVE_INFINITY, y: 0 }),
});
// jsdom has no layout to find an element by, and captures no pointer.
document.elementFromPoint = () => null;
HTMLElement.prototype.setPointerCapture = () => {};
