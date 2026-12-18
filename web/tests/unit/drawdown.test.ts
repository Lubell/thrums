// Which drawdown a draft opens in, and the sizes the thread drawdown is made at
// (src/render/paint.ts; DECISIONS 2026-12-17).
import { describe, expect, it } from "vitest";
import type { View } from "../../src/bridge/types";
import { clothHasColor, threadLevel } from "../../src/render/paint";

const entry = (hex: string) => ({ hex, name: null, yarn_id: null });

function colored(palette: string[], warp: number[], weft: number[]): View {
  return { palette: palette.map(entry), warp_colors: warp, weft_colors: weft } as unknown as View;
}

describe("which drawdown a draft opens in", () => {
  it("is Color for a cloth with colors noted", () => {
    expect(clothHasColor(colored(["#C04020", "#203080"], [0, 1, 0], [1, 1]))).toBe(true);
    // One noted color is enough, even beside the starting ones.
    expect(clothHasColor(colored(["#2F2A26", "#F4EDE1", "#203080"], [0, 0], [1, 2]))).toBe(true);
    // Black and white, chosen by the weaver, are colors noted too.
    expect(clothHasColor(colored(["#000000", "#FFFFFF"], [0, 0], [1, 1]))).toBe(true);
  });

  it("is the last one chosen for a cloth in the starting colors", () => {
    // A new draft, or a WIF file without colors: the dark warp and the light weft.
    expect(clothHasColor(colored(["#2F2A26", "#F4EDE1"], [0, 0, 0], [1, 1]))).toBe(false);
    // An unused palette entry does not count.
    expect(clothHasColor(colored(["#2F2A26", "#F4EDE1", "#FF0000"], [0, 1], [1]))).toBe(false);
  });
});

describe("the thread drawdown's sizes", () => {
  it("makes cells at the next size up, a few sizes in all", () => {
    expect(threadLevel(4)).toBe(4);
    expect(threadLevel(24)).toBe(32);
    expect(threadLevel(63)).toBe(64);
    expect(threadLevel(65)).toBe(96);
    expect(threadLevel(96)).toBe(96);
    // Every zoom from the smallest thread cell to the largest uses one of ten sizes.
    const sizes = new Set(Array.from({ length: 93 }, (_, i) => threadLevel(i + 4)));
    expect(sizes.size).toBe(10);
    // Never more than about 1.5 times the size it is drawn at.
    for (let k = 4; k <= 96; k++) expect(threadLevel(k) / k).toBeLessThanOrEqual(1.5);
  });
});
