// The loom companion's arithmetic (MOBILE-SPEC section 6): what to do at the current pick
// or end, where it is in the repeat, and stepping with wraparound. Works on a cached
// View alone, so the companion never waits for Python. Numbers shown to people are
// 1-based ("Pick 1", "Shaft 4"); stored indices are 0-based.
import type { Grid, View } from "../bridge/types";

export type CompanionMode = "weaving" | "threading";

/** Where the weaver is: a pick when weaving, an end when threading. */
export interface Position {
  mode: CompanionMode;
  /** 1-based pick number. */
  pick: number;
  /** 1-based end number. */
  end: number;
}

export const START: Position = { mode: "weaving", pick: 1, end: 1 };

function filledColumns(grid: Grid, row: number): number[] {
  const out: number[] = [];
  for (let c = 0; c < grid.cols; c++) if (grid.cells[row * grid.cols + c] === 1) out.push(c);
  return out;
}

/** Shafts the loom moves for a pick, as the loom's shed selects them (1-based). */
function selected(displayed: number[], all: number, differs: boolean): number[] {
  if (!differs) return displayed.map((c) => c + 1);
  const shown = new Set(displayed);
  const out: number[] = [];
  for (let c = 0; c < all; c++) if (!shown.has(c)) out.push(c + 1);
  return out;
}

export interface PickInfo {
  /** 1-based pick number. */
  pick: number;
  picks: number;
  /** The row the pick is shown in (drawdown, treadling, liftplan). */
  row: number;
  /** Treadles to press (1-based), for a treadle loom; empty for a liftplan loom. */
  treadles: number[];
  /** Shafts the loom moves at this pick (1-based), from the liftplan or the tie-up. */
  shafts: number[];
  /** "rise" on a rising-shed loom (jack), "sink" on a sinking-shed loom. */
  motion: "rise" | "sink";
  /** Palette index of the weft. */
  weft: number;
  repeat: RepeatPlace | null;
}

export interface EndInfo {
  /** 1-based end number. */
  end: number;
  ends: number;
  /** The column the end is shown in (threading, drawdown). */
  col: number;
  /** The shaft it is threaded on (1-based), or null for an empty end. */
  shaft: number | null;
  /** Palette index of the warp. */
  warp: number;
  repeat: RepeatPlace | null;
}

/** "Pick 7 of 24 in the repeat, repeat 3": both 1-based. */
export interface RepeatPlace {
  at: number;
  of: number;
  repeat: number;
}

export function repeatPlace(n: number, length: number, total: number): RepeatPlace | null {
  if (length <= 0 || length >= total) return null;
  return { at: ((n - 1) % length) + 1, of: length, repeat: Math.floor((n - 1) / length) + 1 };
}

/** True when this pick (or end) is the last of its repeat, or the last of the draft. */
export function endsRepeat(n: number, length: number, total: number): boolean {
  if (n === total) return true;
  return length > 0 && length < total && n % length === 0;
}

export function pickInfo(view: View, pick: number): PickInfo {
  const picks = view.shape.picks;
  const row = view.layout.pick_order.indexOf(pick - 1);
  const differs = view.layout.notation_differs;
  const motion = view.summary.shed_type === "rising" ? "rise" : "sink";
  let treadles: number[] = [];
  let shafts: number[] = [];
  if (view.liftplan) {
    shafts = selected(filledColumns(view.liftplan, row), view.shape.shafts, differs);
  } else if (view.treadling && view.tieup) {
    treadles = filledColumns(view.treadling, row).map((c) => c + 1);
    const tieup = view.tieup;
    const set = new Set<number>();
    for (const treadle of treadles) {
      // Tie-up rows are shafts in display order; columns are treadles from 1.
      for (let r = 0; r < tieup.rows; r++) {
        const filled = tieup.cells[r * tieup.cols + treadle - 1] === 1;
        const shaft = view.layout.shaft_order[r];
        if (shaft !== undefined && filled !== differs) set.add(shaft + 1);
      }
    }
    shafts = [...set].sort((a, b) => a - b);
  }
  return {
    pick,
    picks,
    row,
    treadles,
    shafts,
    motion,
    weft: view.weft_colors[row] ?? 0,
    repeat: repeatPlace(pick, view.repeat.picks, picks),
  };
}

export function endInfo(view: View, end: number): EndInfo {
  const ends = view.shape.ends;
  const col = view.layout.end_order.indexOf(end - 1);
  const t = view.threading;
  let shaft: number | null = null;
  for (let r = 0; r < t.rows; r++) {
    if (t.cells[r * t.cols + col] === 1) {
      shaft = (view.layout.shaft_order[r] ?? 0) + 1;
      break;
    }
  }
  return {
    end,
    ends,
    col,
    shaft,
    warp: view.warp_colors[col] ?? 0,
    repeat: repeatPlace(end, view.repeat.ends, ends),
  };
}

/** One step forward or back, by `by` threads, going round from the last to the first. */
export function step(n: number, total: number, by: number): number {
  if (total <= 0) return 1;
  return ((((n - 1 + by) % total) + total) % total) + 1;
}

/** Steps the position: picks one at a time, ends by the chosen group. */
export function move(view: View, at: Position, direction: 1 | -1, group = 1): Position {
  if (at.mode === "weaving") {
    return { ...at, pick: step(at.pick, view.shape.picks, direction) };
  }
  return { ...at, end: groupStep(at.end, view.shape.ends, direction, group) };
}

/**
 * Ends stepped by a group of 4 or 8 land on the start of each group (1, 5, 9 ...), so
 * a position from single steps lines up again; the last group may be shorter.
 */
export function groupStep(end: number, ends: number, direction: 1 | -1, group: number): number {
  if (group <= 1) return step(end, ends, direction);
  const start = Math.floor((end - 1) / group) * group + 1;
  if (direction === 1) {
    const next = start + group;
    return next > ends ? 1 : next;
  }
  if (start !== end) return start;
  const previous = start - group;
  return previous < 1 ? Math.floor((ends - 1) / group) * group + 1 : previous;
}

/** The ends of the group that starts at `end` (1-based), at most `group` of them. */
export function groupEnds(end: number, ends: number, group: number): number[] {
  const out: number[] = [];
  for (let e = end; e < end + Math.max(1, group) && e <= ends; e++) out.push(e);
  return out;
}

/** A position that fits this draft (a draft can be shorter than a saved position). */
export function clampPosition(view: View, at: Position): Position {
  const fit = (n: number, total: number) => (Number.isInteger(n) && n >= 1 && n <= total ? n : 1);
  return {
    mode: at.mode === "threading" ? "threading" : "weaving",
    pick: fit(at.pick, view.shape.picks),
    end: fit(at.end, view.shape.ends),
  };
}

/** "1, 3 and 4" */
export function listOf(numbers: number[]): string {
  if (numbers.length <= 1) return numbers.map(String).join("");
  return `${numbers.slice(0, -1).join(", ")} and ${String(numbers[numbers.length - 1])}`;
}
