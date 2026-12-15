// Writes the drafts for the screen snapshots (make_drafts.py) with the desktop's Python.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

export const DRAFTS = resolve("test-results/drafts");

export default function setup(): void {
  mkdirSync(DRAFTS, { recursive: true });
  // The desktop's Python as installed (as the other tests use it), without syncing.
  execFileSync(resolve("..", ".venv", "bin", "python"), ["tests/e2e/make_drafts.py", DRAFTS], {
    stdio: "inherit",
  });
}
