// MOBILE-SPEC stage M1 in a real browser: the page starts Python in a Web Worker with the
// app's own files (every other address is blocked), and opens drafts through it.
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
  await expect(page.getByRole("status")).toHaveText(/^Ready, with \d+ looms\.$/, {
    timeout: 60_000,
  });

  // Reported, not budgeted here: the budget (under 5 s) is for the reference phone.
  const readyMs = await page.getByRole("status").getAttribute("data-ready-ms");
  console.log(`Python and Thrums ready in ${String(readyMs)} ms (${test.info().project.name})`);

  const open = page.getByLabel("Open a draft");
  await open.setInputFiles(join(FIXTURES, "formats", "draft-v4.thrums"));
  await expect(page.getByTestId("opened")).toHaveText("Format fixture: 4 shafts, 6 ends, 4 picks.");
  await open.setInputFiles(join(FIXTURES, "wif", "handwritten_liftplan.wif"));
  await expect(page.getByTestId("opened")).toHaveText(/: \d+ shafts, \d+ ends, \d+ picks\.$/);
  await open.setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
  await expect(page.getByTestId("opened")).toHaveText(
    "notes.txt: Thrums opens .thrums and .wif files.",
  );

  expect(elsewhere).toEqual([]);
  expect(errors).toEqual([]);
});
