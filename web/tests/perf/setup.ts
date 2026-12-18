// Writes the large draft for the budgets (perf.config.json "largeDraft") with the
// desktop's Python, so it always matches the current file format.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

export const LARGE_DRAFT = resolve("test-results/perf/large.thrums");

export default function setup(): void {
  mkdirSync(resolve("test-results/perf"), { recursive: true });
  execFileSync(
    "uv",
    ["run", "--project", "..", "python", "tests/perf/make_draft.py", LARGE_DRAFT],
    {
      stdio: "inherit",
    },
  );
}
