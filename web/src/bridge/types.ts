// What thrums/bridge.py takes and gives (MOBILE-SPEC section 4). Keep in step with the
// bridge's docstrings; tests/pyodide/bridge.test.ts checks real answers against these.

export type ErrorCode =
  | "unreadable"
  | "newer_version"
  | "unknown_type"
  | "no_such_draft"
  | "no_such_loom"
  | "bad_size"
  | "bad_layout"
  | "bad_command"
  | "unknown_command"
  | "bad_format"
  | "internal"
  // From the web side, not the bridge: Python could not start.
  | "not_ready";

export interface BridgeFailure {
  ok: false;
  error: { code: ErrorCode; message: string };
}

export type BridgeResult<T> = ({ ok: true } & T) | BridgeFailure;

export type ConventionName = "american" | "european";

export interface CustomConvention {
  threading_above: boolean;
  end1_right: boolean;
  picks_top_down: boolean;
  filled_means: "rising" | "sinking";
}

export type Quadrant = "threading" | "tieup" | "treadling" | "liftplan";

export interface Summary {
  doc_id: string;
  title: string;
  loom: string;
  num_ends: number;
  num_picks: number;
  num_shafts: number;
  num_treadles: number;
  control_mode: "treadle" | "liftplan";
  shed_type: "rising" | "sinking";
  dirty: boolean;
  can_undo: boolean;
  can_redo: boolean;
  /** What a WIF file held that was not read as-is. */
  notes: string[];
}

/** A grid as one byte per cell (1 filled, 0 empty), row after row. */
export interface Grid {
  rows: number;
  cols: number;
  cells: Uint8Array;
}

export interface Violation {
  rule: string;
  severity: "hard" | "soft";
  message: string;
  quadrant: Quadrant | "drawdown" | null;
  rows: number[];
  cols: number[];
}

export interface Layout {
  name: string;
  threading_above: boolean;
  filled_means: "rising" | "sinking";
  /** True when the tie-up and liftplan show the complement of the loom's shed. */
  notation_differs: boolean;
  /** The stored 0-based shaft of each threading and tie-up row, top to bottom. */
  shaft_order: number[];
  /** The stored 0-based end of each threading and drawdown column, left to right. */
  end_order: number[];
  /** The stored 0-based pick of each drawdown and treadling row, top to bottom. */
  pick_order: number[];
}

export interface PaletteEntry {
  hex: string;
  name: string | null;
  yarn_id: string | null;
}

export interface View {
  summary: Summary;
  shape: { shafts: number; treadles: number; ends: number; picks: number };
  layout: Layout;
  threading: Grid;
  drawdown: Grid;
  tieup: Grid | null;
  treadling: Grid | null;
  liftplan: Grid | null;
  /** Palette indices, in display order. */
  warp_colors: number[];
  weft_colors: number[];
  palette: PaletteEntry[];
  loom: Record<string, unknown>;
  meta: { title: string; author: string; notes: string; created: string; modified: string };
  violations: Violation[];
  repeat: Repeat;
}

/** Shortest repeats, in threads (core/analysis.py); equal to the woven count: none. */
export interface Repeat {
  ends: number;
  picks: number;
  threading_ends: number;
  treadling_picks: number;
  woven_ends: number;
  woven_picks: number;
  repeats: boolean;
}

/** Changes, by stored 0-based indices. */
export type Command =
  | { type: "set_cell"; quadrant: Quadrant; row: number; col: number; value: boolean }
  | {
      type: "paint_cells";
      quadrant: Quadrant;
      cells: [number, number][];
      value: boolean;
      stroke?: number;
    }
  | { type: "set_threading_shaft"; end: number; shaft: number | null; stroke?: number }
  | {
      type: "set_warp_color" | "set_weft_color";
      indices: number[];
      /** One palette index for all, or one per index. */
      color: number | number[];
      stroke?: number;
    }
  /** Ends the current stroke, so the next change is its own undo step. */
  | { type: "end_stroke" };

export type Region =
  | "threading"
  | "tieup"
  | "treadling"
  | "liftplan"
  | "drawdown"
  | "warp_colors"
  | "weft_colors"
  | "palette"
  | "meta"
  | "cloth";

export interface ChangedRegion {
  regions: Region[];
  /** null: every end (or pick) in those regions. */
  ends: number[] | null;
  picks: number[] | null;
}

export interface Opened {
  doc_id: string;
  summary: Summary;
}

export interface Executed {
  applied: boolean;
  /** Why a change was refused (HARD rules); the draft is as it was. */
  refused: Violation[];
  changed_region: ChangedRegion;
  violations: Violation[];
  summary: Summary;
}

export interface Stepped {
  done: boolean;
  changed_region: ChangedRegion;
  summary: Summary;
}

export interface Saved {
  data: Uint8Array;
  extension: ".thrums" | ".wif";
  summary: Summary;
}

export interface LoomPresetInfo {
  id: string;
  name: string;
  loom: Record<string, unknown>;
  verified: boolean;
}

/** The bridge's functions and their arguments, as the worker calls them. */
export interface BridgeCalls {
  open_bytes: { args: [data: Uint8Array, filename: string]; result: Opened };
  new_draft: { args: [presetId: string, ends: number, picks: number]; result: Opened };
  close: { args: [docId: string]; result: object };
  summary: { args: [docId: string]; result: { summary: Summary } };
  view: { args: [docId: string, convention: ConventionName | CustomConvention]; result: View };
  validate: { args: [docId: string]; result: { violations: Violation[] } };
  execute: { args: [docId: string, command: Command]; result: Executed };
  undo: { args: [docId: string]; result: Stepped };
  redo: { args: [docId: string]; result: Stepped };
  save_bytes: { args: [docId: string, format: "thrums" | "wif"]; result: Saved };
  presets: { args: []; result: { presets: LoomPresetInfo[] } };
  yarns: { args: []; result: { yarns: Record<string, unknown>[] } };
}

export type BridgeName = keyof BridgeCalls;

export const BRIDGE_NAMES: readonly BridgeName[] = [
  "open_bytes",
  "new_draft",
  "close",
  "summary",
  "view",
  "validate",
  "execute",
  "undo",
  "redo",
  "save_bytes",
  "presets",
  "yarns",
];
