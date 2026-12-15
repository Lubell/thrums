import { render } from "preact";
import { App } from "./app";
import { THEMES, applyTheme, systemTheme } from "./theme";

const dark = window.matchMedia("(prefers-color-scheme: dark)");
const follow = () => {
  applyTheme(document.documentElement, THEMES[systemTheme(dark.matches)]);
};
follow();
dark.addEventListener("change", follow);

const root = document.getElementById("app");
if (root) render(<App />, root);
