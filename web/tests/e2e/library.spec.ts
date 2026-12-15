// MOBILE-SPEC section 7 and stage M2: the library keeps drafts on the device, with a
// picture, title, loom and the date last opened; drafts reopen without Python.
import { expect, test } from "@playwright/test";
import {
  DRAFT_V4,
  LIFTPLAN_WIF,
  OFFLINE,
  addDraft,
  painted,
  toLibrary,
  watchErrors,
} from "./helpers";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

test("adding drafts lists them, newest opened first, with a picture and the loom", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto("/");
  await expect(page.getByText(/^No drafts yet\./)).toBeVisible();

  await addDraft(page, DRAFT_V4);
  await expect(page.getByRole("heading", { name: "Format fixture" })).toBeVisible();
  await toLibrary(page);
  // The result stays until it is dismissed (results are never only transient).
  await expect(
    page.getByRole("status").filter({ hasText: 'Added "Format fixture"' }),
  ).toBeVisible();

  await addDraft(page, LIFTPLAN_WIF);
  await toLibrary(page);
  const entries = page.locator(".entry");
  await expect(entries).toHaveCount(2);
  await expect(entries.nth(0)).toContainText("handwritten_liftplan");
  await expect(entries.nth(1)).toContainText("Format fixture");
  await expect(entries.nth(1)).toContainText("Generic 4-shaft jack");
  await expect(entries.nth(1)).toContainText("6 ends, 4 picks. Opened today");
  for (const image of await page.locator(".entry-open img").all()) {
    expect(await image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  }

  // Opening one moves it to the top.
  await entries.nth(1).locator(".entry-open").click();
  await painted(page);
  await toLibrary(page);
  await expect(entries.nth(0)).toContainText("Format fixture");
  expect(errors).toEqual([]);
});

test("the same file added twice is kept once", async ({ page }) => {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  await toLibrary(page);
  await addDraft(page, DRAFT_V4);
  await toLibrary(page);
  await expect(
    page.getByRole("status").filter({ hasText: "already in the library" }),
  ).toBeVisible();
  await expect(page.locator(".entry")).toHaveCount(1);
});

test("the library and its drafts are still there after a reload", async ({ page }) => {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  await page.reload();
  // The viewer comes back to the same draft.
  await expect(page.getByRole("heading", { name: "Format fixture" })).toBeVisible();
  await painted(page);
  await toLibrary(page);
  await expect(page.locator(".entry")).toHaveCount(1);
});

test("a draft opened before reopens with Python kept from loading", async ({ page }) => {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  await toLibrary(page);

  await page.route("**/pyodide/**", (route) => route.abort());
  await page.route("**/python/**", (route) => route.abort());
  await page.reload();
  await page.locator(".entry-open").first().click();
  await painted(page);
  await expect(page.locator(".bottom-bar")).toHaveAttribute("data-source", "cache");
  await expect(page.getByText("6 ends, 4 picks, 4 shafts, 4 treadles")).toBeVisible();
});

test("deleting asks first; keeping it changes nothing; deleting says so", async ({ page }) => {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  await toLibrary(page);
  await page.getByRole("button", { name: "OK" }).click();

  await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText('Delete "Format fixture"?');
  await dialog.getByRole("button", { name: "Keep it" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.locator(".entry")).toHaveCount(1);

  await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.locator(".entry")).toHaveCount(1);

  await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(page.locator(".entry")).toHaveCount(0);
  await expect(
    page.getByRole("status").filter({ hasText: 'Deleted "Format fixture" from this device.' }),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByText(/^No drafts yet\./)).toBeVisible();

  // Nothing of it is left on the device: no cached views, no file.
  const left = await page.evaluate(async () => {
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open("thrums");
      request.onsuccess = () => {
        resolve(request.result);
      };
      request.onerror = () => {
        reject(new Error("no database"));
      };
    });
    const count = (store: string) =>
      new Promise<number>((resolve) => {
        const request = db.transaction(store).objectStore(store).count();
        request.onsuccess = () => {
          resolve(request.result);
        };
      });
    const views = await count("views");
    const idbFiles = await count("files");
    db.close();
    let opfsFiles = 0;
    try {
      const dir = await (await navigator.storage.getDirectory()).getDirectoryHandle("drafts");
      for await (const name of (dir as unknown as { keys(): AsyncIterable<string> }).keys()) {
        if (name !== ".probe") opfsFiles += 1;
      }
    } catch {
      // No folder: nothing in it.
    }
    return { views, files: idbFiles + opfsFiles };
  });
  expect(left).toEqual({ views: 0, files: 0 });
});
