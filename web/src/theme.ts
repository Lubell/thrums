// Colors and fonts come only from theme.json, generated from thrums/ui/theme.py
// (MOBILE-SPEC section 5). Never write a color in web/ by hand.
import data from "./theme.json";

export type ThemeName = "light" | "dark";
export type Theme = (typeof data.themes)[ThemeName];

export const THEMES: Record<ThemeName, Theme> = data.themes;

/** CSS custom properties for a theme: --color-paper, --font-ui, and so on. */
export function cssVariables(theme: Theme): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const [name, value] of Object.entries(theme.colors)) {
    vars[`--color-${name.replaceAll("_", "-")}`] = value;
  }
  for (const [name, value] of Object.entries(theme.fonts)) {
    vars[`--font-${name}`] = `"${value}", sans-serif`;
  }
  return vars;
}

/** The theme the system asks for: Evening when it prefers dark (MOBILE-SPEC section 5). */
export function systemTheme(prefersDark: boolean): ThemeName {
  return prefersDark ? "dark" : "light";
}

export function applyTheme(root: HTMLElement, theme: Theme): void {
  for (const [name, value] of Object.entries(cssVariables(theme))) {
    root.style.setProperty(name, value);
  }
}
