// MOBILE-SPEC section 5.1 on every screen, in both themes, at Normal and Larger text:
// touch targets at least 48 px, 16 px between buttons side by side, text contrast at
// least 4.5:1, and plain language checked with the desktop's own word list and
// readability measure (tests/user_text.py, shared, not copied).
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import {
  DRAFT_V4,
  OFFLINE,
  addDraft,
  painted,
  pythonReady,
  snapshotSaved,
  toLibrary,
} from "./helpers";
import { DRAFTS } from "./setup";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

const ROOT = join(import.meta.dirname, "..", "..", "..");
const MIN_TARGET = 48;
const MIN_GAP = 16;
const MIN_CONTRAST = 4.5;
const MAX_GRADE = 8; // as the desktop's interface rules, for messages

interface Problems {
  targets: string[];
  gaps: string[];
  contrast: string[];
  texts: string[];
  messages: string[];
}

/** Measures one screen as it is now (runs in the page). */
async function measure(page: Page): Promise<Problems> {
  return page.evaluate(
    ({ MIN_TARGET, MIN_GAP, MIN_CONTRAST }) => {
      const parse = (css: string): [number, number, number, number] => {
        const m = /rgba?\(([^)]+)\)/.exec(css);
        if (!m?.[1]) return [0, 0, 0, 0];
        const [r = 0, g = 0, b = 0, a = 1] = m[1]
          .split(/[\s,/]+/)
          .filter(Boolean)
          .map(Number);
        return [r, g, b, a];
      };
      const lum = ([r, g, b]: number[]) => {
        const c = [r ?? 0, g ?? 0, b ?? 0].map((v) => {
          const s = v / 255;
          return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * (c[0] ?? 0) + 0.7152 * (c[1] ?? 0) + 0.0722 * (c[2] ?? 0);
      };
      const over = (top: number[], under: number[]) => {
        const a = top[3] ?? 1;
        return [0, 1, 2].map((i) => (top[i] ?? 0) * a + (under[i] ?? 0) * (1 - a));
      };
      /** The color behind an element: its own and its ancestors' backgrounds. */
      const background = (el: Element | null): number[] => {
        const layers: number[][] = [];
        for (let e = el; e; e = e.parentElement) {
          const c = parse(getComputedStyle(e).backgroundColor);
          if (c[3] > 0) {
            layers.push(c);
            if (c[3] >= 1) break;
          }
        }
        let color = [255, 255, 255];
        for (const layer of layers.reverse()) color = over(layer, color);
        return color;
      };
      const visible = (el: Element) => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
      };
      const name = (el: Element) =>
        `${el.tagName.toLowerCase()} "${(el.getAttribute("aria-label") ?? el.textContent).trim().slice(0, 40)}"`;

      // Behind a modal dialog, only the dialog counts.
      const modal = document.querySelector("dialog[open]");
      const scope: ParentNode = modal ?? document;

      const targets: string[] = [];
      const controls = [...scope.querySelectorAll("button, a[href], select, input")]
        .filter((el) => !el.classList.contains("visually-hidden") && visible(el))
        .map((el) => (el.matches("input[type=checkbox]") ? (el.closest("label") ?? el) : el));
      for (const el of controls) {
        const r = el.getBoundingClientRect();
        if (r.width < MIN_TARGET - 0.5 || r.height < MIN_TARGET - 0.5) {
          targets.push(`${name(el)} is ${r.width.toFixed(0)} x ${r.height.toFixed(0)}`);
        }
      }

      // A button's label on one line (a wrapped label reads as two buttons).
      for (const el of controls.filter((c) => c.matches("button:not(.entry-open)"))) {
        const range = document.createRange();
        range.selectNodeContents(el);
        const tops = new Set([...range.getClientRects()].map((r) => Math.round(r.top)));
        if (tops.size > 1) targets.push(`${name(el)} has its label on ${String(tops.size)} lines`);
        // ...and inside the button, not cut off at its edges.
        const box = el.getBoundingClientRect();
        const text = range.getBoundingClientRect();
        if (text.width > 0 && (text.left < box.left - 0.5 || text.right > box.right + 0.5)) {
          targets.push(
            `${name(el)} has its label cut off (${text.width.toFixed(0)} px wide in ${box.width.toFixed(0)} px)`,
          );
        }
      }

      const gaps: string[] = [];
      const buttons = controls.filter((el) => el.matches("button, a[href]"));
      for (const a of buttons) {
        for (const b of buttons) {
          if (a === b) continue;
          const ra = a.getBoundingClientRect();
          const rb = b.getBoundingClientRect();
          const sameRow = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top) > 1;
          const gap = rb.left - ra.right;
          if (sameRow && gap >= 0 && gap < MIN_GAP - 0.5) {
            gaps.push(`${name(a)} and ${name(b)} are ${gap.toFixed(0)} px apart`);
          }
        }
      }

      const contrast: string[] = [];
      const texts: string[] = [];
      const messages: string[] = [];
      const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const text = node.textContent?.trim() ?? "";
        const el = node.parentElement;
        if (!text || !el || !visible(el) || el.closest(".visually-hidden, [aria-hidden=true]")) {
          continue;
        }
        if ((el as HTMLButtonElement).disabled) continue; // WCAG: disabled controls are exempt
        // Faded text (opacity on it or around it) counts as its faded color.
        let opacity = 1;
        for (let e: Element | null = el; e; e = e.parentElement) {
          opacity *= Number.parseFloat(getComputedStyle(e).opacity);
        }
        const [r, g, b, a] = parse(getComputedStyle(el).color);
        const fg = [r, g, b, a * opacity];
        const bg = background(el);
        const fgOn = over(fg, bg);
        const [l1, l2] = [lum(fgOn), lum(bg)].sort((x, y) => y - x);
        const ratio = ((l1 ?? 0) + 0.05) / ((l2 ?? 0) + 0.05);
        if (ratio < MIN_CONTRAST) contrast.push(`${ratio.toFixed(2)}:1 for "${text.slice(0, 40)}"`);
      }
      for (const el of scope.querySelectorAll("*")) {
        if (!visible(el)) continue;
        const label = el.getAttribute("aria-label");
        if (label) texts.push(label);
      }
      texts.push((scope === document ? document.body : (scope as HTMLElement)).innerText);
      for (const el of scope.querySelectorAll(
        "[role=status], [role=alert], dialog[open] p, dialog[open] h2",
      )) {
        if (visible(el)) messages.push((el as HTMLElement).innerText.replace(/\nOK$/, ""));
      }
      return { targets, gaps, contrast, texts, messages };
    },
    { MIN_TARGET, MIN_GAP, MIN_CONTRAST },
  );
}

/**
 * Jargon and readability, with the desktop's own word list and measure. Names that
 * come from the person's own files are measured as a placeholder, "{}", as the desktop
 * measures its messages.
 */
const NAMES = ["Format fixture", "draft-v4.thrums", "notes.txt"];

function plainLanguage(texts: string[], found: string[]): string[] {
  const messages = found.map((m) => NAMES.reduce((t, name) => t.replaceAll(name, "{}"), m));
  const code = `
import json, sys
sys.path.insert(0, ".")
from tests.user_text import grade_level, jargon_in
data = json.load(sys.stdin)
out = []
for text in data["texts"]:
    for word in jargon_in(text):
        out.append(f"jargon {word!r} in {text[:60]!r}")
for text in data["messages"]:
    grade = grade_level(text)
    if grade > ${String(MAX_GRADE)}:
        out.append(f"grade {grade:.1f} for {text!r}")
print(json.dumps(sorted(set(out))))
`;
  return JSON.parse(
    execFileSync(join(ROOT, ".venv", "bin", "python"), ["-c", code], {
      cwd: ROOT,
      input: JSON.stringify({ texts, messages }),
    }).toString(),
  ) as string[];
}

async function setUp(page: Page, theme: string, textSize: string): Promise<void> {
  await page.evaluate(
    ([theme, textSize]) => {
      localStorage.setItem("thrums.settings", JSON.stringify({ theme, textSize }));
    },
    [theme, textSize],
  );
  await page.reload();
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
}

/** Visits every screen and state, measuring each. */
async function everyScreen(page: Page, found: Map<string, Problems>): Promise<void> {
  const check = async (where: string) => {
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    found.set(where, await measure(page));
  };
  await check("library");
  await page.locator(".entry-open").first().click();
  await painted(page);
  await check("viewer");
  await page.getByRole("button", { name: "More" }).click();
  await check("viewer, More");
  await page.getByRole("button", { name: "Close" }).click();
  // A phone on its side: everything in one bar at the bottom.
  const size = page.viewportSize();
  await page.setViewportSize({ width: 839, height: 360 });
  await painted(page);
  await check("viewer, on its side");
  await page.getByRole("button", { name: "More" }).click();
  await check("viewer, on its side, More");
  await page.getByRole("button", { name: "Close" }).click();
  if (size) await page.setViewportSize(size);
  for (const mode of ["Color", "Thread"]) {
    await page.getByRole("button", { name: mode, exact: true }).click();
  }
  await check("viewer, thread drawdown");
  await page.getByRole("button", { name: "Black and white", exact: true }).click();
  // The loom companion (stage M3), in each of its states.
  await page.getByRole("button", { name: "Weave at the loom" }).click();
  await painted(page);
  await check("companion, weaving");
  await page.getByRole("button", { name: "More" }).click();
  await check("companion, More");
  await page.getByRole("button", { name: "Start over" }).click();
  await check("companion, start over question");
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Close" }).click();
  await page.getByRole("button", { name: "Threading", exact: true }).click();
  await page.getByRole("button", { name: "More" }).click();
  await page.getByRole("button", { name: "4 ends" }).click();
  await check("companion, threading, More");
  await page.getByRole("button", { name: "Close" }).click();
  await check("companion, threading by 4 ends");
  await page.setViewportSize({ width: 839, height: 360 });
  await check("companion, on its side");
  if (size) await page.setViewportSize(size);
  await page.getByRole("button", { name: "Weaving", exact: true }).click();
  await page.getByRole("button", { name: "Draft", exact: true }).click();
  await painted(page);
  await toLibrary(page);
  await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await check("delete question");
  await page.getByRole("button", { name: "Keep it" }).click();
  await page.getByLabel("Choose a draft file").setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("x"),
  });
  // Python may still be starting after the reload.
  await expect(page.getByRole("alert")).toBeVisible({ timeout: 60_000 });
  await check("library, a file that could not be added");
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("button", { name: "Custom" }).click();
  await check("settings, custom layout");
  await page.getByRole("button", { name: "Add a key for next" }).click();
  await check("settings, waiting for a key");
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "American" }).click();
  await toLibrary(page);
}

for (const theme of ["light", "dark"]) {
  test(`every screen meets the interface rules (${theme === "dark" ? "evening" : "light"})`, async ({
    page,
  }) => {
    test.setTimeout(120_000);
    await page.goto("/");
    await addDraft(page, DRAFT_V4);
    await toLibrary(page);
    const failures: string[] = [];
    const allTexts: string[] = [];
    const allMessages: string[] = [];
    for (const size of ["normal", "larger"]) {
      await setUp(page, theme, size);
      const found = new Map<string, Problems>();
      await everyScreen(page, found);
      for (const [where, p] of found) {
        for (const kind of ["targets", "gaps", "contrast"] as const) {
          for (const problem of p[kind]) failures.push(`${size}, ${where}: ${problem}`);
        }
        allTexts.push(...p.texts);
        allMessages.push(...p.messages);
      }
    }
    failures.push(...plainLanguage(allTexts, allMessages));
    expect(failures).toEqual([]);
  });
}

test("the first visit says what is happening, with a progress bar, then never again", async ({
  page,
}) => {
  test.setTimeout(120_000); // Python starts twice
  // Whether the notice ever showed, watched from the page's start (it may be quick here).
  await page.addInitScript(() => {
    const seen = { notice: false, progress: 0 };
    (window as unknown as { seen: typeof seen }).seen = seen;
    new MutationObserver(() => {
      const bar = document.querySelector<HTMLProgressElement>(".getting-ready progress");
      if (!bar) return;
      seen.notice = true;
      seen.progress = Math.max(seen.progress, bar.value / bar.max);
    }).observe(document, { subtree: true, childList: true, attributes: true });
  });
  const seen = () =>
    page.evaluate(
      () => (window as unknown as { seen: { notice: boolean; progress: number } }).seen,
    );
  await page.goto("/");
  const notice = page.getByRole("status").filter({ hasText: "Getting Thrums ready" });
  await expect(notice).toBeVisible();
  await expect(notice.getByRole("progressbar")).toBeVisible();
  // The notice meets the interface rules too, and its words the plain-language ones.
  const found = await measure(page);
  expect([...found.targets, ...found.gaps, ...found.contrast]).toEqual([]);
  expect(plainLanguage(found.texts, found.messages)).toEqual([]);
  await pythonReady(page);
  await expect(notice).toBeHidden();
  expect((await seen()).progress).toBeGreaterThan(0.5);
  // Later visits find Python's files cached: no notice, whether Python starts from its
  // saved snapshot or (when that cannot be read) is set up again.
  await snapshotSaved(page);
  await page.reload();
  await pythonReady(page);
  expect((await seen()).notice).toBe(false);
  // Without the snapshot Python is set up again from the cached files: still no notice.
  // Cleared from a page where Python is kept from starting, so no start is saving one.
  await page.route("**/python/manifest.json", (route) => route.abort());
  await page.reload();
  await page.evaluate(
    () =>
      new Promise((resolve, reject) => {
        const request = indexedDB.open("thrums-python", 1);
        request.onerror = reject;
        request.onsuccess = () => {
          const tx = request.result.transaction("snapshots", "readwrite");
          tx.objectStore("snapshots").clear();
          tx.oncomplete = () => {
            request.result.close();
            resolve(null);
          };
          tx.onerror = reject;
        };
      }),
  );
  await page.unroute("**/python/manifest.json");
  await page.reload();
  await pythonReady(page);
  expect(await page.evaluate(() => document.documentElement.dataset.python)).toMatch(/setup$/);
  expect((await seen()).notice).toBe(false);
});

test("the page is never blank before the app starts", async ({ page }) => {
  // The page as the browser first draws it, before any script has run.
  await page.route(/\.js$/, (route) => route.abort());
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Thrums is starting.");
  const colors = await page.evaluate(() => {
    const style = getComputedStyle(document.body);
    return [style.backgroundColor, style.color];
  });
  // The theme's paper and ink (from theme.json), not the browser's white and black.
  expect(colors[0]).not.toBe("rgba(0, 0, 0, 0)");
  expect(colors[0]).not.toBe("rgb(255, 255, 255)");
  expect(colors[1]).not.toBe("rgb(0, 0, 0)");
});

test("Text Size and the system text size both scale the interface", async ({ page }) => {
  const size = () =>
    page.evaluate(() => Number.parseFloat(getComputedStyle(document.documentElement).fontSize));
  await page.goto("/");
  await expect.poll(size).toBe(16);
  for (const [choice, px] of [
    ["Large", 20],
    ["Larger", 24],
    ["Normal", 16],
  ] as const) {
    await page.getByRole("button", { name: "Settings" }).click();
    await page.getByRole("button", { name: choice, exact: true }).click();
    await expect.poll(size).toBe(px);
    await toLibrary(page);
  }
  // The system's text size reaches the page as the browser's default size.
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Page.setFontSizes", { fontSizes: { standard: 20 } });
  await page.reload();
  await expect.poll(size).toBe(20);
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("button", { name: "Larger", exact: true }).click();
  await expect.poll(size).toBe(30);
});

test("the see-through Weave button reads clearly over the draft, in every theme, text size and drawdown", async ({
  page,
  isMobile,
}) => {
  // The rule above measures text against CSS backgrounds, which for the floating Weave
  // button would be plain paper. This measures the pixels really behind its label: a
  // screenshot with the label hidden, read in the page, against the label's color.
  test.skip(!isMobile, "Weave floats only on a phone held upright");
  test.setTimeout(180_000);
  await page.goto("/");
  await addDraft(page, join(DRAFTS, "Point twill.thrums"));
  await toLibrary(page);
  const failures: string[] = [];
  for (const theme of ["light", "dark"]) {
    for (const size of ["normal", "large", "larger"]) {
      await setUp(page, theme, size);
      await page.locator(".entry-open").first().click();
      await painted(page);
      const weave = page.locator(".weave-float").getByRole("button", { name: "Weave at the loom" });
      await expect(weave).toBeVisible();
      // Zoom in so the cloth fills the screen behind the button.
      for (let i = 0; i < 4; i++) await page.locator(".draft-canvas").press("+");
      // Paper as drawn, to tell the draft from plain paper behind the label.
      const paper = await page.evaluate(() => {
        const probe = document.createElement("div");
        probe.style.background = "var(--color-paper)";
        document.body.append(probe);
        const color = getComputedStyle(probe).backgroundColor;
        probe.remove();
        return (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "").split(/[\s,/]+/).map(Number);
      });
      let draftBehind = false;
      for (const mode of ["Black and white", "Color", "Thread"]) {
        await page.getByRole("button", { name: mode, exact: true }).click();
        await page.waitForTimeout(300); // the repaint
        const where = `${theme === "dark" ? "Evening" : "Light"}, ${size}, ${mode}`;
        // The label: its color, and where its text is.
        const { color, box } = await weave.evaluate((el) => {
          const range = document.createRange();
          range.selectNodeContents(el);
          const r = range.getBoundingClientRect();
          const color = getComputedStyle(el).color;
          (el as HTMLElement).style.color = "transparent";
          return { color, box: { x: r.x, y: r.y, width: r.width, height: r.height } };
        });
        const shot = await page.screenshot({ clip: box, scale: "css", animations: "disabled" });
        await weave.evaluate((el) => {
          (el as HTMLElement).style.color = "";
        });
        const result = await page.evaluate(
          async ({ png, color, paper }) => {
            const lum = (r: number, g: number, b: number) => {
              const c = [r, g, b].map((v) => {
                const s = v / 255;
                return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
              });
              return 0.2126 * (c[0] ?? 0) + 0.7152 * (c[1] ?? 0) + 0.0722 * (c[2] ?? 0);
            };
            const [fr = 0, fg = 0, fb = 0] = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "")
              .split(/[\s,/]+/)
              .map(Number);
            const text = lum(fr, fg, fb);
            const bytes = Uint8Array.from(atob(png), (c) => c.charCodeAt(0));
            const bitmap = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
            const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
            const context = canvas.getContext("2d");
            if (!context) throw new Error("no 2d context");
            context.drawImage(bitmap, 0, 0);
            const data = context.getImageData(0, 0, bitmap.width, bitmap.height).data;
            let worst = Infinity;
            let fromPaper = 0;
            const low = [255, 255, 255];
            const high = [0, 0, 0];
            for (let i = 0; i < data.length; i += 4) {
              const back = lum(data[i] ?? 0, data[i + 1] ?? 0, data[i + 2] ?? 0);
              for (let c = 0; c < 3; c++) {
                fromPaper = Math.max(fromPaper, Math.abs((data[i + c] ?? 0) - (paper[c] ?? 0)));
                low[c] = Math.min(low[c] ?? 255, data[i + c] ?? 0);
                high[c] = Math.max(high[c] ?? 0, data[i + c] ?? 0);
              }
              const [hi, lo] = text > back ? [text, back] : [back, text];
              worst = Math.min(worst, (hi + 0.05) / (lo + 0.05));
            }
            // How far apart the colors behind the label are, in the channel that varies most.
            const spread = Math.max(...[0, 1, 2].map((c) => (high[c] ?? 0) - (low[c] ?? 0)));
            return { worst, spread, fromPaper };
          },
          { png: shot.toString("base64"), color, paper },
        );
        // The draft must really be behind the label, or this proves nothing. Only 15% of it
        // shows through: two thread colors, or a thread and paper, differ there by a dozen
        // levels or more; paper's grain by a few. A label inside one paper-colored cell
        // reads as over plain paper, so it is enough that one drawdown shows the draft.
        if (result.spread >= 12 || result.fromPaper >= 12) draftBehind = true;
        if (result.worst < MIN_CONTRAST) {
          failures.push(`${where}: ${result.worst.toFixed(2)}:1 at worst`);
        }
        console.log(`Weave label over the draft, ${where}: ${result.worst.toFixed(2)}:1 at worst`);
      }
      if (!draftBehind) failures.push(`${theme}, ${size}: no draft behind the label`);
      // ...and its label fits, on one line, at this text size.
      const p = await measure(page);
      failures.push(...p.targets.filter((t) => t.includes("Weave")).map((t) => `${size}: ${t}`));
      await page.getByRole("button", { name: "Library" }).click();
    }
  }
  expect(failures).toEqual([]);
});
