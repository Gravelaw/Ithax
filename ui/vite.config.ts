import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { bundleBudget } from "./plugins/budget.ts";
import { notices } from "./plugins/notices.ts";

const licence = fileURLToPath(new URL("../LICENSE", import.meta.url));

// The service serves the build at /v1/ui/ (spec 3 "Endpoints"), so every asset address is
// relative to index.html.
export default defineConfig({
  base: "./",
  plugins: [
    react(),
    notices(licence),
    // What every screen loads at start, gzipped (issue 267,
    // docs/decisions/2026-12-15-chart-chunk-and-bundle-budget.md): 236,676 bytes when set,
    // with about 5% to grow; ECharts loads the first time a chart is shown, React Flow
    // (`@xyflow/system` is its core) when the Canvas is first opened (issue 704).
    bundleBudget({ startGzipBytes: 248_500, lazy: ["echarts", "zrender", "@xyflow/system"] }),
  ],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Fonts are files, never inlined as data: addresses, so the licence notices list them.
    assetsInlineLimit: 0,
    sourcemap: false,
  },
  server: {
    // The design tokens live in docs/design/tokens.json, outside ui/.
    fs: { allow: [".."] },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts", "src/**/*.test.tsx", "plugins/**/*.test.ts"],
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    restoreMocks: true,
  },
});
