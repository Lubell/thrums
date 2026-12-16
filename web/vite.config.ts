/// <reference types="vitest/config" />
import { defineConfig, type Plugin } from "vite";
import theme from "./src/theme.json";

/**
 * The page's paper and ink before any script runs, from theme.json (never by hand), so
 * the first thing on screen is the "Thrums is starting." line on the app's own paper.
 */
function themeColorsInPage(): Plugin {
  const vars = (name: "light" | "dark") => {
    const c = theme.themes[name].colors;
    return `--color-paper:${c.paper};--color-ink:${c.ink};--color-ink-soft:${c.ink_soft}`;
  };
  return {
    name: "thrums-theme-colors",
    transformIndexHtml: (html) =>
      html.replace(
        "</head>",
        `<style>:root{${vars("light")}}@media (prefers-color-scheme: dark){:root{${vars("dark")}}}</style>\n  </head>`,
      ),
  };
}

// The web app (MOBILE-SPEC section 9). Preact through the automatic JSX runtime
// (tsconfig: jsxImportSource), so no plugin is needed.
export default defineConfig({
  base: "./",
  plugins: [themeColorsInPage()],
  build: { outDir: "dist", sourcemap: true },
  // The Python worker is an ES module; Pyodide itself is loaded from public/pyodide/.
  worker: { format: "es" },
  test: {
    include: ["tests/unit/**/*.test.ts", "tests/pyodide/**/*.test.ts"],
    environment: "node",
  },
});
