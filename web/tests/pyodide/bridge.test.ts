// MOBILE-SPEC stage M1: the bridge contract, run in Pyodide under Node with exactly the
// files the app ships (public/pyodide/ and the thrums wheel in public/python/, written
// by scripts/prepare-python.mjs), and compared with the same contract on the desktop.
//
// - tests/bridge_contract.py runs on every draft fixture in tests/fixtures, in both
//   places, and the results must be equal: every view's grids (so the drawdowns), every
//   edit, undo and redo, the errors, the saved files' bytes.
// - Save and open, both ways: files saved on the web open on the desktop as the same
//   drafts, and files saved on the desktop open on the web as the same drafts.
import { execFileSync } from "node:child_process";
import {
  existsSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { pathToFileURL } from "node:url";
import { beforeAll, describe, expect, it } from "vitest";
import {
  callBridge,
  startPython,
  type LoadPyodide,
  type Python,
  type PythonManifest,
} from "../../src/bridge/python";

const WEB = join(import.meta.dirname, "..", "..");
const ROOT = join(WEB, "..");
const FIXTURES = join(ROOT, "tests", "fixtures");
const CONTRACT = join(ROOT, "tests", "bridge_contract.py");
const PYODIDE = join(WEB, "public", "pyodide");
const PYTHON = join(WEB, "public", "python");
const DESKTOP_PYTHON = join(ROOT, ".venv", "bin", "python");

// The part of Emscripten's file system used here (Pyodide ships it untyped).
interface FileSystem {
  mkdirTree(path: string): void;
  writeFile(path: string, data: Uint8Array): void;
  readFile(path: string): Uint8Array;
}

function offlineReason(): string | null {
  const marker = join(PYTHON, "offline.json");
  if (!existsSync(marker)) return null;
  return (JSON.parse(readFileSync(marker, "utf8")) as { reason: string }).reason;
}

function fixtureFiles(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    if (statSync(path).isDirectory()) return name === "__pycache__" ? [] : fixtureFiles(path);
    return /\.(json|thrums|wif)$/.test(name) ? [path] : [];
  });
}

function desktop(...args: string[]): string {
  return execFileSync(DESKTOP_PYTHON, [CONTRACT, ...args], {
    cwd: ROOT,
    maxBuffer: 1 << 28,
  }).toString();
}

async function start(): Promise<Python> {
  const manifest = JSON.parse(
    readFileSync(join(PYTHON, "manifest.json"), "utf8"),
  ) as PythonManifest;
  const wheel = new Uint8Array(readFileSync(join(PYTHON, manifest.wheel)));
  const module = (await import(pathToFileURL(join(PYODIDE, "pyodide.mjs")).href)) as {
    loadPyodide: LoadPyodide;
  };
  const python = await startPython(module.loadPyodide, PYODIDE + "/", manifest, wheel);
  const fs = python.py.FS as FileSystem;
  fs.mkdirTree("/contract");
  fs.writeFile("/contract/bridge_contract.py", readFileSync(CONTRACT));
  for (const path of fixtureFiles(FIXTURES)) {
    const target = join("/fixtures", relative(FIXTURES, path));
    fs.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    fs.writeFile(target, readFileSync(path));
  }
  python.py.runPython('import sys; sys.path.insert(0, "/contract"); import bridge_contract');
  return python;
}

/** Runs bridge_contract.main in Pyodide and gives back what it printed. */
function web(python: Python, ...args: string[]): string {
  // The arguments cross as a JSON string literal (paths and words only).
  const argv = JSON.stringify(JSON.stringify(args));
  return python.py.runPython(`
import contextlib, io, json
out = io.StringIO()
with contextlib.redirect_stdout(out):
    status = bridge_contract.main(json.loads(${argv}))
assert status == 0, status
out.getvalue()
`) as string;
}

const offline = offlineReason();

describe("the bridge in Pyodide", () => {
  if (offline) {
    it.skip(`skipped: ${offline}`, () => {});
    return;
  }
  if (!existsSync(join(PYTHON, "manifest.json"))) {
    it("needs the app's Python files", () => {
      throw new Error(
        "public/python/manifest.json is missing: run node scripts/prepare-python.mjs",
      );
    });
    return;
  }

  let python: Python;
  beforeAll(async () => {
    python = await start();
  }, 180_000);

  it("runs the shipped thrums wheel in Pyodide", () => {
    expect(python.py.runPython("import sys, thrums; sys.platform")).toBe("emscripten");
    const where = python.py.runPython("import thrums.bridge; thrums.bridge.__file__") as string;
    expect(where).toMatch(/site-packages\/thrums\/bridge\.py$/);
    expect(python.py.runPython("'PySide6' in sys.modules")).toBe(false);
  });

  it(
    "gives the same contract results as the desktop on every fixture",
    { timeout: 180_000 },
    () => {
      const webResult = JSON.parse(web(python, "contract", "/fixtures")) as {
        files: Record<string, { round_trip: boolean }>;
        editing: Record<string, unknown>;
      };
      const desktopResult = JSON.parse(desktop("contract", FIXTURES)) as typeof webResult;
      const names = Object.keys(webResult.files);
      expect(names.length).toBeGreaterThanOrEqual(12);
      expect(names).toContain("wif/handwritten_liftplan.wif");
      expect(Object.keys(webResult.editing).length).toBeGreaterThan(0);
      for (const name of names) {
        expect(webResult.files[name], name).toEqual(desktopResult.files[name]);
        expect(webResult.files[name]?.round_trip, name).toBe(true);
      }
      expect(webResult).toEqual(desktopResult);
    },
  );

  it("opens on the desktop what it saved, and the other way around", () => {
    const fs = python.py.FS as FileSystem;
    const fromWeb = mkdtempSync(join(tmpdir(), "thrums-web-saved-"));
    const fromDesktop = mkdtempSync(join(tmpdir(), "thrums-desktop-saved-"));
    const webNames = JSON.parse(web(python, "save", "/fixtures", "/saved")) as string[];
    const desktopNames = JSON.parse(desktop("save", FIXTURES, fromDesktop)) as string[];
    expect(webNames).toEqual(desktopNames);
    expect(webNames.length).toBe(2 * 13); // every fixture, as .thrums and as .wif

    fs.mkdirTree("/from-desktop");
    for (const name of webNames) {
      const saved = fs.readFile(`/saved/${name}`);
      writeFileSync(join(fromWeb, name), saved);
      fs.writeFile(`/from-desktop/${name}`, new Uint8Array(readFileSync(join(fromDesktop, name))));
    }
    const hashes = (side: "web" | "desktop", folder: string) =>
      JSON.parse(
        side === "web"
          ? web(python, "canonical", ...webNames.map((n) => `${folder}/${n}`))
          : desktop("canonical", ...webNames.map((n) => join(folder, n))),
      ) as string[];

    const desktopOpensWeb = hashes("desktop", fromWeb);
    const desktopOpensDesktop = hashes("desktop", fromDesktop);
    const webOpensDesktop = hashes("web", "/from-desktop");
    const webOpensWeb = hashes("web", "/saved");
    expect(desktopOpensWeb).toEqual(desktopOpensDesktop);
    expect(webOpensDesktop).toEqual(webOpensWeb);
    expect(webOpensDesktop).toEqual(desktopOpensDesktop);
  });

  it("answers in plain JavaScript, with grids as byte buffers", () => {
    const data = new Uint8Array(readFileSync(join(FIXTURES, "formats", "draft-v4.thrums")));
    const opened = callBridge(python, "open_bytes", [data, "draft-v4.thrums"]).result as {
      ok: true;
      doc_id: string;
    };
    expect(opened.ok).toBe(true);
    const { result, transfer } = callBridge(python, "view", [
      opened.doc_id,
      { threading_above: false, end1_right: true, picks_top_down: false, filled_means: "sinking" },
    ]);
    const view = result as {
      ok: true;
      drawdown: { rows: number; cols: number; cells: Uint8Array };
      liftplan: null;
      violations: { quadrant: string | null }[];
      layout: { end_order: number[] };
    };
    expect(view.ok).toBe(true);
    expect(view.drawdown.cells).toBeInstanceOf(Uint8Array);
    expect(view.drawdown.cells.length).toBe(view.drawdown.rows * view.drawdown.cols);
    expect(view.liftplan).toBeNull();
    expect(view.layout.end_order).toEqual([5, 4, 3, 2, 1, 0]);
    expect(transfer.length).toBeGreaterThanOrEqual(4);

    const refused = callBridge(python, "execute", [
      opened.doc_id,
      { type: "set_cell", quadrant: "threading", row: 0, col: 0, value: true },
    ]).result as { ok: true; applied: boolean; refused: { quadrant: string | null }[] };
    expect(refused.applied).toBe(false);
    expect(refused.refused[0]?.quadrant).toBeNull();

    expect(callBridge(python, "no_such_function", []).result).toEqual({
      ok: false,
      error: { code: "internal", message: "Thrums has no function no_such_function." },
    });
  });
});
