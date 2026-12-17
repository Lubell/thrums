// Pan and zoom arithmetic (src/render/viewport.ts).
import { describe, expect, it } from "vitest";
import type { Layout } from "../../src/render/layout";
import {
  DEFAULT_CELL,
  focusOn,
  MAX_CELL,
  MIN_CELL,
  clampCell,
  clampOffset,
  fit,
  keepCenter,
  zoomAt,
  zoomFromCorner,
} from "../../src/render/viewport";

const layout = (width: number, height: number): Layout => ({ blocks: {}, width, height });

function withBlock(colsReversed: boolean, rowsReversed: boolean): Layout {
  return {
    width: 100,
    height: 100,
    blocks: {
      drawdown: {
        area: "drawdown",
        x: 10,
        y: 20,
        cols: 80,
        rows: 70,
        colIndex: (c) => c,
        rowIndex: (r) => r,
        colsReversed,
        rowsReversed,
      },
    },
  };
}

describe("pan and zoom", () => {
  it("keeps the desktop's zoom range and default", () => {
    expect([MIN_CELL, MAX_CELL, DEFAULT_CELL]).toEqual([4, 64, 24]);
    expect(clampCell(1)).toBe(4);
    expect(clampCell(100)).toBe(64);
  });

  it("zooms about the point under the fingers", () => {
    const view = { cell: 10, x: 30, y: 40 };
    const zoomed = zoomAt(view, 2, 130, 140);
    // The cell under (130, 140) before is still under it after.
    const before = { cx: (130 - view.x) / view.cell, cy: (140 - view.y) / view.cell };
    expect((130 - zoomed.x) / zoomed.cell).toBeCloseTo(before.cx, 9);
    expect((140 - zoomed.y) / zoomed.cell).toBeCloseTo(before.cy, 9);
    expect(zoomed.cell).toBe(20);
  });

  it("zoom buttons keep the top-left corner of what is on screen in place", () => {
    // Scrolled into the draft: the cell at the canvas's top left stays there.
    const inside = { cell: 10, x: -300, y: -200 };
    const zoomed = zoomFromCorner(inside, 1.25);
    expect(zoomed.cell).toBe(12.5);
    expect(-zoomed.x / zoomed.cell).toBeCloseTo(30, 9);
    expect(-zoomed.y / zoomed.cell).toBeCloseTo(20, 9);
    // The draft's own corner on screen: it stays where it is.
    const margin = { cell: 10, x: 40, y: 60 };
    expect(zoomFromCorner(margin, 0.8)).toEqual({ cell: 8, x: 40, y: 60 });
  });

  it("stops zooming at the ends of the range without moving the point", () => {
    const zoomed = zoomAt({ cell: 60, x: 0, y: 0 }, 2, 100, 100);
    expect(zoomed.cell).toBe(64);
    expect((100 - zoomed.x) / zoomed.cell).toBeCloseTo(100 / 60, 9);
  });

  it("never lets the draft leave the screen", () => {
    const canvas = { width: 400, height: 800 };
    const far = clampOffset({ cell: 10, x: -100_000, y: 100_000 }, layout(100, 100), canvas);
    // At least 48 px of the 1000 px draft stays on each axis.
    expect(far.x + 100 * 10).toBe(48);
    expect(far.y).toBe(800 - 48);
  });

  it("fits the whole draft, centered, within the zoom range", () => {
    const whole = fit(layout(50, 20), { width: 500, height: 1000 });
    expect(whole.cell).toBe(10);
    expect(whole.x).toBe(0);
    expect(whole.y).toBe((1000 - 200) / 2);
    expect(fit(layout(1000, 1000), { width: 400, height: 400 }).cell).toBe(MIN_CELL);
  });

  it("keeps the middle in the middle when the screen turns", () => {
    const view = { cell: 24, x: 10, y: 20 };
    const turned = keepCenter(view, { width: 400, height: 800 }, { width: 800, height: 400 });
    expect(turned).toEqual({ cell: 24, x: 210, y: -180 });
  });

  it("shows a part too long for the screen from the corner where its thread 1 is", () => {
    const canvas = { width: 400, height: 600 };
    // End 1 at the left, pick 1 at the top: the block's top left, with room for numbers.
    expect(focusOn(withBlock(false, false), "drawdown", canvas, 10)).toEqual({
      cell: 10,
      x: -70,
      y: -170,
    });
    // End 1 at the right, pick 1 at the bottom: its bottom right shows.
    const far = focusOn(withBlock(true, true), "drawdown", canvas, 10);
    expect(far.x + (10 + 80 + 3) * 10).toBe(400);
    expect(far.y + (20 + 70 + 3) * 10).toBe(600);
  });

  it("centers a part that fits, across and down separately", () => {
    const big = { width: 1200, height: 1200 };
    // The 80 x 70 block at (10, 20): its middle, (50, 55) cells, at the canvas's middle.
    expect(focusOn(withBlock(true, true), "drawdown", big, 10)).toEqual({
      cell: 10,
      x: 600 - 500,
      y: 600 - 550,
    });
    // Fits across but not down (a treadling, say): centered across, pick 1 first.
    const tall = { width: 1200, height: 600 };
    const treadling = focusOn(withBlock(false, false), "drawdown", tall, 10);
    expect(treadling.x).toBe(100);
    expect(treadling.y).toBe(-170);
    // Fits down but not across (a threading, say): end 1 first, centered down.
    const wide = { width: 400, height: 1200 };
    const threading = focusOn(withBlock(true, false), "drawdown", wide, 10);
    expect(threading.x + (10 + 80 + 3) * 10).toBe(400);
    expect(threading.y).toBe(50);
  });
});
