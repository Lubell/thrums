// Where the weaver left each draft in the loom companion (MOBILE-SPEC section 6),
// remembered on this device by the draft's content hash and file name, so the same
// file reopens at the same pick and a changed file starts over.
import { START, type Position } from "./model";

const KEY = "thrums.companion";
/** Kept for this many drafts, the most recently used first. */
const KEEP = 200;

interface Saved {
  position: Position;
  /** True while the draft was left in the companion: it reopens there. */
  companion: boolean;
  used: number;
}

export function positionKey(hash: string, name: string): string {
  return `${hash}:${name}`;
}

function readAll(): Record<string, Saved> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return value && typeof value === "object" ? (value as Record<string, Saved>) : {};
  } catch {
    return {};
  }
}

function writeAll(all: Record<string, Saved>): void {
  const kept = Object.entries(all)
    .sort(([, a], [, b]) => b.used - a.used)
    .slice(0, KEEP);
  try {
    localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(kept)));
  } catch {
    // Private browsing or full storage: the position lasts until the page closes.
  }
}

function valid(saved: Saved | undefined): Saved | null {
  const p = saved?.position as Partial<Position> | undefined;
  if (!saved || !p || typeof p.pick !== "number" || typeof p.end !== "number") return null;
  return saved;
}

/** The saved position, or the start (pick 1, end 1, weaving). */
export function loadPosition(key: string): Position {
  return valid(readAll()[key])?.position ?? { ...START };
}

/** Whether the draft was left in the companion, so opening it goes back there. */
export function leftInCompanion(key: string): boolean {
  return valid(readAll()[key])?.companion === true;
}

export function savePosition(key: string, position: Position, companion = true): void {
  const all = readAll();
  all[key] = { position, companion, used: Date.now() };
  writeAll(all);
}

/** Leaving the companion for the viewer or the library: opening goes to the viewer. */
export function leaveCompanion(key: string): void {
  const all = readAll();
  const saved = valid(all[key]);
  if (!saved) return;
  all[key] = { ...saved, companion: false, used: Date.now() };
  writeAll(all);
}

export function forgetPosition(key: string): void {
  const all = readAll();
  if (!(key in all)) return;
  writeAll(Object.fromEntries(Object.entries(all).filter(([k]) => k !== key)));
}
