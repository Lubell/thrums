// Color arithmetic shared with the desktop (thrums/ui/theme.py and Qt's QColor), so the
// canvas draws the same colors as ui/render.py.

export type RGB = [number, number, number];

export function rgb(hex: string): RGB {
  const value = Number.parseInt(hex.replace("#", ""), 16);
  return [(value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff];
}

export function hex([r, g, b]: RGB): string {
  return (
    "#" +
    [r, g, b]
      .map((c) => Math.round(c).toString(16).padStart(2, "0"))
      .join("")
      .toUpperCase()
  );
}

/** The color ``t`` of the way from ``a`` to ``b`` (theme.py ``mix``). */
export function mix(a: string, b: string, t: number): string {
  const [ar, ag, ab] = rgb(a);
  const [br, bg, bb] = rgb(b);
  return hex([
    pyRound(ar + (br - ar) * t),
    pyRound(ag + (bg - ag) * t),
    pyRound(ab + (bb - ab) * t),
  ]);
}

/** Python's round(): halves go to the even neighbor. */
export function pyRound(x: number): number {
  const floor = Math.floor(x);
  const diff = x - floor;
  if (diff > 0.5) return floor + 1;
  if (diff < 0.5) return floor;
  return floor % 2 === 0 ? floor : floor + 1;
}

export function relativeLuminance(color: string): number {
  const channel = (c: number) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  const [r, g, b] = rgb(color);
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x) as [
    number,
    number,
  ];
  return (hi + 0.05) / (lo + 0.05);
}

export function rgba(color: string, alpha = 1): string {
  const [r, g, b] = rgb(color);
  return `rgba(${String(r)}, ${String(g)}, ${String(b)}, ${String(alpha)})`;
}

// Qt's HSV with integer channels (QColor::toHsv, ::fromHsv), for darker() and lighter().
function toHsv([r, g, b]: RGB): [number, number, number] {
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const delta = max - min;
  const v = max;
  const s = max === 0 ? 0 : Math.round((255 * delta) / max);
  let h = -1;
  if (delta !== 0) {
    let hue: number;
    if (r === max) hue = (g - b) / delta;
    else if (g === max) hue = 2 + (b - r) / delta;
    else hue = 4 + (r - g) / delta;
    hue *= 60;
    if (hue < 0) hue += 360;
    h = Math.round(hue) % 360;
  }
  return [h, s, v];
}

function fromHsv(h: number, s: number, v: number): RGB {
  if (s === 0 || h === -1) return [v, v, v];
  const hf = h / 60;
  const i = Math.floor(hf);
  const f = hf - i;
  const sv = s / 255;
  const p = Math.round(v * (1 - sv));
  const q = Math.round(v * (1 - sv * f));
  const t = Math.round(v * (1 - sv * (1 - f)));
  switch (i % 6) {
    case 0:
      return [v, t, p];
    case 1:
      return [q, v, p];
    case 2:
      return [p, v, t];
    case 3:
      return [p, q, v];
    case 4:
      return [t, p, v];
    default:
      return [v, p, q];
  }
}

/** QColor.darker(factor): value divided by factor / 100. */
export function darker(color: RGB, factor: number): RGB {
  const [h, s, v] = toHsv(color);
  return fromHsv(h, s, Math.floor((v * 100) / factor));
}

/** QColor.lighter(factor): value times factor / 100; past white, saturation drops. */
export function lighter(color: RGB, factor: number): RGB {
  const [h, s0, v0] = toHsv(color);
  let s = s0;
  let v = Math.floor((factor * v0) / 100);
  if (v > 255) {
    s -= v - 255;
    if (s < 0) s = 0;
    v = 255;
  }
  return fromHsv(h, s, v);
}
