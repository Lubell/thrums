// The Python worker (MOBILE-SPEC section 4): Pyodide runs Thrums here, off the main
// thread, and holds every open draft. The app talks to it through client.ts.
/// <reference lib="webworker" />
import { NOT_READY, type FromWorker, type ToWorker } from "./protocol";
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
  const manifest = (await (await fetchOk(`${pythonURL}manifest.json`)).json()) as PythonManifest;
  const wheel = new Uint8Array(await (await fetchOk(pythonURL + manifest.wheel)).arrayBuffer());
  // Pyodide's own loader, from the same folder as its runtime (not bundled by Vite).
  const module = (await import(/* @vite-ignore */ `${indexURL}pyodide.mjs`)) as {
    loadPyodide: LoadPyodide;
  };
  const started = await startPython(module.loadPyodide, indexURL, manifest, wheel);
  send({ kind: "ready", ms: Math.round(performance.now() - began) });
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
