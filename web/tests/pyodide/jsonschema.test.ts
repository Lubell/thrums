// MOBILE-SPEC section 3, stage M0: jsonschema and its compiled dependency rpds-py load
// in the pinned Pyodide, and Thrums's own schema checks run there unchanged.
//
// Pyodide's packages come from its CDN the first time (then they are cached in
// node_modules), so offline this test is skipped, and its name says so.
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { loadPyodide, type PyodideAPI } from "pyodide";
import { describe, expect, it } from "vitest";

const ROOT = join(import.meta.dirname, "..", "..", "..");
const PACKAGE = join(ROOT, "thrums");
const CDN = "https://cdn.jsdelivr.net/pyodide/";
// The Qt interface and the large binary resources stay behind: the shared code only.
const LEFT_OUT = new Set(["ui", "__pycache__", "fonts", "textures", "icons", "licenses"]);

async function online(): Promise<boolean> {
  try {
    await fetch(CDN, { method: "HEAD", signal: AbortSignal.timeout(5000) });
    return true;
  } catch {
    return false;
  }
}

function sharedFiles(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    if (LEFT_OUT.has(name)) return [];
    const path = join(folder, name);
    if (statSync(path).isDirectory()) return sharedFiles(path);
    return /\.(py|json)$/.test(name) ? [path] : [];
  });
}

// The part of Emscripten's file system used here (Pyodide ships it untyped).
interface FileSystem {
  mkdirTree(path: string): void;
  writeFile(path: string, data: Uint8Array): void;
}

function copyThrums(py: PyodideAPI): void {
  const fs = py.FS as FileSystem;
  for (const path of sharedFiles(PACKAGE)) {
    const target = join("/home/pyodide", relative(ROOT, path));
    fs.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    fs.writeFile(target, readFileSync(path));
  }
}

// Loads the bundled loom presets and yarns (each checked against its schema) and
// checks a broken preset, through Thrums's own code: core/loom.py, core/yarn.py and
// core/schema.py, which is the only user of jsonschema.
const CHECKS = `
import json
from thrums.resources import BUILTIN_YARNS, LOOM_PRESETS_DIR
from thrums.core.loom import load_presets
from thrums.core.yarn import load_yarns
from thrums.core.schema import schema_errors

looms = load_presets(LOOM_PRESETS_DIR, None)
yarns = load_yarns(BUILTIN_YARNS, None)
result = json.dumps({
    "presets": len(looms.presets),
    "yarns": len(yarns.yarns),
    "warnings": looms.warnings + yarns.warnings,
    "broken": schema_errors({"format": "thrums-loom-presets"}, "loom-preset"),
})
print(result)
`;

interface Results {
  presets: number;
  yarns: number;
  warnings: string[];
  broken: string[];
}

const reachable = await online();

describe("jsonschema in Pyodide", () => {
  if (!reachable) {
    it.skip("skipped: no network (Pyodide's packages come from cdn.jsdelivr.net)", () => {});
    return;
  }

  it(
    "loads, with rpds-py, and gives the same results as the desktop",
    { timeout: 180_000 },
    async () => {
      const py = await loadPyodide();
      await py.loadPackage(["numpy", "jsonschema"]);
      copyThrums(py);
      py.runPython('import sys; sys.path.insert(0, "/home/pyodide")');
      py.runPython(CHECKS);
      const web = JSON.parse(py.runPython("result") as string) as Results;
      const desktop = JSON.parse(
        execFileSync(join(ROOT, ".venv", "bin", "python"), ["-c", CHECKS], {
          cwd: ROOT,
        }).toString(),
      ) as Results;

      expect(py.runPython("import rpds, sys; sys.platform")).toBe("emscripten");
      expect(web).toEqual(desktop);
      expect(web.presets).toBeGreaterThan(0);
      expect(web.yarns).toBeGreaterThan(0);
      expect(web.warnings).toEqual([]);
      expect(web.broken.length).toBeGreaterThan(0);
    },
  );
});
