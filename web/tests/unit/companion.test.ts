// The loom companion's arithmetic (src/companion/model.ts; MOBILE-SPEC section 6).
import { describe, expect, it } from "vitest";
import type { Grid, View } from "../../src/bridge/types";
import {
  clampPosition,
  endInfo,
  endsRepeat,
  groupEnds,
  groupStep,
  listOf,
  move,
  pickInfo,
  repeatPlace,
  START,
  step,
} from "../../src/companion/model";

function grid(rows: number[][]): Grid {
  const cols = rows[0]?.length ?? 0;
  return { rows: rows.length, cols, cells: Uint8Array.from(rows.flat()) };
}

const reversed = (n: number) => Array.from({ length: n }, (_, i) => n - 1 - i);
const straight = (n: number) => Array.from({ length: n }, (_, i) => i);

/**
 * A 4-shaft straight twill, 8 ends and 8 picks, in stored order: end e on shaft e % 4,
 * pick p on treadle p % 4, treadle t tied to shafts t and t+1 (a 2/2 twill). Laid out
 * as `layout` says (American: threading above, end 1 at the right, picks downward).
 */
function twill(
  options: {
    european?: boolean;
    differs?: boolean;
    liftplan?: boolean;
    shed?: "rising" | "sinking";
    upward?: boolean;
  } = {},
): View {
  const shafts = 4;
  const ends = 8;
  const picks = 8;
  // American: shaft 1 at the bottom (rows 3,2,1,0), end 1 at the right. European:
  // threading below, shaft 1 at the top, end 1 at the left. Picks downward unless upward.
  const shaftOrder = options.european ? straight(shafts) : reversed(shafts);
  const endOrder = options.european ? straight(ends) : reversed(ends);
  const pickOrder = options.upward ? reversed(picks) : straight(picks);
  const tied = (t: number, s: number) => s === t || s === (t + 1) % shafts;
  const flip = (v: boolean) => (options.differs ? !v : v);
  const threading = shaftOrder.map((s) => endOrder.map((e) => (e % shafts === s ? 1 : 0)));
  const tieup = shaftOrder.map((s) =>
    Array.from({ length: 4 }, (_, t) => (flip(tied(t, s)) ? 1 : 0)),
  );
  const treadling = pickOrder.map((p) =>
    Array.from({ length: 4 }, (_, t) => (p % 4 === t ? 1 : 0)),
  );
  const liftplan = pickOrder.map((p) =>
    Array.from({ length: shafts }, (_, s) => (flip(tied(p % 4, s)) ? 1 : 0)),
  );
  return {
    summary: { shed_type: options.shed ?? "rising" },
    shape: { shafts, treadles: options.liftplan ? 0 : 4, ends, picks },
    layout: {
      notation_differs: options.differs ?? false,
      shaft_order: shaftOrder,
      end_order: endOrder,
      pick_order: pickOrder,
    },
    threading: grid(threading),
    tieup: options.liftplan ? null : grid(tieup),
    treadling: options.liftplan ? null : grid(treadling),
    liftplan: options.liftplan ? grid(liftplan) : null,
    // Ends in display order: warp color = stored end number's parity.
    warp_colors: endOrder.map((e) => e % 2),
    weft_colors: pickOrder.map((p) => (p < 4 ? 2 : 3)),
    repeat: { ends: 4, picks: 4 },
  } as unknown as View;
}

describe("the current pick", () => {
  it("names the treadle and the shafts it moves, in both layouts", () => {
    for (const european of [false, true]) {
      const view = twill({ european });
      const first = pickInfo(view, 1);
      expect(first.treadles).toEqual([1]);
      expect(first.shafts).toEqual([1, 2]);
      expect(first.motion).toBe("rise");
      const fourth = pickInfo(view, 4);
      expect(fourth.treadles).toEqual([4]);
      expect(fourth.shafts).toEqual([1, 4]);
      expect(fourth.weft).toBe(2);
      expect(pickInfo(view, 5).weft).toBe(3);
    }
  });

  it("reads the loom's shafts when the tie-up is shown in the other notation", () => {
    // Shown as "Filled = shaft sinks" on a rising-shed loom: the empty cells rise.
    expect(pickInfo(twill({ differs: true }), 1).shafts).toEqual([1, 2]);
  });

  it("gives the shafts of a liftplan loom, and no treadles", () => {
    for (const differs of [false, true]) {
      const info = pickInfo(twill({ liftplan: true, differs }), 2);
      expect(info.treadles).toEqual([]);
      expect(info.shafts).toEqual([2, 3]);
    }
  });

  it("says whether the shafts rise or sink, as the loom's shed does", () => {
    expect(pickInfo(twill({ shed: "sinking" }), 1).motion).toBe("sink");
  });

  it("finds the pick's row when picks run upward", () => {
    const view = twill({ upward: true });
    const info = pickInfo(view, 1);
    expect(info.row).toBe(7);
    expect(info.treadles).toEqual([1]);
  });
});

describe("the current end", () => {
  it("names its shaft and warp color, in both layouts", () => {
    for (const european of [false, true]) {
      const view = twill({ european });
      const first = endInfo(view, 1);
      expect(first.shaft).toBe(1);
      expect(first.warp).toBe(0);
      expect(first.col).toBe(european ? 0 : 7);
      expect(endInfo(view, 6).shaft).toBe(2);
      expect(endInfo(view, 6).warp).toBe(1);
    }
  });

  it("says when an end is on no shaft", () => {
    const view = twill();
    view.threading.cells.fill(0);
    expect(endInfo(view, 3).shaft).toBeNull();
  });
});

describe("the repeat", () => {
  it("counts the place in the repeat and the repeat, both from 1", () => {
    expect(repeatPlace(7, 24, 96)).toEqual({ at: 7, of: 24, repeat: 1 });
    expect(repeatPlace(31, 24, 96)).toEqual({ at: 7, of: 24, repeat: 2 });
    expect(repeatPlace(24, 24, 96)).toEqual({ at: 24, of: 24, repeat: 1 });
    expect(repeatPlace(25, 24, 96)).toEqual({ at: 1, of: 24, repeat: 2 });
  });

  it("has no place when the draft does not repeat", () => {
    expect(repeatPlace(3, 8, 8)).toBeNull();
    expect(repeatPlace(3, 0, 8)).toBeNull();
  });

  it("ends at each repeat's last thread and at the draft's last", () => {
    expect(endsRepeat(4, 4, 10)).toBe(true);
    expect(endsRepeat(5, 4, 10)).toBe(false);
    expect(endsRepeat(10, 4, 10)).toBe(true);
    expect(endsRepeat(10, 10, 10)).toBe(true);
    expect(endsRepeat(3, 10, 10)).toBe(false);
  });
});

describe("stepping", () => {
  it("goes round from the last pick to the first, and back", () => {
    expect(step(8, 8, 1)).toBe(1);
    expect(step(1, 8, -1)).toBe(8);
    expect(step(3, 8, 1)).toBe(4);
    const view = twill();
    expect(move(view, { ...START, pick: 8 }, 1).pick).toBe(1);
    expect(move(view, START, -1).pick).toBe(8);
  });

  it("steps ends one at a time or by groups, landing on each group's start", () => {
    expect(groupStep(1, 10, 1, 4)).toBe(5);
    expect(groupStep(5, 10, 1, 4)).toBe(9);
    expect(groupStep(9, 10, 1, 4)).toBe(1);
    expect(groupStep(1, 10, -1, 4)).toBe(9);
    expect(groupStep(7, 10, -1, 4)).toBe(5);
    expect(groupStep(7, 10, 1, 4)).toBe(9);
    expect(groupStep(3, 10, 1, 1)).toBe(4);
    expect(groupEnds(9, 10, 4)).toEqual([9, 10]);
    expect(groupEnds(1, 10, 8)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    const view = twill();
    expect(move(view, { ...START, mode: "threading", end: 8 }, 1, 4).end).toBe(1);
  });

  it("keeps a saved position only where it fits the draft", () => {
    const view = twill();
    expect(clampPosition(view, { mode: "threading", pick: 3, end: 9 })).toEqual({
      mode: "threading",
      pick: 3,
      end: 1,
    });
    expect(clampPosition(view, { mode: "weaving", pick: 2.5, end: 2 }).pick).toBe(1);
  });
});

describe("lists in words", () => {
  it("joins numbers with commas and 'and'", () => {
    expect(listOf([])).toBe("");
    expect(listOf([3])).toBe("3");
    expect(listOf([1, 2])).toBe("1 and 2");
    expect(listOf([1, 3, 4])).toBe("1, 3 and 4");
  });
});
