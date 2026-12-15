/// <reference types="vitest/config" />
import { defineConfig } from "vite";

// The web app (MOBILE-SPEC section 9). Preact through the automatic JSX runtime
// (tsconfig: jsxImportSource), so no plugin is needed.
export default defineConfig({
  base: "./",
  build: { outDir: "dist", sourcemap: true },
  // The Python worker is an ES module; Pyodide itself is loaded from public/pyodide/.
  worker: { format: "es" },
  test: {
    include: ["tests/unit/**/*.test.ts", "tests/pyodide/**/*.test.ts"],
    environment: "node",
  },
});
