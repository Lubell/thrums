import { defineConfig, devices } from "@playwright/test";

// End-to-end tests against the built app (vite preview), on a phone and a laptop; the
// screen snapshots on a phone and a tablet (MOBILE-SPEC stage M2).
const PORT = "4173";
const SNAPSHOTS = /screens\.spec\.ts/;

export default defineConfig({
  testDir: "tests/e2e",
  forbidOnly: true,
  // On GitHub Actions, failures also become annotations, which anyone can read.
  reporter: process.env.GITHUB_ACTIONS ? [["list"], ["github"]] : [["list"]],
  globalSetup: "./tests/e2e/setup.ts",
  use: { baseURL: `http://127.0.0.1:${PORT}` },
  // As the desktop's snapshots (SPEC section 12, DECISIONS): at most 0.2% of the pixels
  // may differ, for text drawn a little differently on another machine.
  expect: {
    toHaveScreenshot: { animations: "disabled", caret: "hide", maxDiffPixelRatio: 0.002 },
  },
  webServer: {
    command: `npx vite preview --host 127.0.0.1 --port ${PORT} --strictPort`,
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: false,
  },
  projects: [
    { name: "phone", use: { ...devices["Pixel 7"] } },
    { name: "laptop", use: { ...devices["Desktop Chrome"] }, testIgnore: SNAPSHOTS },
    { name: "tablet", use: { ...devices["Galaxy Tab S9"] }, testMatch: SNAPSHOTS },
  ],
});
