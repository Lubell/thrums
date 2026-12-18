// MOBILE-SPEC stages M2 and M3: snapshots of every screen in the light and evening themes, on a
// phone and a tablet. They change only with `npx playwright test --update-snapshots`,
// after looking at the difference.
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import {
  OFFLINE,
  addDraft,
  forgetPaint,
  pacedPress,
  painted,
  pythonReady,
  toLibrary,
} from "./helpers";
import { DRAFTS } from "./setup";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

const draft = (title: string) => join(DRAFTS, `${title}.thrums`);

async function shot(page: Page, name: string): Promise<void> {
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  );
  await expect(page).toHaveScreenshot(`${name}.png`, { fullPage: true });
}

async function drawdown(page: Page, mode: string): Promise<void> {
  await page.getByRole("button", { name: mode, exact: true }).click();
  await expect(page.getByRole("button", { name: mode, exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
}

for (const theme of ["light", "dark"] as const) {
  const label = theme === "dark" ? "evening" : "light";

  test(`screens, ${label}`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript((theme) => {
      if (!localStorage.getItem("thrums.settings")) {
        localStorage.setItem("thrums.settings", JSON.stringify({ theme }));
      }
    }, theme);
    await page.goto("/");
    // After the first visit's download, whose progress would differ from run to run.
    await pythonReady(page);
    await shot(page, `${label}-library-empty`);

    await addDraft(page, draft("Point twill"));
    // A draft with colors noted opens in Color.
    await drawdown(page, "Black and white");
    await shot(page, `${label}-viewer-ink`);
    await drawdown(page, "Color");
    await shot(page, `${label}-viewer-color`);
    await drawdown(page, "Thread");
    await shot(page, `${label}-viewer-thread`);
    await drawdown(page, "Black and white");
    if (await page.getByRole("button", { name: "Threading" }).isVisible()) {
      await page.getByRole("button", { name: "Threading" }).click();
      await shot(page, `${label}-viewer-threading`);
    }
    await toLibrary(page);

    await addDraft(page, draft("Liftplan twill"));
    await shot(page, `${label}-viewer-liftplan`);
    await toLibrary(page);
    await addDraft(page, draft("Sinking twill"));
    await expect(page.getByText("Filled = shaft rises")).toBeVisible();
    await shot(page, `${label}-viewer-notation`);
    await forgetPaint(page);
    await toLibrary(page);
    await shot(page, `${label}-library`);

    // The loom companion (stage M3): weaving at pick 7, and threading by 4 ends.
    await page.getByRole("button", { name: 'Weave "Point twill" at the loom' }).click();
    await painted(page);
    for (let i = 0; i < 6; i++) {
      await pacedPress(page, () => page.getByRole("button", { name: "Next pick" }).press("Enter"));
    }
    await expect(page.locator(".readout")).toContainText("Pick 7 of 64");
    await shot(page, `${label}-companion-weaving`);
    await page.getByRole("button", { name: "Threading", exact: true }).click();
    await page.getByRole("button", { name: "More" }).click();
    await page.getByRole("button", { name: "4 ends" }).click();
    await shot(page, `${label}-companion-more`);
    await page.getByRole("button", { name: "Close" }).click();
    await page.getByRole("button", { name: "Next ends" }).click();
    await expect(page.locator(".readout")).toContainText("Ends 5 to 8 of 48");
    await shot(page, `${label}-companion-threading`);
    await page.getByRole("button", { name: "More" }).click();
    await page.getByRole("button", { name: "One end" }).click();
    await page.getByRole("button", { name: "Close" }).click();
    await forgetPaint(page);
    await page.getByRole("button", { name: "Draft", exact: true }).click();
    await painted(page);
    await forgetPaint(page);
    await toLibrary(page);

    await page.getByRole("button", { name: 'Delete "Point twill"' }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await shot(page, `${label}-delete-question`);
    await page.getByRole("button", { name: "Keep it" }).click();

    await page.getByRole("button", { name: "Settings" }).click();
    await page.getByRole("button", { name: "Custom" }).click();
    await shot(page, `${label}-settings`);
    // Larger text: the interface and the numbers beside the grids grow.
    await page.getByRole("button", { name: "Larger" }).click();
    await toLibrary(page);
    await page.locator(".entry-open").filter({ hasText: "Point twill" }).click();
    await painted(page);
    if (await page.getByRole("button", { name: "Threading" }).isVisible()) {
      await page.getByRole("button", { name: "Threading" }).click();
    }
    await shot(page, `${label}-viewer-larger-text`);
    await forgetPaint(page);
    await toLibrary(page);
    await page.getByRole("button", { name: "Settings" }).click();
    await page.getByRole("button", { name: "Normal" }).click();
    await page.getByRole("button", { name: "American" }).click();
    await toLibrary(page);
    await page.locator(".entry-open").first().click();
    await painted(page);
  });
}
