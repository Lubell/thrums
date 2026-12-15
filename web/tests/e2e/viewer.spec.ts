// The viewer on a phone: the part buttons say which part is in focus, and only while it is.
import { expect, test } from "@playwright/test";
import { OFFLINE, addDraft, DRAFT_V4 } from "./helpers";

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
