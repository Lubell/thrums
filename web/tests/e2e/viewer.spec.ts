// The viewer on a phone: the part buttons say which part is in focus, and only while it is.
import { expect, test } from "@playwright/test";
import { join } from "node:path";
import { OFFLINE, addDraft, DRAFT_V4, toLibrary } from "./helpers";
import { DRAFTS } from "./setup";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

test("no part stays chosen once the view moves away from it", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "the part buttons are for phone portrait");
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  const parts = page.getByRole("group", { name: "Part of the draft" });
  const chosen = parts.locator('button[aria-pressed="true"]');
  await expect(chosen).toHaveText("Cloth");

  await parts.getByRole("button", { name: "Threading" }).click();
  await expect(chosen).toHaveText("Threading");
  await page.getByRole("button", { name: "Whole draft" }).click();
  await expect(chosen).toHaveCount(0);

  await parts.getByRole("button", { name: "Threading" }).click();
  await expect(chosen).toHaveText("Threading");
  // A drag on the draft moves away from the part too.
  const box = await page.locator(".draft-canvas").boundingBox();
  if (!box) throw new Error("no canvas");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 60, box.y + box.height / 2 + 60, { steps: 5 });
  await page.mouse.up();
  await expect(chosen).toHaveCount(0);
});

// As the desktop's sidebar rule: growing the text never squeezes out what the screen is
// for. In portrait the draft (the main view, not counting the overview strip) keeps at
// least 60% of the screen height at every text size, also with the notation label.
const MIN_DRAFT_SHARE = 0.6;
const SINKING = join(DRAFTS, "Sinking twill.thrums");

for (const textSize of ["normal", "large", "larger"]) {
  test(`the draft keeps ${String(MIN_DRAFT_SHARE * 100)}% of the screen at ${textSize} text`, async ({
    page,
  }, info) => {
    test.skip(info.project.name !== "phone", "the rule is for phone portrait");
    await page.goto("/");
    await page.evaluate((textSize) => {
      localStorage.setItem("thrums.settings", JSON.stringify({ textSize }));
    }, textSize);
    await page.reload();
    for (const file of [DRAFT_V4, SINKING]) {
      await addDraft(page, file);
      const share = await page.evaluate(() => {
        const canvas = document.querySelector(".draft-canvas");
        if (!canvas) return 0;
        return canvas.getBoundingClientRect().height / window.innerHeight;
      });
      expect(share, `share of the screen for ${file} at ${textSize} text`).toBeGreaterThanOrEqual(
        MIN_DRAFT_SHARE,
      );
      // Nothing is pushed below the bottom edge.
      const overflow = await page.evaluate(
        () => document.documentElement.scrollHeight - window.innerHeight,
      );
      expect(overflow).toBeLessThanOrEqual(0);
      await toLibrary(page);
    }
  });
}
