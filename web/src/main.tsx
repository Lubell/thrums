import { render } from "preact";
import { App } from "./app";
import { startBridge } from "./bridge/client";
import { loadFonts } from "./fonts";
import "./styles.css";

// Python starts loading at once, in the background (MOBILE-SPEC section 10); the library
// and cached drafts do not wait for it.
const bridge = startBridge();
void loadFonts();

const root = document.getElementById("app");
if (root) {
  // The "Thrums is starting." line from index.html goes as the app comes.
  root.replaceChildren();
  render(<App bridge={bridge} />, root);
}
