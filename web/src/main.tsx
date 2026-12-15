import { render } from "preact";
import { App } from "./app";
import { startBridge } from "./bridge/client";
import { THEMES, applyTheme, systemTheme } from "./theme";

const dark = window.matchMedia("(prefers-color-scheme: dark)");
const follow = () => {
  applyTheme(document.documentElement, THEMES[systemTheme(dark.matches)]);
};
follow();
dark.addEventListener("change", follow);

const root = document.getElementById("app");
// Python starts loading at once, in the background (MOBILE-SPEC section 10).
const bridge = startBridge();
if (root) render(<App bridge={bridge} />, root);
