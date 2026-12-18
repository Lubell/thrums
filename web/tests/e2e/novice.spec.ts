// MOBILE-SPEC section 5.1: novice scenarios on the M2 screens. Pass means no data loss
// and a way back every time. (Repeated undo comes with editing, in M3.)
import { expect, test, type Page } from "@playwright/test";
import {
  DRAFT_V4,
  OFFLINE,
  addDraft,
  forgetPaint,
  painted,
  toLibrary,
  watchErrors,
} from "./helpers";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

const entries = (page: Page) => page.locator(".entry");

async function withOneDraft(page: Page): Promise<void> {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  await toLibrary(page);
  await page.getByRole("button", { name: "OK" }).click();
}

test("double taps do one thing, and nothing is lost", async ({ page }) => {
  const errors = watchErrors(page);
  await withOneDraft(page);
  // On a draft: it opens once; one step back is the library.
  await page.locator(".entry-open").first().dblclick();
  await painted(page);
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
  // On the viewer's Library button: back in the library, still in the app.
  await page.locator(".entry-open").first().click();
  await painted(page);
  await page.getByRole("button", { name: "Library" }).dblclick();
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
  // On Delete, and then on the question's Delete: deleted once, said once.
  await page.getByRole("button", { name: 'Delete "Format fixture"' }).dblclick();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).dblclick();
  await expect(entries(page)).toHaveCount(0);
  await expect(page.getByRole("status")).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("taps near the edge of Delete never delete without asking", async ({ page }) => {
  await withOneDraft(page);
  const box = await page.getByRole("button", { name: 'Delete "Format fixture"' }).boundingBox();
  if (!box) throw new Error("no Delete button");
  for (const [x, y] of [
    [box.x - 6, box.y + box.height / 2], // in the gap before it
    [box.x + 2, box.y + 2], // its corner
    [box.x + box.width / 2, box.y + box.height + 4], // just below it
  ] as const) {
    await page.mouse.click(x, y);
    const dialog = page.getByRole("dialog");
    if (await dialog.isVisible()) await dialog.getByRole("button", { name: "Keep it" }).click();
    if (await page.getByRole("button", { name: "Library" }).isVisible()) await toLibrary(page);
    await expect(entries(page)).toHaveCount(1);
  }
});

test("the back button always leads back, and loses nothing", async ({ page }) => {
  await withOneDraft(page);
  await page.locator(".entry-open").first().click();
  await painted(page);
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
  await page.goForward();
  await painted(page);
  await expect(page.getByRole("heading", { name: "Format fixture" })).toBeVisible();
  await page.goBack();
  await page.getByRole("button", { name: "Settings" }).click();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
  // Back while the question is open: nothing is deleted.
  await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.goBack();
  await page.goto("/");
  await expect(entries(page)).toHaveCount(1);
});

test("closing the tab in the middle of things loses nothing that was added", async ({
  page,
  context,
}) => {
  test.setTimeout(120_000); // Python starts twice, in a new browser profile
  await page.goto("/");
  await page.waitForFunction(() => document.documentElement.dataset.python, null, {
    timeout: 60_000,
  });
  // Closed while the draft is being added: afterwards it is either fully there or not
  // there at all, and the library works.
  await page.getByLabel("Choose a draft file").setInputFiles(DRAFT_V4);
  await page.close();
  const again = await context.newPage();
  const errors = watchErrors(again);
  await again.goto("/");
  await expect(again.getByRole("heading", { name: "Thrums" })).toBeVisible();
  const count = await entries(again).count();
  expect(count).toBeLessThanOrEqual(1);
  if (count === 1) {
    await again.locator(".entry-open").first().click();
    await painted(again);
    await toLibrary(again);
  } else {
    await addDraft(again, DRAFT_V4);
    await toLibrary(again);
  }
  // Closed with the delete question open: the draft stays.
  await again.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  await again.close();
  const third = await context.newPage();
  await third.goto("/");
  await expect(entries(third)).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("cancel at every question changes nothing", async ({ page }) => {
  await withOneDraft(page);
  // The file chooser, cancelled.
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Add a draft" }).click();
  await (await chooser).setFiles([]);
  await expect(page.getByRole("button", { name: "Add a draft" })).toBeEnabled();
  await expect(entries(page)).toHaveCount(1);
  // The delete question: Keep it, and Escape.
  for (const cancel of ["Keep it", "Escape"]) {
    await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    if (cancel === "Escape") await page.keyboard.press("Escape");
    else await page.getByRole("button", { name: cancel }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(entries(page)).toHaveCount(1);
  }
});

test("turning the phone mid-task keeps the draft and the question", async ({ page }) => {
  const size = page.viewportSize() ?? { width: 412, height: 839 };
  const turned = { width: size.height, height: size.width };
  await withOneDraft(page);
  await page.locator(".entry-open").first().click();
  await painted(page);
  await page.setViewportSize(turned);
  await expect(page.locator(".draft-canvas")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Format fixture" })).toBeVisible();
  await page.setViewportSize(size);
  await expect(page.locator(".draft-canvas")).toBeVisible();
  await forgetPaint(page);
  await toLibrary(page);
  await page.getByRole("button", { name: 'Delete "Format fixture"' }).click();
  await page.setViewportSize(turned);
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Keep it" }).click();
  await page.setViewportSize(size);
  await expect(entries(page)).toHaveCount(1);
});
