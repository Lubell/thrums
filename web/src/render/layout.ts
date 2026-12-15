// Where each part of a draft goes, in cell units: a port of thrums/ui/layout.py, so a
// tap maps back to the cell drawn there and the page looks like the desktop's.
//
// The grids from the bridge (``view``) are already in display order, so blocks need no
// flips; ``reversed`` only says that numbering runs from the far side (end 1 at the
// right, say), for numbers and for the stronger rule every 4 threads counted from 1.

export const MARGIN = 1.0;
export const GUTTER = 1.0;
export const COLOR_GAP = 0.5;
export const LABEL_SHAFTS = 2.0;
export const LABEL_ENDS = 1.25;
export const LABEL_PICKS = 2.5;

export type Area =
  | "threading"
  | "tieup"
  | "treadling"
  | "liftplan"
  | "drawdown"
  | "warp_colors"
  | "weft_colors"
  | "shaft_numbers"
  | "end_numbers"
  | "right_numbers"
  | "pick_numbers";

export interface Block {
  area: Area;
  x: number;
  y: number;
  cols: number;
  rows: number;
  /** Data index of each displayed column and row (one-dimensional bands use one). */
  colIndex: (c: number) => number;
  rowIndex: (r: number) => number;
  /** Numbering runs right to left, or bottom to top. */
  colsReversed: boolean;
  rowsReversed: boolean;
}

export interface Layout {
  blocks: Partial<Record<Area, Block>>;
  width: number;
  height: number;
}

export interface LayoutInput {
  shafts: number;
  /** Treadles in use (0 for a liftplan draft). */
  treadles: number;
  ends: number;
  picks: number;
  liftplan: boolean;
  threadingAbove: boolean;
  shaftOrder: number[];
  endOrder: number[];
  pickOrder: number[];
}

function reversed(order: number[]): boolean {
  return order.length > 1 && (order[0] ?? 0) > (order.at(-1) ?? 0);
}

const identity = (i: number) => i;

/** Displayed boundary ``i`` (0..count) as threads counted from thread 1. */
export function boundaryCount(i: number, count: number, isReversed: boolean): number {
  return isReversed ? count - i : i;
}

export function computeLayout(input: LayoutInput, numbers = true, colors = true): Layout {
  const { ends, picks, shafts } = input;
  const rightCols = input.liftplan ? shafts : input.treadles;
  const shaftAt = (r: number) => input.shaftOrder[r] ?? r;
  const endAt = (c: number) => input.endOrder[c] ?? c;
  const pickAt = (r: number) => input.pickOrder[r] ?? r;
  const shaftsRev = reversed(input.shaftOrder);
  const endsRev = reversed(input.endOrder);
  const picksRev = reversed(input.pickOrder);

  const xMain = MARGIN + (numbers ? LABEL_SHAFTS : 0);
  const xRight = xMain + ends + GUTTER;
  const xWeft = xRight + rightCols + COLOR_GAP;
  const xPicknum = xWeft + (colors ? 1 + COLOR_GAP : 0);
  const width = xPicknum + (numbers ? LABEL_PICKS : 0) + (numbers ? 0 : MARGIN);

  const topExtra = (colors || numbers ? 1 + COLOR_GAP : 0) + (numbers ? LABEL_ENDS : 0);
  let yEndNumbers: number, yWarp: number, yThread: number, yDraw: number, height: number;
  if (input.threadingAbove) {
    yEndNumbers = MARGIN;
    yWarp = yEndNumbers + (numbers ? LABEL_ENDS : 0);
    yThread = MARGIN + topExtra;
    yDraw = yThread + shafts + GUTTER;
    height = yDraw + picks + MARGIN;
  } else {
    yDraw = MARGIN;
    yThread = yDraw + picks + GUTTER;
    yWarp = yThread + shafts + COLOR_GAP;
    yEndNumbers = yWarp + 1;
    height = yThread + shafts + topExtra + MARGIN;
  }

  const block = (
    area: Area,
    x: number,
    y: number,
    cols: number,
    rows: number,
    colIndex: (c: number) => number,
    rowIndex: (r: number) => number,
    colsReversed: boolean,
    rowsReversed: boolean,
  ): Block => ({ area, x, y, cols, rows, colIndex, rowIndex, colsReversed, rowsReversed });

  const blocks: Partial<Record<Area, Block>> = {
    threading: block("threading", xMain, yThread, ends, shafts, endAt, shaftAt, endsRev, shaftsRev),
    drawdown: block("drawdown", xMain, yDraw, ends, picks, endAt, pickAt, endsRev, picksRev),
  };
  if (input.liftplan) {
    blocks.liftplan = block(
      "liftplan",
      xRight,
      yDraw,
      rightCols,
      picks,
      identity,
      pickAt,
      false,
      picksRev,
    );
  } else {
    blocks.tieup = block(
      "tieup",
      xRight,
      yThread,
      rightCols,
      shafts,
      identity,
      shaftAt,
      false,
      shaftsRev,
    );
    blocks.treadling = block(
      "treadling",
      xRight,
      yDraw,
      rightCols,
      picks,
      identity,
      pickAt,
      false,
      picksRev,
    );
  }
  if (colors) {
    blocks.warp_colors = block(
      "warp_colors",
      xMain,
      yWarp,
      ends,
      1,
      endAt,
      identity,
      endsRev,
      false,
    );
    blocks.weft_colors = block(
      "weft_colors",
      xWeft,
      yDraw,
      1,
      picks,
      identity,
      pickAt,
      false,
      picksRev,
    );
  }
  if (numbers) {
    blocks.shaft_numbers = block(
      "shaft_numbers",
      MARGIN,
      yThread,
      1,
      shafts,
      identity,
      shaftAt,
      false,
      shaftsRev,
    );
    blocks.end_numbers = block(
      "end_numbers",
      xMain,
      yEndNumbers,
      ends,
      1,
      endAt,
      identity,
      endsRev,
      false,
    );
    blocks.right_numbers = block(
      "right_numbers",
      xRight,
      yWarp,
      rightCols,
      1,
      identity,
      identity,
      false,
      false,
    );
    blocks.pick_numbers = block(
      "pick_numbers",
      xPicknum,
      yDraw,
      1,
      picks,
      identity,
      pickAt,
      false,
      picksRev,
    );
  }
  return { blocks, width, height };
}

/** The block and displayed cell under point (x, y), in cells. */
export function hit(
  layout: Layout,
  x: number,
  y: number,
): { area: Area; row: number; col: number } | null {
  for (const b of Object.values(layout.blocks)) {
    const dc = x - b.x;
    const dr = y - b.y;
    if (dc >= 0 && dc < b.cols && dr >= 0 && dr < b.rows) {
      return { area: b.area, row: Math.floor(dr), col: Math.floor(dc) };
    }
  }
  return null;
}
