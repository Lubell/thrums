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

/**
 * On a first visit, counts the bytes of every file fetched from the app's own Python
 * folders as they arrive, and reports them (a few times a second) for the progress bar.
 * Nothing is fetched twice: the counting happens on the way through.
 */
function countDownloads(folders: string[], total: number): void {
  const fetchFirst = self.fetch.bind(self);
  let loaded = 0;
  let last = 0;
  const report = (force = false) => {
    const now = performance.now();
    if (!force && now - last < 150) return;
    last = now;
    send({ kind: "progress", loaded: Math.min(loaded, total), total });
  };
  self.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const response = await fetchFirst(input, init);
    const url = input instanceof Request ? input.url : String(input);
    if (!response.body || !folders.some((f) => url.startsWith(f))) return response;
    const counted = response.body.pipeThrough(
      new TransformStream<Uint8Array, Uint8Array>({
        transform(chunk, controller) {
          loaded += chunk.byteLength;
          report();
          controller.enqueue(chunk);
        },
        flush() {
          report(true);
        },
      }),
    );
    return new Response(counted, {
      status: response.status,
      statusText: response.statusText,
      headers: response.headers,
    });
  };
  report(true);
}

async function start(indexURL: string, pythonURL: string): Promise<Python> {
  const began = performance.now();
  // Everything that can load at the same time does: Pyodide's loader, the manifest, the
  // thrums wheel and the saved snapshot.
  const loader = import(/* @vite-ignore */ `${indexURL}pyodide.mjs`) as Promise<{
    loadPyodide: LoadPyodide;
  }>;
  const manifest = (await (await fetchOk(`${pythonURL}manifest.json`)).json()) as PythonManifest;
  const saved = await readSnapshot(manifest.pyodide);
  // No saved snapshot: the first visit (or the first since an update), when Python's
  // files are downloaded and the app shows how far along that is.
  if (saved === null && manifest.downloadBytes) {
    countDownloads([indexURL, pythonURL], manifest.downloadBytes);
  }
  const wheel = fetchOk(pythonURL + manifest.wheel).then(
    async (r) => new Uint8Array(await r.arrayBuffer()),
  );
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
