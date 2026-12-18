// The budgets of MOBILE-SPEC section 10, on the reference profile (perf.config.json).
// Each result is printed, so the numbers are reported even when they pass.
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { devices, expect, test, type Page } from "@playwright/test";
import { KEY_PACE_MS, snapshotSaved } from "../e2e/helpers";
import { LARGE_DRAFT } from "./setup";

const config = JSON.parse(readFileSync("perf.config.json", "utf8")) as {
  profile: {
    cpuSlowdown: number;
    viewport: { width: number; height: number };
    deviceScaleFactor: number;
  };
  budgets: {
    coldStartFromCacheToLibrary: number;
    pythonReady: number;
    openLargeDraftToFirstPaint: number;
    reopenWithoutPython: number;
    repaint: number;
    stepOnePick: number;
  };
};
const { budgets } = config;

function report(name: string, ms: number, budget?: number): void {
  const limit = budget === undefined ? "report only" : `budget ${String(budget)} ms`;
  const line = `${name}: ${ms.toFixed(0)} ms (${limit})`;
  console.log(`perf: ${line}`);
  // On GitHub Actions, also as a notice on the run's page.
  if (process.env.GITHUB_ACTIONS) console.log(`::notice title=perf::${line}`);
}

/** The reference CPU: Chrome's throttling, which also slows the Python worker. */
async function slowCpu(page: Page): Promise<void> {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: config.profile.cpuSlowdown });
}

/** When a performance mark was first made, in ms from the start of the page's navigation. */
async function markTime(page: Page, name: string, timeout = 60_000): Promise<number> {
  const handle = await page.waitForFunction(
    (n) => performance.getEntriesByName(n)[0]?.startTime ?? null,
    name,
    { timeout, polling: 20 },
  );
  return (await handle.jsonValue()) as number;
}

/** Tries per step for the repaint and loom step budgets (DECISIONS 2026-12-18): the best
 * counts, as in the desktop's speed tests, so one stall on a shared machine does not fail
 * a budget. A step under budget at once is not tried again: its best is under budget too. */
const TRIES = 5;

/** From a key press on the canvas to the end of the paint it causes, including waiting
 * for the frame. */
async function repaintAfterKey(page: Page, key: string): Promise<number> {
  return page.locator(".draft-canvas").evaluate(async (element, key) => {
    const before = performance.getEntriesByName("thrums:paint").length;
    const start = performance.now();
    element.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
    for (;;) {
      await new Promise(requestAnimationFrame);
      const paints = performance.getEntriesByName("thrums:paint");
      const last = paints[paints.length - 1];
      if (paints.length > before && last) return last.startTime + last.duration - start;
    }
  }, key);
}

/** The repaint for ``key``, tried again while over budget (up to TRIES), undoing it with
 * ``undo`` (not timed) between tries, so every try starts from the same view. */
async function bestRepaint(page: Page, key: string, undo: string): Promise<number> {
  let best = await repaintAfterKey(page, key);
  for (let i = 1; i < TRIES && best >= budgets.repaint; i++) {
    await repaintAfterKey(page, undo);
    best = Math.min(best, await repaintAfterKey(page, key));
  }
  return best;
}

/** Adds the large draft, waiting for Python first, and goes back to the library. */
async function addLargeDraft(page: Page): Promise<number> {
  await page.goto("/");
  await markTime(page, "thrums:python-ready", 120_000);
  await page.getByLabel("Choose a draft file").setInputFiles(LARGE_DRAFT);
  const painted = await markTime(page, "thrums:draft-painted", 60_000);
  const added = await markTime(page, "thrums:add-started");
  await page.getByRole("button", { name: "Library" }).click();
  await expect(page.locator(".entry")).toHaveCount(1);
  return painted - added;
}

test("open a 32-shaft, 1000 x 1000 draft to first paint", async ({ page }) => {
  await slowCpu(page);
  const ms = await addLargeDraft(page);
  report(
    "open the large draft (file chosen to first paint, Python ready)",
    ms,
    budgets.openLargeDraftToFirstPaint,
  );
  expect(ms).toBeLessThan(budgets.openLargeDraftToFirstPaint);
});

test("cold start from cache: library, Python, and reopening without Python", async ({
  playwright,
  baseURL,
}) => {
  // A browser profile on disk, so "from cache" means the browser's disk cache, as on a
  // phone (the test's default profile keeps only a small cache in memory, without
  // Pyodide's 10 MB WebAssembly file). From M4 a service worker keeps these files.
  const dir = mkdtempSync(join(tmpdir(), "thrums-perf-"));
  const context = await playwright.chromium.launchPersistentContext(dir, {
    ...devices["Pixel 7"],
    ...(baseURL ? { baseURL } : {}),
    viewport: config.profile.viewport,
    deviceScaleFactor: config.profile.deviceScaleFactor,
  });
  test
    .info()
    .attach("profile", { body: dir })
    .catch(() => undefined);
  const page = context.pages()[0] ?? (await context.newPage());
  // First visit, to fill the browser's cache and the library (not timed: "report only").
  const first = Date.now();
  await page.goto("/");
  await markTime(page, "thrums:python-ready", 120_000);
  report("cold start, first visit, to Python ready (no CPU slowdown)", Date.now() - first);
  await page.getByLabel("Choose a draft file").setInputFiles(LARGE_DRAFT);
  await markTime(page, "thrums:draft-painted");
  await snapshotSaved(page);

  // From the cache, on the reference profile.
  await page.goto("about:blank");
  await slowCpu(page);
  await page.goto("/");
  const library = await markTime(page, "thrums:library-shown");
  report("cold start from cache to library visible", library, budgets.coldStartFromCacheToLibrary);
  const python = await markTime(page, "thrums:python-ready", 120_000);
  // "ready <ms in the worker> <snapshot | setup>", set beside the mark.
  const how = await page
    .waitForFunction(() => document.documentElement.dataset.python ?? null)
    .then(async (handle) => (await handle.jsonValue()) as string);
  const [, inWorker = "", from = "unknown"] = how.split(" ");
  const path = from === "snapshot" ? "from the saved snapshot" : `without the snapshot: ${from}`;
  report(`Python ready (in the background, ${path})`, python, budgets.pythonReady);
  report(`Python ready, of which in the worker (${path})`, Number(inWorker));

  // Reopening, with Python kept from loading at all: the cache alone must do.
  await page.goto("about:blank");
  await page.route("**/pyodide/**", (route) => route.abort());
  await page.route("**/python/**", (route) => route.abort());
  await slowCpu(page);
  await page.goto("/");
  await markTime(page, "thrums:library-shown");
  const tapped = await page.evaluate(() => performance.now());
  await page.locator(".entry-open").first().click();
  const painted = await markTime(page, "thrums:draft-painted");
  report(
    "reopen a draft without Python (tap to first paint)",
    painted - tapped,
    budgets.reopenWithoutPython,
  );
  report("reopen a draft without Python (page load to first paint)", painted);
  await expect(page.locator(".bottom-bar")).toHaveAttribute("data-source", "cache");

  // From M3, the companion screen: a draft left at the loom reopens there, from the cache.
  await page.getByRole("button", { name: "Weave at the loom" }).click();
  // The viewer's paint mark is already there, so wait for the companion's own place,
  // which it saves once its draft is painted.
  await expect(page.getByRole("button", { name: "Next pick" })).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => localStorage.getItem("thrums.companion") ?? ""))
    .toContain('"companion":true');
  await page.goto("about:blank");
  await slowCpu(page);
  await page.goto("/");
  await markTime(page, "thrums:library-shown");
  const tappedAgain = await page.evaluate(() => performance.now());
  await page.locator(".entry-open").first().click();
  const atLoom = await markTime(page, "thrums:draft-painted");
  await expect(page.getByRole("button", { name: "Next pick" })).toBeVisible();
  report(
    "reopen a draft at the loom without Python (tap to first paint)",
    atLoom - tappedAgain,
    budgets.reopenWithoutPython,
  );

  // The budget assumes the saved memory snapshot (DECISIONS 2026-12-15): a start that
  // quietly set Python up from the beginning instead fails here, even within the budget.
  expect.soft(from, "Python started without the saved memory snapshot").toBe("snapshot");
  expect.soft(library).toBeLessThan(budgets.coldStartFromCacheToLibrary);
  expect.soft(python).toBeLessThan(budgets.pythonReady);
  expect.soft(painted - tapped).toBeLessThan(budgets.reopenWithoutPython);
  expect.soft(atLoom - tappedAgain).toBeLessThan(budgets.reopenWithoutPython);
  await context.close();
  rmSync(dir, { recursive: true, force: true });
});

test("repaint after a move, in each drawdown style", async ({ page }) => {
  await slowCpu(page);
  await addLargeDraft(page);
  await page.locator(".entry-open").first().click();
  await markTime(page, "thrums:draft-painted");
  let worst = 0;
  for (const mode of ["Black and white", "Color", "Thread"]) {
    await page.getByRole("button", { name: mode, exact: true }).click();
    for (let i = 0; i < 5; i++) {
      const [key, undo] = i % 2 ? ["ArrowLeft", "ArrowRight"] : ["ArrowRight", "ArrowLeft"];
      worst = Math.max(worst, await bestRepaint(page, key, undo));
    }
  }
  report(
    `repaint after a move (worst of 15, the best of up to ${String(TRIES)} tries each)`,
    worst,
    budgets.repaint,
  );
  expect(worst).toBeLessThan(budgets.repaint);
});

test("repaint while zooming, in each drawdown style", async ({ page }) => {
  // Zooming draws the draft at many sizes in a row, as a pinch does (the thread drawdown
  // once made new images at every size, which slowed a real phone to a crawl).
  await slowCpu(page);
  await addLargeDraft(page);
  await page.locator(".entry-open").first().click();
  await markTime(page, "thrums:draft-painted");
  let worst = 0;
  for (const mode of ["Black and white", "Color", "Thread"]) {
    await page.getByRole("button", { name: mode, exact: true }).click();
    // From the default zoom out to the smallest, then in to the largest.
    const keys = [...Array<string>(9).fill("-"), ...Array<string>(14).fill("+")];
    for (const key of keys) {
      worst = Math.max(worst, await bestRepaint(page, key, key === "-" ? "+" : "-"));
    }
  }
  report(
    `repaint while zooming (worst of 69, the best of up to ${String(TRIES)} tries each)`,
    worst,
    budgets.repaint,
  );
  expect(worst).toBeLessThan(budgets.repaint);
});

/** One step at the loom, at a weaver's pace: the paint's own work, and the time from
 * the key to the screen (which also waits for the next frame). */
async function stepAfterKey(page: Page, key: string): Promise<[number, number]> {
  // Presses closer together are taken as a pedal's bounce.
  await page.waitForTimeout(KEY_PACE_MS);
  return page.evaluate(async (key) => {
    const before = performance.getEntriesByName("thrums:paint").length;
    const start = performance.now();
    window.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
    for (;;) {
      await new Promise(requestAnimationFrame);
      const paints = performance.getEntriesByName("thrums:paint");
      const last = paints[paints.length - 1];
      if (paints.length > before && last) {
        return [last.duration, last.startTime + last.duration - start] as [number, number];
      }
    }
  }, key);
}

test("step one pick at the loom", async ({ page }) => {
  // The work of a step (MOBILE-SPEC section 10: < 16 ms, one frame): the paint that shows
  // the next pick, measured as "thrums:paint". From the key to the screen is reported too.
  await slowCpu(page);
  await addLargeDraft(page);
  await page
    .getByRole("button", { name: /^Weave / })
    .first()
    .click();
  await markTime(page, "thrums:draft-painted");
  let worstWork = 0;
  let worstToScreen = 0;
  for (const mode of ["Weaving", "Threading"]) {
    await page.getByRole("button", { name: mode, exact: true }).click();
    await page.waitForTimeout(300);
    for (let i = 0; i < 20; i++) {
      const [key, undo] = i % 5 === 4 ? ["PageUp", "PageDown"] : ["PageDown", "PageUp"];
      let [work, toScreen] = await stepAfterKey(page, key);
      for (let t = 1; t < TRIES && work >= budgets.stepOnePick; t++) {
        await stepAfterKey(page, undo);
        const [again, againToScreen] = await stepAfterKey(page, key);
        if (again < work) [work, toScreen] = [again, againToScreen];
      }
      worstWork = Math.max(worstWork, work);
      worstToScreen = Math.max(worstToScreen, toScreen);
    }
  }
  report(
    `step one pick or end at the loom (worst of 40, the best of up to ${String(TRIES)} tries each)`,
    worstWork,
    budgets.stepOnePick,
  );
  report("step one pick or end at the loom, key to screen (worst of 40)", worstToScreen);
  expect(worstWork).toBeLessThan(budgets.stepOnePick);
});
