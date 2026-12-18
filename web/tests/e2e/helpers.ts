// Shared steps for the end-to-end tests.
import { existsSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page } from "@playwright/test";

export const FIXTURES = join(import.meta.dirname, "..", "..", "..", "tests", "fixtures");
export const DRAFT_V4 = join(FIXTURES, "formats", "draft-v4.thrums");
export const LIFTPLAN_WIF = join(FIXTURES, "wif", "handwritten_liftplan.wif");
export const OFFLINE = existsSync(
  join(import.meta.dirname, "..", "..", "public", "python", "offline.json"),
);

/** Collects page errors and console errors, to check there were none. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  return errors;
}

/** Waits until the draft on screen has been painted (and fonts are in). */
export async function painted(page: Page): Promise<void> {
  await page.waitForFunction(() => document.documentElement.dataset.draftPainted, null, {
    timeout: 60_000,
  });
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
}

/** Adds a draft file from the library; it opens in the viewer. */
export async function addDraft(page: Page, file: string): Promise<void> {
  await page.getByLabel("Choose a draft file").setInputFiles(file);
  await expect(page.getByRole("button", { name: "Library" })).toBeVisible({ timeout: 60_000 });
  await painted(page);
}

/** Back to the library with the app's own button. */
export async function toLibrary(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Library" }).click();
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
}

/** Clears the first-paint marker, so the next paint can be waited for. */
export async function forgetPaint(page: Page): Promise<void> {
  await page.evaluate(() => {
    delete document.documentElement.dataset.draftPainted;
  });
}

/** Waits until Python is ready (after a first visit's download, too). */
export async function pythonReady(page: Page): Promise<void> {
  await page.waitForFunction(
    () => document.documentElement.dataset.python?.startsWith("ready") === true,
    null,
    { timeout: 60_000 },
  );
}

/**
 * The draft's size ("6 ends, 4 picks, ..."), as the viewer shows it: under the title on
 * wider screens, and in the More menu in phone portrait, which this opens.
 */
export async function draftSize(page: Page, text: string | RegExp): Promise<void> {
  const shown = page.locator(".viewer-info").getByText(text);
  if (!(await page.locator(".viewer-info").isVisible())) {
    await page.getByRole("button", { name: "More" }).click();
    await expect(page.getByRole("group", { name: "More" }).getByText(text)).toBeVisible();
    await page.getByRole("button", { name: "Close" }).click();
    return;
  }
  await expect(shown).toBeVisible();
}

/** Waits until the first start has saved its Python snapshot (src/bridge/snapshot.ts). */
export async function snapshotSaved(page: Page): Promise<void> {
  await page.waitForFunction(
    () =>
      new Promise<boolean>((resolve) => {
        const request = indexedDB.open("thrums-python", 1);
        request.onerror = () => {
          resolve(false);
        };
        request.onsuccess = () => {
          const db = request.result;
          if (!db.objectStoreNames.contains("snapshots")) {
            db.close();
            resolve(false);
            return;
          }
          const count = db.transaction("snapshots").objectStore("snapshots").count();
          count.onsuccess = () => {
            db.close();
            resolve(count.result > 0);
          };
        };
      }),
    null,
    { timeout: 60_000, polling: 500 },
  );
}

/** Longer than the companion's window for key and pedal bounces (KEY_REPEAT_MS, 250 ms). */
export const KEY_PACE_MS = 300;
const lastPress = new WeakMap<Page, number>();

/** Press a step key at a weaver's pace: at least KEY_PACE_MS after the last paced press
 * was handled, so the companion never takes it for a bounce, however slow the machine. */
export async function pacedPress(page: Page, press: () => Promise<void>): Promise<void> {
  const since = Date.now() - (lastPress.get(page) ?? 0);
  if (since < KEY_PACE_MS) await page.waitForTimeout(KEY_PACE_MS - since);
  await press();
  lastPress.set(page, Date.now());
}
