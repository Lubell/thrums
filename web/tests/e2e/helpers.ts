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
