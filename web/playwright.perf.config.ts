import { readFileSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

// Performance budgets (MOBILE-SPEC section 10) on the reference profile: an emulated
// mid-range Android phone. The profile and the budgets are in perf.config.json; the
// network is applied by tests/perf/serve.mjs, the CPU slowdown by each test.
const PORT = "4180";
const { profile } = JSON.parse(readFileSync("perf.config.json", "utf8")) as {
  profile: { viewport: { width: number; height: number }; deviceScaleFactor: number };
};

export default defineConfig({
  testDir: "tests/perf",
  testMatch: "*.perf.ts",
  forbidOnly: true,
  workers: 1,
  timeout: 180_000,
  // On GitHub Actions, failures also become annotations, which anyone can read.
  reporter: process.env.GITHUB_ACTIONS ? [["list"], ["github"]] : [["list"]],
  globalSetup: "./tests/perf/setup.ts",
  use: {
    ...devices["Pixel 7"],
    baseURL: `http://127.0.0.1:${PORT}`,
    viewport: profile.viewport,
    deviceScaleFactor: profile.deviceScaleFactor,
  },
  webServer: {
    command: `node tests/perf/serve.mjs ${PORT}`,
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: false,
    stderr: "pipe",
  },
  projects: [{ name: "reference" }],
});
