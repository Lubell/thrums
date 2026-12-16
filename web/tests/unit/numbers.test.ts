// The numbers beside the grids, pinned to the canvas edges like frozen headers
// (src/render/paint.ts placeNumbers; DECISIONS 2026-12-16).
import { describe, expect, it } from "vitest";
import { computeLayout, MARGIN } from "../../src/render/layout";
import { placeNumbers } from "../../src/render/paint";

const order = (n: number, reversed = false) =>
  Array.from({ length: n }, (_, i) => (reversed ? n - 1 - i : i));

// American layout: threading above, end 1 at the right, shaft 1 at the bottom.
const layout = computeLayout({
  shafts: 8,
  treadles: 10,
  ends: 120,
  picks: 120,
  liftplan: false,
  threadingAbove: true,
  shaftOrder: order(8, true),
  endOrder: order(120, true),
  pickOrder: order(120),
});
const cell = 24;
const opt = { cell, strongEvery: 4 };
const canvas = { width: 412, height: 600, dpr: 1 };
const FONT = 13;

describe("numbers beside the grids", () => {
  it("are in their own places, with no bands, when those are on the canvas", () => {
    // A canvas the whole draft fits on.
    const placed = placeNumbers(
      layout,
      opt,
      { width: 4000, height: 4000, dpr: 1, x: 0, y: 0 },
      FONT,
    );
    expect(placed.bands).toEqual([]);
    const shaft = placed.labels.find((l) => l.area === "shaft_numbers");
    expect(shaft?.x).toBeCloseTo((MARGIN + 1.7) * cell, 9);
  });

  it("stay on the canvas when the draft is scrolled past them", () => {
    // Far into the drawdown: the shaft numbers' own place is off the left edge, the end
    // numbers' off the top and the pick numbers' off the right.
    const vp = { ...canvas, x: -40 * cell, y: -9 * cell };
    const placed = placeNumbers(layout, opt, vp, FONT);
    const shafts = placed.labels.filter((l) => l.area === "shaft_numbers");
    const ends = placed.labels.filter((l) => l.area === "end_numbers");
    expect(shafts.length).toBeGreaterThan(0);
    expect(ends.length).toBeGreaterThan(0);
    // Right-aligned shaft numbers end inside the left band; centered end numbers sit
    // inside the top band.
    const left = placed.bands.find((b) => b.edge === "left");
    const top = placed.bands.find((b) => b.edge === "top");
    if (!left || !top) throw new Error("no bands");
    for (const l of shafts) expect(l.x).toBeGreaterThan(left.x);
    for (const l of shafts) expect(l.x).toBeLessThanOrEqual(left.x + left.w);
    for (const l of ends) expect(l.y).toBeGreaterThan(top.y);
    for (const l of ends) expect(l.y).toBeLessThan(top.y + top.h);
    // Bands of paper at those edges, just wide enough for the numbers (not the cells'
    // width), meeting at blank corners.
    expect(placed.bands.map((b) => b.edge).sort()).toEqual(["left", "right", "top"]);
    expect(left).toMatchObject({ x: 0 });
    expect(top).toMatchObject({ y: 0 });
    expect(left.w).toBeLessThan(2 * cell);
    expect(top.h).toBeLessThan(1.25 * cell);
    expect(placed.corners).toHaveLength(2);
    expect(placed.corners[0]).toMatchObject({ x: 0, y: 0, w: left.w, h: top.h });
  });

  it("stay on the canvas at the right and bottom edges too", () => {
    // Pick numbers are right of the treadling: scrolled so that is past the right edge.
    // European layout puts the end numbers below: scrolled so they are past the bottom.
    const below = computeLayout({
      shafts: 8,
      treadles: 10,
      ends: 120,
      picks: 120,
      liftplan: false,
      threadingAbove: false,
      shaftOrder: order(8),
      endOrder: order(120),
      pickOrder: order(120, true),
    });
    const placed = placeNumbers(below, opt, { ...canvas, x: 0, y: 0 }, FONT);
    const picks = placed.labels.filter((l) => l.area === "pick_numbers");
    const ends = placed.labels.filter((l) => l.area === "end_numbers");
    const right = placed.bands.find((b) => b.edge === "right");
    const bottom = placed.bands.find((b) => b.edge === "bottom");
    if (!right || !bottom) throw new Error("no bands");
    expect(right.x + right.w).toBeCloseTo(canvas.width, 9);
    expect(bottom.y + bottom.h).toBeCloseTo(canvas.height, 9);
    // Left-aligned pick numbers start inside the right band (and "120" fits in it).
    for (const l of picks) expect(l.x).toBeGreaterThanOrEqual(right.x);
    for (const l of picks) expect(l.x + 3 * 0.62 * FONT).toBeLessThanOrEqual(canvas.width);
    for (const l of ends) expect(l.y).toBeGreaterThan(bottom.y);
    for (const l of ends) expect(l.y).toBeLessThan(canvas.height);
    expect(placed.bands.map((b) => b.edge).sort()).toEqual(["bottom", "right"]);
  });

  it("move with the draft, without a jump, as they reach the edge", () => {
    // Scrolling one pixel at a time past the edge, the shaft numbers move at most a pixel.
    let before: number | undefined;
    for (let x = 10; x >= -10; x--) {
      const placed = placeNumbers(
        layout,
        opt,
        { width: 4000, height: 4000, dpr: 1, x, y: 0 },
        FONT,
      );
      const shaft = placed.labels.find((l) => l.area === "shaft_numbers");
      if (!shaft) throw new Error("no shaft numbers");
      if (before !== undefined) expect(Math.abs(shaft.x - before)).toBeLessThanOrEqual(1);
      before = shaft.x;
    }
  });

  it("count from thread 1 wherever they are drawn", () => {
    const vp = { ...canvas, x: -40 * cell, y: -9 * cell };
    const ends = placeNumbers(layout, opt, vp, FONT).labels.filter((l) => l.area === "end_numbers");
    // Every 4th end, and end 1, as on the desktop.
    for (const l of ends) expect(Number(l.text) === 1 || Number(l.text) % 4 === 0).toBe(true);
  });
});
