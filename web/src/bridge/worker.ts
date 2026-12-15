// The Python worker (MOBILE-SPEC section 4): Pyodide runs Thrums here, off the main
// thread, and holds every open draft. The app talks to it through client.ts.
/// <reference lib="webworker" />
import { NOT_READY, type FromWorker, type ToWorker } from "./protocol";
import { deleteSnapshots, readSnapshot, writeSnapshot } from "./snapshot";
import {
  callBridge,
  startPython,
  type LoadPyodide,
  type Python,
  type PythonManifest,
} from "./python";

declare const self: DedicatedWorkerGlobalScope;

let python: Promise<Python> | null = null;

function send(message: FromWorker, transfer: Transferable[] = []): void {
  self.postMessage(message, transfer);
}

async function fetchOk(url: string): Promise<Response> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${String(response.status)}`);
  return response;
}

async function start(indexURL: string, pythonURL: string): Promise<Python> {
  const began = performance.now();
  // Everything that can load at the same time does: Pyodide's loader, the manifest, the
  // thrums wheel and the saved snapshot.
  const loader = import(/* @vite-ignore */ `${indexURL}pyodide.mjs`) as Promise<{
    loadPyodide: LoadPyodide;
  }>;
  const manifest = (await (await fetchOk(`${pythonURL}manifest.json`)).json()) as PythonManifest;
  const wheel = fetchOk(pythonURL + manifest.wheel).then(
    async (r) => new Uint8Array(await r.arrayBuffer()),
  );
  const saved = await readSnapshot(manifest.pyodide);
  const started = await startPython((await loader).loadPyodide, indexURL, manifest, wheel, {
    snapshot: saved,
    makeSnapshot: saved === null,
  });
  send({ kind: "ready", ms: Math.round(performance.now() - began), from: started.from });
  // Saved after Python is ready, so saving never delays it.
  if (started.snapshot) void writeSnapshot(manifest.pyodide, started.snapshot);
  else if (saved && started.from !== "snapshot") void deleteSnapshots();
  return started;
}

self.addEventListener("message", (event: MessageEvent<ToWorker>) => {
  const message = event.data;
  if (message.kind === "start") {
    if (python) return;
    python = start(message.indexURL, message.pythonURL);
    python.catch((error: unknown) => {
      console.error("thrums worker:", error);
      send({ kind: "failed", message: String(error) });
    });
    return;
  }
  const { id, name, args } = message;
  if (!python) {
    send({ kind: "result", id, result: NOT_READY });
    return;
  }
  python.then(
    (ready) => {
      const { result, transfer } = callBridge(ready, name, args);
      send({ kind: "result", id, result }, transfer);
    },
    () => {
      send({ kind: "result", id, result: NOT_READY });
    },
  );
});
