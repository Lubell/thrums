// MOBILE-SPEC stage M1 in a real browser: the page starts Python in a Web Worker with the
// app's own files (every other address is blocked), and opens drafts through it.
// (From M2 the drafts open in the library and viewer.)
import { existsSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

const FIXTURES = join(import.meta.dirname, "..", "..", "..", "tests", "fixtures");
const OFFLINE = join(import.meta.dirname, "..", "..", "public", "python", "offline.json");

test.skip(existsSync(OFFLINE), "skipped: no network (Pyodide's packages were not downloaded)");

test("Python starts in a worker from the app's own files and opens drafts", async ({
  page,
  baseURL,
}) => {
  const origin = new URL(baseURL ?? "http://127.0.0.1").origin;
  const elsewhere: string[] = [];
  await page.route(
    (url) => url.origin !== origin,
    (route) => {
      elsewhere.push(route.request().url());
      return route.abort();
    },
  );
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });

  await page.goto("/");
  const ready = await page.waitForFunction(
    () => document.documentElement.dataset.python ?? null,
    null,
    {
      timeout: 60_000,
    },
  );
  const python = (await ready.jsonValue()) as string;
  expect(python).toMatch(/^ready \d+ (setup|snapshot)$/);
  // Reported, not budgeted here: the budget (under 5 s) is for the reference profile.
  console.log(`Python and Thrums ${python} ms (${test.info().project.name})`);

  const add = page.getByLabel("Choose a draft file");
  await add.setInputFiles(join(FIXTURES, "formats", "draft-v4.thrums"));
  await expect(page.getByRole("heading", { name: "Format fixture" })).toBeVisible();
  await expect(page.getByText("6 ends, 4 picks, 4 shafts, 4 treadles")).toBeVisible();
  await page.getByRole("button", { name: "Library" }).click();

  await add.setInputFiles(join(FIXTURES, "wif", "handwritten_liftplan.wif"));
  await expect(page.getByText(/^\d+ ends, \d+ picks, \d+ shafts$/)).toBeVisible();
  await page.getByRole("button", { name: "Library" }).click();

  await add.setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
  await expect(page.getByRole("alert")).toHaveText(
    "Could not add notes.txt. Thrums opens .thrums and .wif files.OK",
  );
  await expect(page.locator(".entry")).toHaveCount(2);

  expect(elsewhere).toEqual([]);
  expect(errors).toEqual([]);
});
