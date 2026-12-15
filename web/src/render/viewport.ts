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
 * Shows ``area`` (with its numbers) from its corner nearest the drawdown's origin, at
 * ``cell``: for phone portrait, where one part is in focus at a time.
 */
export function focusOn(layout: Layout, area: Area, canvas: Size, cell: number): View2D {
  const block = layout.blocks[area];
  if (!block) return { cell, x: 0, y: 0 };
  // One cell of margin, and room for the numbers to the left and above.
  const left = Math.max(0, block.x - 3);
  const top = Math.max(0, block.y - 3);
  const view = { cell, x: -left * cell, y: -top * cell };
  return clampOffset(view, layout, canvas);
}

/** Keeps the cell at the canvas's center in the center when the canvas changes size. */
export function keepCenter(view: View2D, before: Size, after: Size): View2D {
  return {
    cell: view.cell,
    x: view.x + (after.width - before.width) / 2,
    y: view.y + (after.height - before.height) / 2,
  };
}
