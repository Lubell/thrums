// The library of drafts on this device (MOBILE-SPEC section 7) and the cache of computed
// views (section 10): a draft opened once reopens from the cache, without Python.
import type { BridgeClient } from "./bridge/client";
import type { ConventionName, CustomConvention, View } from "./bridge/types";
import { forgetPosition, positionKey } from "./companion/position";
import * as db from "./storage/db";
import * as files from "./storage/files";

export type Convention = ConventionName | CustomConvention;

export interface DraftEntry {
  id: string;
  /** The file's name when it was imported. */
  name: string;
  /** SHA-256 of the file's bytes: the key of its cached views. */
  hash: string;
  title: string;
  loom: string;
  ends: number;
  picks: number;
  shafts: number;
  added: number;
  opened: number;
  /** A small picture of the cloth (PNG), or null. */
  thumbnail: Blob | null;
}

interface CachedView {
  key: string;
  hash: string;
  stored: number;
  view: View;
}

export type Outcome<T> = { ok: true; value: T } | { ok: false; message: string };

export function conventionKey(convention: Convention): string {
  if (typeof convention === "string") return convention;
  const c = convention;
  return `custom:${c.threading_above ? "above" : "below"}:${c.end1_right ? "right" : "left"}:${
    c.picks_top_down ? "down" : "up"
  }:${c.filled_means}`;
}

export async function contentHash(data: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data as Uint8Array<ArrayBuffer>);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function newId(): string {
  return crypto.randomUUID();
}

/** A drawdown thumbnail: the first 48 x 48 cells, in color, 2 pixels per cell. */
export async function thumbnail(view: View): Promise<Blob | null> {
  const { rows, cols, cells } = view.drawdown;
  const w = Math.min(cols, 48);
  const h = Math.min(rows, 48);
  if (w === 0 || h === 0 || typeof OffscreenCanvas === "undefined") return null;
  const scale = 2;
  const canvas = new OffscreenCanvas(w * scale, h * scale);
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  for (let r = 0; r < h; r++) {
    for (let c = 0; c < w; c++) {
      const up = cells[r * cols + c] === 1;
      const index = up ? view.warp_colors[c] : view.weft_colors[r];
      ctx.fillStyle = view.palette[index ?? 0]?.hex ?? "#000000";
      ctx.fillRect(c * scale, r * scale, scale, scale);
    }
  }
  return canvas.convertToBlob({ type: "image/png" });
}

export class Library {
  /** Drafts open in Python, by content hash (Python keeps them for later views). */
  private readonly docs = new Map<string, string>();

  constructor(private readonly bridge: BridgeClient) {}

  async list(): Promise<DraftEntry[]> {
    const entries = await db.getAll<DraftEntry>("drafts");
    return entries.sort((a, b) => b.opened - a.opened);
  }

  /** Adds a .thrums or .wif file. The same file twice is kept once. Needs Python. */
  async importFile(
    name: string,
    data: Uint8Array,
    convention: Convention,
  ): Promise<Outcome<{ entry: DraftEntry; view: View; already: boolean }>> {
    const hash = await contentHash(data);
    const existing = (await this.list()).find((e) => e.hash === hash);
    const opened = await this.pythonView(hash, data, name, convention);
    if (!opened.ok) return opened;
    const view = opened.value;
    if (existing) {
      existing.opened = Date.now();
      await db.put("drafts", existing);
      return { ok: true, value: { entry: existing, view, already: true } };
    }
    const now = Date.now();
    const entry: DraftEntry = {
      id: newId(),
      name,
      hash,
      title: view.summary.title || name.replace(/\.(thrums|wif)$/i, ""),
      loom: view.summary.loom,
      ends: view.shape.ends,
      picks: view.shape.picks,
      shafts: view.shape.shafts,
      added: now,
      opened: now,
      thumbnail: await thumbnail(view),
    };
    await files.writeFile(entry.id, data);
    await db.put("drafts", entry);
    return { ok: true, value: { entry, view, already: false } };
  }

  /** The cached view, if this draft was opened with this layout before. */
  async cachedView(entry: DraftEntry, convention: Convention): Promise<View | null> {
    const cached = await db.get<CachedView>("views", `${entry.hash}|${conventionKey(convention)}`);
    return cached?.view ?? null;
  }

  /**
   * The draft's view: from the cache when it has one (no Python), otherwise from
   * Python, which then fills the cache.
   */
  async open(
    entry: DraftEntry,
    convention: Convention,
  ): Promise<Outcome<{ view: View; fromCache: boolean }>> {
    entry.opened = Date.now();
    void db.put("drafts", entry);
    const cached = await this.cachedView(entry, convention);
    if (cached) return { ok: true, value: { view: cached, fromCache: true } };
    const data = await files.readFile(entry.id);
    if (!data) {
      return { ok: false, message: `The file for "${entry.title}" is missing from this device.` };
    }
    const opened = await this.pythonView(entry.hash, data, entry.name, convention);
    if (!opened.ok) return opened;
    return { ok: true, value: { view: opened.value, fromCache: false } };
  }

  async delete(entry: DraftEntry): Promise<void> {
    // Where the weaver was in the companion goes with the draft.
    forgetPosition(positionKey(entry.hash, entry.name));
    await db.remove("drafts", entry.id);
    await files.deleteFile(entry.id);
    const others = (await this.list()).some((e) => e.hash === entry.hash);
    if (!others) {
      await db.remove("views", IDBKeyRange.bound(`${entry.hash}|`, `${entry.hash}|￿`));
      const doc = this.docs.get(entry.hash);
      if (doc) {
        this.docs.delete(entry.hash);
        void this.bridge.close(doc);
      }
    }
  }

  private async pythonView(
    hash: string,
    data: Uint8Array,
    name: string,
    convention: Convention,
  ): Promise<Outcome<View>> {
    let doc = this.docs.get(hash);
    if (!doc) {
      const opened = await this.bridge.openBytes(data, name);
      if (!opened.ok) return { ok: false, message: opened.error.message };
      doc = opened.doc_id;
      this.docs.set(hash, doc);
    }
    const view = await this.bridge.view(doc, convention);
    if (!view.ok) return { ok: false, message: view.error.message };
    const plain: View = view;
    const cached: CachedView = {
      key: `${hash}|${conventionKey(convention)}`,
      hash,
      stored: Date.now(),
      view: plain,
    };
    await db.put("views", cached);
    return { ok: true, value: plain };
  }
}
