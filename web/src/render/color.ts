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

// Qt 6's HSV, for darker() and lighter() (qcolor.cpp): 16-bit channels, single-precision
// float arithmetic, and 8-bit values rounded back by dividing by 257.
const USHRT_MAX = 65535;
const f32 = Math.fround;

/** qRound for a float: halves away from zero. */
function qRound(x: number): number {
  return x >= 0 ? Math.trunc(f32(x + 0.5)) : Math.trunc(f32(x - 0.5));
}

/** qt_div_257: a 16-bit channel back to 8 bits, rounded. */
function div257(x: number): number {
  return Math.round(x / 257);
}

/** QColor::toHsv: hue in hundredths of a degree (65535 when undefined), s and v 16-bit. */
function toHsv([r8, g8, b8]: RGB): [number, number, number] {
  const r = f32((r8 * 0x101) / USHRT_MAX);
  const g = f32((g8 * 0x101) / USHRT_MAX);
  const b = f32((b8 * 0x101) / USHRT_MAX);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const delta = f32(max - min);
  const v = qRound(f32(max * USHRT_MAX));
  if (delta === 0) return [USHRT_MAX, 0, v];
  const s = qRound(f32(f32(delta / max) * USHRT_MAX));
  let hue: number;
  if (r === max) hue = f32((g - b) / delta);
  else if (g === max) hue = f32(2 + f32((b - r) / delta));
  else hue = f32(4 + f32((r - g) / delta));
  hue = f32(hue * 60);
  if (hue < 0) hue = f32(hue + 360);
  return [qRound(f32(hue * 100)), s, v];
}

/** QColor's conversion from HSV back to 8-bit RGB. */
function fromHsv(hue: number, sat: number, val: number): RGB {
  if (sat === 0 || hue === USHRT_MAX) {
    const c = div257(val);
    return [c, c, c];
  }
  const h = hue === 36000 ? 0 : f32(hue / 6000);
  const s = f32(sat / USHRT_MAX);
  const v = f32(val / USHRT_MAX);
  const i = Math.trunc(h);
  const f = f32(h - i);
  const p = f32(v * f32(1 - s));
  let rgbf: [number, number, number];
  if (i & 1) {
    const q = f32(v * f32(1 - f32(s * f)));
    rgbf = i === 1 ? [q, v, p] : i === 3 ? [p, q, v] : [v, p, q];
  } else {
    const t = f32(v * f32(1 - f32(s * f32(1 - f))));
    rgbf = i === 0 ? [v, t, p] : i === 2 ? [p, v, t] : [t, p, v];
  }
  const [r, g, b] = rgbf.map((c) => div257(qRound(f32(c * USHRT_MAX))));
  return [r ?? 0, g ?? 0, b ?? 0];
}

/** QColor.darker(factor): the value divided by factor / 100. */
export function darker(color: RGB, factor: number): RGB {
  const [h, s, v] = toHsv(color);
  return fromHsv(h, s, Math.floor((v * 100) / factor));
}

/** QColor.lighter(factor): the value times factor / 100; past white, saturation drops. */
export function lighter(color: RGB, factor: number): RGB {
  const [h, s0, v0] = toHsv(color);
  let s = s0;
  let v = Math.floor((factor * v0) / 100);
  if (v > USHRT_MAX) {
    s = Math.max(0, s - (v - USHRT_MAX));
    v = USHRT_MAX;
  }
  return fromHsv(h, s, v);
}
