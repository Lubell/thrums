// Starting Python with Thrums inside: the same steps in the browser's worker and in the
// Node tests (tests/pyodide/bridge.test.ts), so the tests load what the app loads.
//
// Pyodide, its packages and the thrums wheel all come from the app's own files
// (public/pyodide/ and public/python/, written by scripts/prepare-python.mjs).
import type { PyProxy } from "pyodide/ffi";
import type { loadPyodide, PyodideAPI } from "pyodide";
import { BRIDGE_NAMES, type BridgeFailure, type BridgeName } from "./types";

export type LoadPyodide = typeof loadPyodide;
export type { PyodideAPI };

export interface PythonManifest {
  pyodide: string;
  packages: string[];
  wheel: string;
  wheelSha256: string;
  /** Bytes fetched on a first visit (Pyodide's files and the wheels), for progress. */
  downloadBytes?: number;
}

/** The thrums.bridge module, as Pyodide hands it to JavaScript. */
export type BridgeModule = PyProxy & Record<BridgeName, (...args: unknown[]) => unknown>;

export interface Python {
  py: PyodideAPI;
  bridge: BridgeModule;
}

export interface Started extends Python {
  /** How the interpreter started: from a saved snapshot, or set up from the start. */
  from: "snapshot" | "setup";
  /** A new snapshot to save, when one was asked for. */
  snapshot: Uint8Array | null;
}

/**
 * Starts Python, loads Thrums's packages and the thrums wheel, and imports the bridge.
 * With ``snapshot``, the interpreter is restored from it (falling back to setting it up
 * if Pyodide refuses it); with ``makeSnapshot``, a snapshot of the new interpreter is
 * made before any package is loaded (loading packages makes snapshots impossible).
 */
export async function startPython(
  load: LoadPyodide,
  indexURL: string,
  manifest: PythonManifest,
  wheel: Uint8Array | Promise<Uint8Array>,
  options: { snapshot?: Uint8Array | null; makeSnapshot?: boolean } = {},
): Promise<Started> {
  let py: PyodideAPI | null = null;
  let from: Started["from"] = "setup";
  let snapshot: Uint8Array | null = null;
  if (options.snapshot) {
    try {
      py = await load({ indexURL, fullStdLib: false, _loadSnapshot: options.snapshot });
      from = "snapshot";
    } catch (error) {
      console.warn("thrums: the saved Python snapshot could not be used:", error);
    }
  }
  if (!py) {
    py = await load({ indexURL, fullStdLib: false, _makeSnapshot: options.makeSnapshot === true });
    if (options.makeSnapshot) {
      try {
        snapshot = py.makeMemorySnapshot();
      } catch (error) {
        console.warn("thrums: no Python snapshot could be made:", error);
      }
    }
  }
  if (py.version !== manifest.pyodide) {
    throw new Error(`Pyodide ${py.version} started, but ${manifest.pyodide} was prepared`);
  }
  await py.loadPackage(manifest.packages, { messageCallback: () => {} });
  const site = py.runPython("import site; site.getsitepackages()[0]") as string;
  py.unpackArchive(await wheel, "wheel", { extractDir: site });
  const bridge = py.pyimport("thrums.bridge") as BridgeModule;
  return { py, bridge, from, snapshot };
}

/** Python None arrives as undefined; the bridge's types say null. */
function nullsFor(value: unknown): unknown {
  if (value === undefined) return null;
  if (Array.isArray(value)) return value.map(nullsFor);
  if (value && typeof value === "object" && !ArrayBuffer.isView(value)) {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, nullsFor(v)]));
  }
  return value;
}

function failure(code: BridgeFailure["error"]["code"], message: string): BridgeFailure {
  return { ok: false, error: { code, message } };
}

/**
 * Calls one bridge function with plain JavaScript arguments and gives back a plain
 * JavaScript result. Byte buffers in the result are listed in ``transfer``.
 */
export function callBridge(
  { py, bridge }: Python,
  name: string,
  args: unknown[],
): { result: unknown; transfer: ArrayBuffer[] } {
  if (!(BRIDGE_NAMES as readonly string[]).includes(name)) {
    return { result: failure("internal", `Thrums has no function ${name}.`), transfer: [] };
  }
  const pyArgs = args.map((arg) =>
    arg !== null && typeof arg === "object" ? (py.toPy(arg) as unknown) : arg,
  );
  let answer: unknown;
  try {
    answer = bridge[name as BridgeName](...pyArgs);
  } catch (error) {
    // The bridge answers every failure itself; this is Python failing underneath it.
    console.error("thrums bridge:", error);
    return {
      result: failure("internal", "Something went wrong inside Thrums. Nothing was changed."),
      transfer: [],
    };
  } finally {
    for (const arg of pyArgs) {
      if (arg !== null && typeof arg === "object" && "destroy" in arg) {
        (arg as PyProxy).destroy();
      }
    }
  }
  const proxy = answer as PyProxy;
  const plain = proxy.toJs({
    dict_converter: Object.fromEntries,
    create_pyproxies: false,
  }) as unknown;
  proxy.destroy();
  const result = nullsFor(plain);
  const transfer: ArrayBuffer[] = [];
  collectBuffers(result, transfer);
  return { result, transfer };
}

function collectBuffers(value: unknown, into: ArrayBuffer[]): void {
  if (value instanceof Uint8Array) {
    if (value.buffer instanceof ArrayBuffer && !into.includes(value.buffer)) {
      into.push(value.buffer);
    }
  } else if (Array.isArray(value)) {
    for (const item of value) collectBuffers(item, into);
  } else if (value && typeof value === "object") {
    for (const item of Object.values(value)) collectBuffers(item, into);
  }
}
