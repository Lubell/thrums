// MOBILE-SPEC section 5.1: tap budgets for the core tasks of stage M2, counted on a
// phone from where the task naturally starts. Choosing a file in the phone's own file
// picker counts as one tap.
import { expect, test, type Locator, type Page } from "@playwright/test";
import { DRAFT_V4, OFFLINE, addDraft, painted, toLibrary } from "./helpers";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

const TAP_BUDGETS = {
  "add a draft and see it": 2,
  "open a draft from the library": 1,
  "see the threading on a phone": 1,
  "change the drawdown style": 1,
  "see the whole draft": 1,
  "go back to the library": 1,
  "switch to evening colors": 2,
  "delete a draft": 2,
  // The loom companion (stage M3).
  "weave a draft from the library": 1,
  "step to the next pick": 1,
  "start threading at the loom": 1,
  "weave the draft that is open": 1,
} as const;

class Taps {
  count = 0;
  constructor(private readonly page: Page) {}
  async tap(target: Locator): Promise<void> {
    this.count += 1;
    await target.tap();
  }
  /** Tapping Add a draft, then the file in the phone's picker: two taps. */
  async chooseFile(file: string): Promise<void> {
    const chooser = this.page.waitForEvent("filechooser");
    await this.tap(this.page.getByRole("button", { name: "Add a draft" }));
    this.count += 1;
    await (await chooser).setFiles(file);
  }
}

async function task(
  page: Page,
  name: keyof typeof TAP_BUDGETS,
  run: (taps: Taps) => Promise<void>,
): Promise<void> {
  const taps = new Taps(page);
  await run(taps);
  expect(taps.count, `taps to ${name}`).toBeLessThanOrEqual(TAP_BUDGETS[name]);
}

test("the core tasks fit their tap budgets", async ({ page, isMobile }) => {
  test.skip(!isMobile, "tap budgets are counted on a phone");
  await page.goto("/");
  await task(page, "add a draft and see it", async (t) => {
    await t.chooseFile(DRAFT_V4);
    await painted(page);
  });
  await toLibrary(page);
  await task(page, "open a draft from the library", async (t) => {
    await t.tap(page.locator(".entry-open").first());
    await painted(page);
  });
  await task(page, "see the threading on a phone", async (t) => {
    await t.tap(page.getByRole("button", { name: "Threading" }));
    await expect(page.getByRole("button", { name: "Threading" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
  await task(page, "change the drawdown style", async (t) => {
    await t.tap(page.getByRole("button", { name: "Color", exact: true }));
    await expect(page.getByRole("button", { name: "Color", exact: true })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
  await task(page, "see the whole draft", async (t) => {
    await t.tap(page.getByRole("button", { name: "Whole draft" }));
  });
  await task(page, "go back to the library", async (t) => {
    await t.tap(page.getByRole("button", { name: "Library" }));
    await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
  });
  await task(page, "switch to evening colors", async (t) => {
    await t.tap(page.getByRole("button", { name: "Settings" }));
    await t.tap(page.getByRole("button", { name: "Evening" }));
    await expect
      .poll(() => page.evaluate(() => document.documentElement.dataset.theme))
      .toBe("dark");
  });
  await toLibrary(page);
  await task(page, "weave a draft from the library", async (t) => {
    await t.tap(page.getByRole("button", { name: 'Weave "Format fixture" at the loom' }));
    await expect(page.getByText("Pick 1 of 4")).toBeVisible();
  });
  await task(page, "step to the next pick", async (t) => {
    await t.tap(page.getByRole("button", { name: "Next pick" }));
    await expect(page.getByText("Pick 2 of 4")).toBeVisible();
  });
  await task(page, "start threading at the loom", async (t) => {
    await t.tap(page.getByRole("button", { name: "Threading", exact: true }));
    await expect(page.getByText("End 1 of 6")).toBeVisible();
  });
  await page.getByRole("button", { name: "Draft", exact: true }).click();
  await task(page, "weave the draft that is open", async (t) => {
    await t.tap(page.getByRole("button", { name: "Weave at the loom" }));
    // Back where it was left: threading, end 1.
    await expect(page.getByText("End 1 of 6")).toBeVisible();
  });
  await page.getByRole("button", { name: "Draft", exact: true }).click();
  await toLibrary(page);
  await task(page, "delete a draft", async (t) => {
    await t.tap(page.getByRole("button", { name: 'Delete "Format fixture"' }));
    await t.tap(page.getByRole("dialog").getByRole("button", { name: "Delete" }));
    await expect(page.locator(".entry")).toHaveCount(0);
  });
  await addDraft(page, DRAFT_V4);
});
