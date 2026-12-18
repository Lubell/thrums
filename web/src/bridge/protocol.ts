// Messages between the app and its Python worker.
import type { BridgeFailure, BridgeName } from "./types";

export type ToWorker =
  | {
      kind: "start";
      /** Folder of Pyodide's runtime and packages (public/pyodide/), absolute. */
      indexURL: string;
      /** Folder of the thrums wheel and its manifest (public/python/), absolute. */
      pythonURL: string;
    }
  | { kind: "call"; id: number; name: BridgeName; args: unknown[] };

export type FromWorker =
  /** Python and Thrums are ready; ``ms`` since the worker started loading. */
  | { kind: "ready"; ms: number; from: "snapshot" | "setup" }
  | { kind: "failed"; message: string }
  /** First visit only: bytes of Python's files fetched so far, of ``total``. */
  | { kind: "progress"; loaded: number; total: number }
  | { kind: "result"; id: number; result: unknown };

export const NOT_READY: BridgeFailure = {
  ok: false,
  error: {
    code: "not_ready",
    message: "Thrums could not start its drafting engine. Reload the page to try again.",
  },
};
