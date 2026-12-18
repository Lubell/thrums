// The renderer's colors match the desktop's: ``mix`` as thrums/ui/theme.py, and darker()
// and lighter() as Qt's QColor. The expected values were computed with PySide6 6.12's
// QColor and thrums.ui.theme.mix (not typed in by hand).
import { describe, expect, it } from "vitest";
import { contrastRatio, darker, hex, lighter, mix, pyRound, rgb } from "../../src/render/color";

const QT = [
  {
    color: "#3A5A78",
    darker112: "#34506B",
    lighter108: "#3F6182",
    darker118: "#314C66",
    lighter150: "#5787B4",
  },
  {
    color: "#F4EDE1",
    darker112: "#DAD4C9",
    lighter108: "#FFFBF4",
    darker118: "#CFC9BF",
    lighter150: "#FFFFFF",
  },
  {
    color: "#000000",
    darker112: "#000000",
    lighter108: "#000000",
    darker118: "#000000",
    lighter150: "#000000",
  },
  {
    color: "#FFFFFF",
    darker112: "#E4E4E4",
    lighter108: "#FFFFFF",
    darker118: "#D8D8D8",
    lighter150: "#FFFFFF",
  },
  {
    color: "#C43C2F",
    darker112: "#AF362A",
    lighter108: "#D44133",
    darker118: "#A63328",
    lighter150: "#FF7264",
  },
  {
    color: "#7F7F80",
    darker112: "#717172",
    lighter108: "#89898A",
    darker118: "#6C6C6C",
    lighter150: "#BEBEC0",
  },
  {
    color: "#2A241F",
    darker112: "#25201C",
    lighter108: "#2D2721",
    darker118: "#241F1A",
    lighter150: "#3F362E",
  },
];

const MIX: [string, string, number, string][] = [
  ["#3A5A78", "#F4EDE1", 0.16, "#587289"],
  ["#2A241F", "#E9E1D3", 0.26, "#5C554E"],
  ["#000000", "#FFFFFF", 0.5, "#808080"],
  ["#010203", "#FEFDFC", 0.125, "#212122"],
];

describe("colors", () => {
  it.each(QT)("darker and lighter like Qt: $color", (row) => {
    const c = rgb(row.color);
    expect(hex(darker(c, 112))).toBe(row.darker112);
    expect(hex(lighter(c, 108))).toBe(row.lighter108);
    expect(hex(darker(c, 118))).toBe(row.darker118);
    expect(hex(lighter(c, 150))).toBe(row.lighter150);
  });

  it.each(MIX)("mix(%s, %s, %f) like the desktop", (a, b, t, expected) => {
    expect(mix(a, b, t)).toBe(expected);
  });

  it("rounds halves to even, like Python", () => {
    // Python's round(-0.5) is the integer 0; compared with == so -0 and 0 are alike.
    expect([0.5, 1.5, 2.5, -0.5, 2.4, 2.6].map((x) => pyRound(x) + 0)).toEqual([0, 2, 2, 0, 2, 3]);
  });

  it("measures contrast as WCAG does", () => {
    expect(contrastRatio("#000000", "#FFFFFF")).toBeCloseTo(21, 5);
    expect(contrastRatio("#777777", "#FFFFFF")).toBeCloseTo(4.48, 2);
    expect(contrastRatio("#FFFFFF", "#FFFFFF")).toBe(1);
  });
});
