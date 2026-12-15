// The typed way to call Thrums from the app (MOBILE-SPEC section 4). Every call goes to
// the Python worker and comes back as {ok: true, ...} or {ok: false, error}; it never
// throws for a refused or failed request.
import { NOT_READY, type FromWorker, type ToWorker } from "./protocol";
import type {
  BridgeCalls,
  BridgeName,
  BridgeResult,
  Command,
  ConventionName,
  CustomConvention,
} from "./types";

/** The part of a Worker the client uses (a fake one in the unit tests). */
export interface WorkerPort {
  postMessage(message: ToWorker): void;
  addEventListener(type: "message", listener: (event: MessageEvent<FromWorker>) => void): void;
}

export type Readiness =
  { ok: true; ms: number; from: "snapshot" | "setup" } | { ok: false; message: string };

type Result<N extends BridgeName> = BridgeResult<BridgeCalls[N]["result"]>;

export class BridgeClient {
  /** Settles when Python and Thrums are ready, or could not start. Never rejects. */
  readonly ready: Promise<Readiness>;
  private next = 1;
  private readonly waiting = new Map<number, (result: unknown) => void>();
  private failed = false;

  constructor(
    private readonly port: WorkerPort,
    urls: { indexURL: string; pythonURL: string },
  ) {
    let settle: (readiness: Readiness) => void = () => {};
    this.ready = new Promise((resolve) => (settle = resolve));
    port.addEventListener("message", (event) => {
      const message = event.data;
      if (message.kind === "ready") {
        settle({ ok: true, ms: message.ms, from: message.from });
      } else if (message.kind === "failed") {
        this.failed = true;
        settle({ ok: false, message: message.message });
        for (const resolve of this.waiting.values()) resolve(NOT_READY);
        this.waiting.clear();
      } else {
        this.waiting.get(message.id)?.(message.result);
        this.waiting.delete(message.id);
      }
    });
    port.postMessage({ kind: "start", ...urls });
  }

  /** Calls a bridge function by name; the named methods below are shorthands. */
  call<N extends BridgeName>(name: N, ...args: BridgeCalls[N]["args"]): Promise<Result<N>> {
    if (this.failed) return Promise.resolve(NOT_READY);
    const id = this.next++;
    return new Promise((resolve) => {
      this.waiting.set(id, (result) => {
        resolve(result as Result<N>);
      });
      this.port.postMessage({ kind: "call", id, name, args });
    });
  }

  openBytes(data: Uint8Array, filename: string) {
    return this.call("open_bytes", data, filename);
  }
  newDraft(presetId: string, ends: number, picks: number) {
    return this.call("new_draft", presetId, ends, picks);
  }
  close(docId: string) {
    return this.call("close", docId);
  }
  summary(docId: string) {
    return this.call("summary", docId);
  }
  view(docId: string, convention: ConventionName | CustomConvention) {
    return this.call("view", docId, convention);
  }
  validate(docId: string) {
    return this.call("validate", docId);
  }
  execute(docId: string, command: Command) {
    return this.call("execute", docId, command);
  }
  undo(docId: string) {
    return this.call("undo", docId);
  }
  redo(docId: string) {
    return this.call("redo", docId);
  }
  saveBytes(docId: string, format: "thrums" | "wif") {
    return this.call("save_bytes", docId, format);
  }
  presets() {
    return this.call("presets");
  }
  yarns() {
    return this.call("yarns");
  }
}

/** Starts the Python worker for this page, with the files the app ships. */
export function startBridge(base: string = document.baseURI): BridgeClient {
  const worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
  return new BridgeClient(worker, {
    indexURL: new URL("pyodide/", base).href,
    pythonURL: new URL("python/", base).href,
  });
}
