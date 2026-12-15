import { describe, expect, it } from "vitest";
import { THEMES, cssVariables, systemTheme } from "../../src/theme";

describe("theme", () => {
  it("has both themes from theme.json", () => {
    expect(Object.keys(THEMES).sort()).toEqual(["dark", "light"]);
  });

  it("turns colors and fonts into CSS variables", () => {
    const vars = cssVariables(THEMES.light);
    expect(vars["--color-paper"]).toBe(THEMES.light.colors.paper);
    expect(vars["--color-paper-shade"]).toBe(THEMES.light.colors.paper_shade);
    expect(vars["--font-ui"]).toBe('"IBM Plex Sans", sans-serif');
  });

  it("follows the system's dark mode", () => {
    expect(systemTheme(true)).toBe("dark");
    expect(systemTheme(false)).toBe("light");
  });
});
