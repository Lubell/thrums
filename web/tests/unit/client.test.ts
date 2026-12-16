import { describe, expect, it } from "vitest";
import { BridgeClient, type WorkerPort } from "../../src/bridge/client";
import { NOT_READY, type FromWorker, type ToWorker } from "../../src/bridge/protocol";

class FakeWorker implements WorkerPort {
  sent: ToWorker[] = [];
  private listener: ((event: MessageEvent<FromWorker>) => void) | null = null;
  postMessage(message: ToWorker): void {
    this.sent.push(message);
  }
  addEventListener(_type: "message", listener: (event: MessageEvent<FromWorker>) => void): void {
    this.listener = listener;
  }
  reply(message: FromWorker): void {
    this.listener?.({ data: message } as MessageEvent<FromWorker>);
  }
}

const URLS = { indexURL: "https://app.example/pyodide/", pythonURL: "https://app.example/python/" };

describe("BridgeClient", () => {
  it("starts the worker with the app's own files", () => {
    const worker = new FakeWorker();
    new BridgeClient(worker, URLS);
    expect(worker.sent).toEqual([{ kind: "start", ...URLS }]);
  });

  it("passes on the first visit's download until Python is ready", async () => {
    const worker = new FakeWorker();
    const client = new BridgeClient(worker, URLS);
    const seen: unknown[] = [];
    const stop = client.onDownload((d) => seen.push(d));
    expect(client.download).toBeNull();
    worker.reply({ kind: "progress", loaded: 10, total: 100 });
    worker.reply({ kind: "progress", loaded: 60, total: 100 });
    expect(client.download).toEqual({ loaded: 60, total: 100 });
    worker.reply({ kind: "ready", ms: 900, from: "setup" });
    await client.ready;
    expect(client.download).toBeNull();
    expect(seen).toEqual([{ loaded: 10, total: 100 }, { loaded: 60, total: 100 }, null]);
    stop();
    worker.reply({ kind: "progress", loaded: 1, total: 1 });
    expect(seen).toHaveLength(3);
  });

  it("matches answers to calls, in any order", async () => {
    const worker = new FakeWorker();
    const client = new BridgeClient(worker, URLS);
    const first = client.view("d1", "european");
    const second = client.undo("d1");
    expect(worker.sent.slice(1)).toEqual([
      { kind: "call", id: 1, name: "view", args: ["d1", "european"] },
      { kind: "call", id: 2, name: "undo", args: ["d1"] },
    ]);
    worker.reply({ kind: "result", id: 2, result: { ok: true, done: false } });
    worker.reply({
      kind: "result",
      id: 1,
      result: { ok: false, error: { code: "x", message: "y" } },
    });
    expect(await second).toEqual({ ok: true, done: false });
    expect(await first).toEqual({ ok: false, error: { code: "x", message: "y" } });
  });

  it("says when Python is ready, how long it took, and how it started", async () => {
    const worker = new FakeWorker();
    const client = new BridgeClient(worker, URLS);
    worker.reply({ kind: "ready", ms: 3200, from: "snapshot" });
    expect(await client.ready).toEqual({ ok: true, ms: 3200, from: "snapshot" });
  });

  it("answers every call plainly when Python cannot start", async () => {
    const worker = new FakeWorker();
    const client = new BridgeClient(worker, URLS);
    const waiting = client.presets();
    worker.reply({ kind: "failed", message: "no wasm" });
    expect(await client.ready).toEqual({ ok: false, message: "no wasm" });
    expect(await waiting).toEqual(NOT_READY);
    expect(await client.yarns()).toEqual(NOT_READY);
    expect(NOT_READY.error.message).not.toMatch(/—|Traceback/);
  });
});
