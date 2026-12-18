// The web's layout (src/render/layout.ts) against the desktop's (thrums/ui/layout.py),
// for every drawdown fixture in every drafting layout: the same blocks in the same
// places, and each displayed row and column showing the same shaft, end, pick or
// treadle. The reference comes from the desktop's Python (layout_reference.py).
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { View } from "../../src/bridge/types";
import type { Area } from "../../src/render/layout";
import { pictureOf } from "../../src/render/paint";

const ROOT = join(import.meta.dirname, "../../..");
const PYTHON = join(ROOT, ".venv", "bin", "python");

interface ReferenceBlock {
  x: number;
  y: number;
  cols: number;
  rows: number;
  transposed: boolean;
  colData: [number, number][];
  rowData: [number, number][];
}
interface Case {
  fixture: string;
  convention: unknown;
  view: Record<string, unknown>;
  layout: { width: number; height: number; blocks: Record<string, ReferenceBlock> };
}

/** The JSON's byte lists back into the bridge's buffers. */
function revive(value: unknown, key = ""): unknown {
  if (key === "cells" && Array.isArray(value)) return new Uint8Array(value as number[]);
  if (Array.isArray(value)) return value.map((v) => revive(v));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, revive(v, k)]));
  }
  return value;
}

const BANDS_ACROSS: Area[] = ["warp_colors", "end_numbers", "right_numbers"];
const BANDS_DOWN: Area[] = ["weft_colors", "shaft_numbers", "pick_numbers"];

describe("the layout, against the desktop's", () => {
  if (!existsSync(PYTHON)) {
    it("needs the desktop's Python (uv sync)", () => {
      throw new Error(`${PYTHON} is missing: run uv sync`);
    });
    return;
  }
  const cases = JSON.parse(
    execFileSync(PYTHON, [join(import.meta.dirname, "layout_reference.py")], {
      cwd: ROOT,
      maxBuffer: 1 << 28,
    }).toString(),
  ) as Case[];

  it("covers every fixture in every drafting layout", () => {
    expect(cases.length).toBeGreaterThanOrEqual(5 * 8);
  });

  for (const c of cases) {
    it(`${c.fixture}, ${JSON.stringify(c.convention)}`, () => {
      const { layout } = pictureOf(revive(c.view) as View);
      expect(layout.width).toBeCloseTo(c.layout.width, 9);
      expect(layout.height).toBeCloseTo(c.layout.height, 9);
      expect(Object.keys(layout.blocks).sort()).toEqual(Object.keys(c.layout.blocks).sort());
      for (const [area, ref] of Object.entries(c.layout.blocks)) {
        const block = layout.blocks[area as Area];
        if (!block) throw new Error(`no ${area}`);
        const where = `${area} of ${c.fixture}`;
        expect([block.x, block.y, block.cols, block.rows], where).toEqual([
          ref.x,
          ref.y,
          ref.cols,
          ref.rows,
        ]);
        if (BANDS_ACROSS.includes(area as Area)) {
          ref.colData.forEach(([i], col) => {
            expect(block.colIndex(col), `${where}, column ${String(col)}`).toBe(i);
          });
        } else if (BANDS_DOWN.includes(area as Area)) {
          ref.rowData.forEach(([i], row) => {
            expect(block.rowIndex(row), `${where}, row ${String(row)}`).toBe(i);
          });
        } else {
          // A grid: the desktop's data cell is (row, col) of the stored grid, which
          // is shown turned (shafts down, ends across) when "transposed".
          ref.colData.forEach(([r, col0], col) => {
            const stored = ref.transposed ? r : col0;
            expect(block.colIndex(col), `${where}, column ${String(col)}`).toBe(stored);
          });
          ref.rowData.forEach(([r, col0], row) => {
            const stored = ref.transposed ? col0 : r;
            expect(block.rowIndex(row), `${where}, row ${String(row)}`).toBe(stored);
          });
        }
      }
    });
  }
});
