// Pictures for the M2 review (MOBILE-SPEC section 11: "a visual comparison against
// desktop renders of the same fixtures, reviewed by a human"): each draft made by
// tests/e2e/make_drafts.py, drawn by the desktop (`thrums render`) and by the web app's
// canvas at the same cell size, in both themes and each drawdown style, side by side
// on one page.
//
//   node scripts/compare-desktop.mjs OUT_FOLDER     (after `npx vite build`)
//
// Not part of check-web: its result is for people to look at, not pass or fail.
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { chromium } from "@playwright/test";

const OUT = resolve(process.argv[2] ?? "test-results/compare");
const DRAFTS = join(OUT, "drafts");
const PORT = 4190;
const CELL = 24;
const THEMES = ["light", "dark"];
const MODES = ["ink", "color", "thread"];
const LABELS = { ink: "Black and white", color: "Color", thread: "Thread" };

mkdirSync(DRAFTS, { recursive: true });
execFileSync("uv", ["run", "--project", "..", "python", "tests/e2e/make_drafts.py", DRAFTS], {
  stdio: "inherit",
});
const drafts = readdirSync(DRAFTS)
  .filter((f) => f.endsWith(".thrums"))
  .sort();

const server = spawn(
  "node_modules/.bin/vite",
  ["preview", "--port", String(PORT), "--strictPort", "--host", "127.0.0.1"],
  { stdio: "ignore" },
);
for (let i = 0; i < 60; i++) {
  try {
    await fetch(`http://127.0.0.1:${String(PORT)}/`);
    break;
  } catch {
    await new Promise((r) => setTimeout(r, 500));
  }
}

const rows = [];
const browser = await chromium.launch();
try {
  for (const file of drafts) {
    const title = file.replace(/\.thrums$/, "");
    for (const theme of THEMES) {
      for (const mode of MODES) {
        const name = `${title} ${theme} ${mode}`.replaceAll(" ", "-").toLowerCase();
        const desktop = `${name}-desktop.png`;
        execFileSync(
          "uv",
          [
            "run",
            "--project",
            "..",
            "thrums",
            "render",
            join(DRAFTS, file),
            "-o",
            join(OUT, desktop),
            "--theme",
            theme,
            "--drawdown",
            mode,
            "--cell",
            String(CELL),
            "--no-header",
            "--force",
          ],
          { env: { ...process.env, QT_QPA_PLATFORM: "offscreen" } },
        );

        // The web app on a wide screen (four quadrants), at the same cell size.
        const page = await browser.newPage({ viewport: { width: 1800, height: 2000 } });
        await page.addInitScript(
          ([theme, mode]) => {
            localStorage.setItem("thrums.settings", JSON.stringify({ theme, drawdown: mode }));
          },
          [theme, mode],
        );
        await page.goto(`http://127.0.0.1:${String(PORT)}/`);
        await page.getByLabel("Choose a draft file").setInputFiles(join(DRAFTS, file));
        await page.waitForFunction(() => document.documentElement.dataset.draftPainted, null, {
          timeout: 120_000,
        });
        // A draft with colors opens in Color whatever was chosen last, so choose the style.
        await page.getByRole("button", { name: LABELS[mode], exact: true }).click();
        await page.evaluate(() => document.fonts.ready.then(() => undefined));
        await page.waitForTimeout(200);
        const web = `${name}-web.png`;
        await page.locator(".draft-canvas").screenshot({ path: join(OUT, web) });
        await page.close();
        rows.push({ title, theme, mode, desktop, web });
        console.log(`compare: ${name}`);
      }
    }
  }
} finally {
  await browser.close();
  server.kill();
}

const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Thrums M2: desktop and web side by side</title>
<meta name="claude:search" content="Weaving drafts drawn twice, by a desktop program and by its web app, shown side by side for a visual check. Each pair shows the same draft, theme and drawdown style: threading, tie-up, treadling and cloth on a grid. A before-and-after comparison sheet.">
<style>
:root { color-scheme: light dark; --bg: light-dark(#ffffff, #16130f); --ink: light-dark(#1d1a16, #efe8dc); --rule: light-dark(#d4ccc0, #4a4238); }
:root[data-theme=light] { color-scheme: light; } :root[data-theme=dark] { color-scheme: dark; }
* { box-sizing: border-box; min-width: 0; }
body { font: 16px/1.55 system-ui, sans-serif; margin: 0 auto; padding: 24px 16px; max-width: 1600px; background: var(--bg); color: var(--ink); }
h1 { font-size: 36px; line-height: 1.1; } h2 { font-size: 20px; margin: 0 0 8px; }
p { max-width: 70ch; }
section { margin: 0 0 48px; padding-top: 16px; border-top: 1px solid var(--rule); }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr)); gap: 16px; align-items: start; }
figure { margin: 0; } img { display: block; max-width: 100%; height: auto; border: 1px solid var(--rule); }
figcaption { font-weight: 600; margin: 4px 0; }
</style></head><body>
<h1>Thrums M2: desktop and web side by side</h1>
<p>Each draft drawn by the desktop (<code>thrums render --cell ${String(CELL)} --no-header</code>)
and by the web app's canvas at the same cell size, in both themes and each drawdown style.
The web picture is the whole canvas, so it has more paper around the draft.</p>
${rows
  .map(
    (
      r,
    ) => `<section><h2>${r.title}: ${r.theme === "dark" ? "evening" : "light"}, ${LABELS[r.mode]}</h2>
<div class="pair"><figure><figcaption>Desktop</figcaption><img src="${r.desktop}" alt="Desktop render"></figure>
<figure><figcaption>Web</figcaption><img src="${r.web}" alt="Web render"></figure></div></section>`,
  )
  .join("\n")}
</body></html>
`;
writeFileSync(join(OUT, "index.html"), html);
console.log(`compare: ${String(rows.length)} pairs in ${join(OUT, "index.html")}`);
