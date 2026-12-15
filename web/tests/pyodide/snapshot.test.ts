// MOBILE-SPEC section 10, startup without Python: the interpreter is saved as a memory
// snapshot on the first start and restored on later ones (src/bridge/snapshot.ts).
// Pyodide marks snapshots as private, so this checks, with the files the app ships,
// that they still work: made before any package is loaded, restored, and then Thrums
// loading and answering exactly as after a full start.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { beforeAll, describe, expect, it } from "vitest";
import {
  callBridge,
  startPython,
  type LoadPyodide,
  type PythonManifest,
  type Started,
} from "../../src/bridge/python";

const WEB = join(import.meta.dirname, "../..");
const PYODIDE = join(WEB, "public/pyodide");
const PYTHON = join(WEB, "public/python");
const FIXTURE = join(WEB, "../tests/fixtures/formats/draft-v4.thrums");

function offlineReason(): string | null {
  const path = join(PYTHON, "offline.json");
  return existsSync(path)
    ? (JSON.parse(readFileSync(path, "utf8")) as { reason: string }).reason
    : null;
}

async function start(options: Parameters<typeof startPython>[4]): Promise<Started> {
  const manifest = JSON.parse(
    readFileSync(join(PYTHON, "manifest.json"), "utf8"),
  ) as PythonManifest;
  const wheel = new Uint8Array(readFileSync(join(PYTHON, manifest.wheel)));
  const module = (await import(pathToFileURL(join(PYODIDE, "pyodide.mjs")).href)) as {
    loadPyodide: LoadPyodide;
  };
  return startPython(module.loadPyodide, PYODIDE + "/", manifest, wheel, options);
}

/** Opens the fixture and gives back its view and the presets, as plain data. */
function answers(python: Started): unknown[] {
  const data = new Uint8Array(readFileSync(FIXTURE));
  const opened = callBridge(python, "open_bytes", [data, "draft-v4.thrums"]).result as {
    ok: boolean;
    doc_id: string;
  };
  expect(opened.ok).toBe(true);
  const view = callBridge(python, "view", [opened.doc_id, "american"]).result;
  const presets = callBridge(python, "presets", []).result;
  return [view, presets];
}

const offline = offlineReason();

describe("Python memory snapshots", () => {
  if (offline) {
    it.skip(`skipped: ${offline}`, () => {});
    return;
  }

  let first: Started;
  // From a fresh interpreter each time, so document ids match.
  let expected: unknown[];
  beforeAll(async () => {
    first = await start({ makeSnapshot: true });
    expected = answers(first);
  }, 180_000);

  it("are made on the first start, before any package is loaded", () => {
    expect(first.from).toBe("setup");
    expect(first.snapshot).toBeInstanceOf(Uint8Array);
    expect(first.snapshot?.length ?? 0).toBeGreaterThan(1_000_000);
  });

  it("restore an interpreter that runs Thrums exactly like a full start", async () => {
    const restored = await start({ snapshot: first.snapshot });
    expect(restored.from).toBe("snapshot");
    expect(answers(restored)).toEqual(expected);
  }, 180_000);

  it("fall back to a full start when a snapshot is refused", async () => {
    const broken = new Uint8Array(4096);
    const python = await start({ snapshot: broken });
    expect(python.from).toBe("setup");
    expect(answers(python)).toEqual(expected);
  }, 180_000);
});
