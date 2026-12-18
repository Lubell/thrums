// Pan and zoom, as plain arithmetic (tested without a browser).
import type { Area, Layout } from "./layout";

/** The desktop's zoom range and default, in logical pixels per cell (app/settings.py). */
export const MIN_CELL = 4;
export const MAX_CELL = 64;
export const DEFAULT_CELL = 24;
/** At least this much of the draft stays on screen, so it can never be lost. */
const KEEP_VISIBLE = 48;

export interface View2D {
  /** Logical pixels per cell. */
  cell: number;
  /** The draft's top-left corner on the canvas, in logical pixels. */
  x: number;
  y: number;
}

export interface Size {
  width: number;
  height: number;
}

export function clampCell(cell: number): number {
  return Math.min(MAX_CELL, Math.max(MIN_CELL, cell));
}

/** Keeps part of the draft on the canvas. */
export function clampOffset(view: View2D, layout: Layout, canvas: Size): View2D {
  const w = layout.width * view.cell;
  const h = layout.height * view.cell;
  const keepX = Math.min(KEEP_VISIBLE, w);
  const keepY = Math.min(KEEP_VISIBLE, h);
  return {
    cell: view.cell,
    x: Math.min(canvas.width - keepX, Math.max(keepX - w, view.x)),
    y: Math.min(canvas.height - keepY, Math.max(keepY - h, view.y)),
  };
}

/** Zooms by ``factor`` keeping the point (px, py) on the canvas fixed. */
export function zoomAt(view: View2D, factor: number, px: number, py: number): View2D {
  const cell = clampCell(view.cell * factor);
  const k = cell / view.cell;
  return { cell, x: px - (px - view.x) * k, y: py - (py - view.y) * k };
}

/**
 * The zoom buttons (and keys): keeps the top-left corner of the part of the draft on
 * screen in place, so what was at the top left stays there (pinch zooms about the
 * fingers instead, with ``zoomAt``).
 */
export function zoomFromCorner(view: View2D, factor: number): View2D {
  return zoomAt(view, factor, Math.max(0, view.x), Math.max(0, view.y));
}

/** The whole draft, as large as fits (within the zoom range), centered. */
export function fit(layout: Layout, canvas: Size): View2D {
  const cell = clampCell(Math.min(canvas.width / layout.width, canvas.height / layout.height));
  return {
    cell,
    x: Math.max(0, (canvas.width - layout.width * cell) / 2),
    y: Math.max(0, (canvas.height - layout.height * cell) / 2),
  };
}

/**
 * Shows ``area`` at ``cell``: for phone portrait, where one part is in focus at a time.
 * A part that fits the screen (with room for its numbers) is centered on it, across and
 * down separately; one too long for the screen starts from its thread 1 (end 1 at the
 * right in the American layout, say), with room for its numbers.
 */
export function focusOn(layout: Layout, area: Area, canvas: Size, cell: number): View2D {
  const block = layout.blocks[area];
  if (!block) return { cell, x: 0, y: 0 };
  // Room for the numbers beside and above the part.
  const room = 3;
  const fitsAcross = (block.cols + 2 * room) * cell <= canvas.width;
  const fitsDown = (block.rows + 2 * room) * cell <= canvas.height;
  const x = fitsAcross
    ? canvas.width / 2 - (block.x + block.cols / 2) * cell
    : block.colsReversed
      ? canvas.width - (block.x + block.cols + room) * cell
      : -Math.max(0, block.x - room) * cell;
  const y = fitsDown
    ? canvas.height / 2 - (block.y + block.rows / 2) * cell
    : block.rowsReversed
      ? canvas.height - (block.y + block.rows + room) * cell
      : -Math.max(0, block.y - room) * cell;
  return clampOffset({ cell, x, y }, layout, canvas);
}

/** Keeps the cell at the canvas's center in the center when the canvas changes size. */
export function keepCenter(view: View2D, before: Size, after: Size): View2D {
  return {
    cell: view.cell,
    x: view.x + (after.width - before.width) / 2,
    y: view.y + (after.height - before.height) / 2,
  };
}

/**
 * The loom companion: keeps the current pick (a displayed ``row``) a little above the
 * middle, with the treadling or liftplan beside it on screen; or the current end (a
 * displayed ``col``) in the middle across, with its threading on screen.
 */
export function follow(
  layout: Layout,
  place: { row: number } | { col: number },
  canvas: Size,
  cell: number,
): View2D {
  const dd = layout.blocks.drawdown;
  if (!dd) return { cell, x: 0, y: 0 };
  const room = 3;
  const wide = layout.width * cell <= canvas.width;
  const tall = layout.height * cell <= canvas.height;
  let x: number;
  let y: number;
  if ("row" in place) {
    y = tall
      ? (canvas.height - layout.height * cell) / 2
      : canvas.height * 0.4 - (dd.y + place.row + 0.5) * cell;
    const beside = [layout.blocks.treadling, layout.blocks.liftplan, layout.blocks.weft_colors]
      .filter((b) => b !== undefined)
      .map((b) => b.x + b.cols);
    const right = Math.max(dd.x + dd.cols, ...beside);
    x = wide ? (canvas.width - layout.width * cell) / 2 : canvas.width - (right + room) * cell;
  } else {
    x = wide
      ? (canvas.width - layout.width * cell) / 2
      : canvas.width / 2 - (dd.x + place.col + 0.5) * cell;
    const threading = layout.blocks.threading;
    y = tall
      ? (canvas.height - layout.height * cell) / 2
      : threading
        ? focusOn(layout, "threading", canvas, cell).y
        : 0;
  }
  return clampOffset({ cell, x, y }, layout, canvas);
}
