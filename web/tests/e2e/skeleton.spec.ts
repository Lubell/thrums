import { expect, test } from "@playwright/test";

test("the skeleton loads with the theme's colors and no errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Thrums" })).toBeVisible();
  const paper = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue("--color-paper"),
  );
  expect(paper).toBe("#F4EDE1");
  expect(errors).toEqual([]);
});

test("evening theme when the system prefers dark", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const paper = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue("--color-paper"),
  );
  expect(paper).toBe("#2A241F");
});
