// All grid drawing for the web app: a port of thrums/ui/render.py (SPEC section 10) to a
// canvas, with the same proportions, rules, colors and drawdown modes. Only what lies in
// the visible window is drawn, so large drafts pan quickly.
import type { Grid, View } from "../bridge/types";
import { THEMES } from "../theme";
import { darker, lighter, mix, relativeLuminance, rgb, rgba, type RGB } from "./color";
import { boundaryCount, computeLayout, type Block, type Layout } from "./layout";

export type CellStyle = "ink" | "dot" | "numeral" | "mark";
export type DrawdownMode = "ink" | "color" | "thread";

export interface ThemeData {
  name: string;
  colors: {
    paper: string;
    paper_shade: string;
    ink: string;
    ink_soft: string;
    rule_fine: string;
    rule_strong: string;
    accent: string;
    accent_warm: string;
    warn: string;
    error: string;
  };
  fonts: { ui: string; heading: string; numerals: string };
  grain_opacity: number;
  warn_alpha: number;
  ink_rule_mix: number[];
}

export interface RenderOptions {
  /** Logical pixels per cell. */
  cell: number;
  /** A stronger rule every N threads, counted from thread 1. */
  strongEvery: number;
  threadingStyle: CellStyle;
  tieupStyle: CellStyle;
  /** Also the liftplan's. */
  treadlingStyle: CellStyle;
  drawdown: DrawdownMode;
  grain: boolean;
  /** Settings, Text size (1, 1.25 or 1.5): the numbers beside the grids grow with it. */
  textScale?: number;
  /**
   * The loom companion's place: displayed pick rows (across the drawdown, treadling or
   * liftplan and weft colors) and displayed end columns (down the warp colors,
   * threading and drawdown), outlined in the accent color.
   */
  current?: { rows: number[]; cols: number[] };
}

export const DEFAULT_OPTIONS: RenderOptions = {
  cell: 16,
  strongEvery: 4,
  threadingStyle: "ink",
  tieupStyle: "ink",
  treadlingStyle: "ink",
  drawdown: "ink",
  grain: true,
};

// Proportions from SPEC section 10 (ui/render.py).
const INK_INSET = 0.12;
const INK_RADIUS = 0.15;
const DOT_DIAMETER = 0.56;
const MARK_INSET = 0.24;
const MARK_WIDTH = 0.13;
const NUMERAL_SIZE = 0.66;
const SWATCH_ACROSS = 0.62;
const SWATCH_ALONG = 0.92;
export const MIN_CELL_FOR_NUMBERS = 9.0;
const MIN_CELL_FOR_CLOTH_RULES = 12.0;
const MIN_THREAD_PIXELS = 4;
const MAX_THREAD_PIXELS = 96;
const THREAD_WIDTH = 0.84;
const THREAD_EDGE_SHADE = 0.42;
const THREAD_END_SHADE = 0.14;
const THREAD_GAP_SHADE = 0.55;
/** The sizes thread cells are made at (image pixels a cell), about 1.4 times apart. */
const THREAD_LEVELS = [4, 6, 8, 11, 16, 23, 32, 45, 64, 96];
/** About how wide and high, in image pixels, one block of thread cloth is made. */
const THREAD_CHUNK_PIXELS = 512;
/** How many image pixels of thread cloth are kept, at most (about 48 MB). */
const THREAD_CHUNK_BUDGET = 12_000_000;

/** How long one paint may spend making thread cloth at a new size, when it has another. */
const THREAD_BUILD_MS = 6;

/** How many cells across (and down) one block of thread cloth made at ``k`` holds. */
function chunkCells(k: number): number {
  return 2 ** Math.floor(Math.log2(THREAD_CHUNK_PIXELS / k));
}

function chunkKey(k: number, ci: number, cj: number): string {
  return `${String(k)}:${String(ci)}:${String(cj)}`;
}

/** The size a thread cell is made at for ``k`` device pixels a cell: the next one up. */
export function threadLevel(k: number): number {
  return THREAD_LEVELS.find((level) => level >= k) ?? MAX_THREAD_PIXELS;
}

/** A draft ready to draw: the bridge's view, its layout, and cached cloth images. */
export interface Picture {
  view: View;
  layout: Layout;
  cache: Map<string, HTMLCanvasElement | OffscreenCanvas>;
  /** The thread drawdown's cell tiles (pixels) and blocks of cloth, by size. */
  threadTiles: Map<string, Uint8ClampedArray>;
  threadChunks: Map<string, HTMLCanvasElement | OffscreenCanvas>;
}

export function pictureOf(view: View): Picture {
  const layout = computeLayout({
    shafts: view.shape.shafts,
    treadles: view.shape.treadles,
    ends: view.shape.ends,
    picks: view.shape.picks,
    liftplan: view.liftplan !== null,
    threadingAbove: view.layout.threading_above,
    shaftOrder: view.layout.shaft_order,
    endOrder: view.layout.end_order,
    pickOrder: view.layout.pick_order,
  });
  return { view, layout, cache: new Map(), threadTiles: new Map(), threadChunks: new Map() };
}

/**
 * The two neutral colors every new draft starts with, warp then weft (thrums/core/model.py
 * default_palette; tests/test_web_defaults.py keeps them the same).
 */
export const DEFAULT_PALETTE_HEX = ["#2f2a26", "#f4ede1"];

/**
 * Whether colors have been noted for the cloth: a warp or weft thread in any color other
 * than the two a new draft starts with. Such a draft opens in the Color drawdown
 * (DECISIONS 2026-12-17).
 */
export function clothHasColor(view: View): boolean {
  for (const colors of [view.warp_colors, view.weft_colors]) {
    for (const i of colors) {
      const hex = view.palette[i]?.hex.toLowerCase();
      if (hex !== undefined && !DEFAULT_PALETTE_HEX.includes(hex)) return true;
    }
  }
  return false;
}

/** Where the draft sits on the canvas, and how much of it shows. */
export interface Viewport {
  /** The draft's top-left corner, in logical pixels on the canvas. */
  x: number;
  y: number;
  /** The canvas's size, in logical pixels. */
  width: number;
  height: number;
  dpr: number;
}

type Context = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;
type Canvas = HTMLCanvasElement | OffscreenCanvas;

/** A canvas for offscreen work: OffscreenCanvas where there is one. */
export function makeCanvas(width: number, height: number): Canvas {
  if (typeof OffscreenCanvas !== "undefined") return new OffscreenCanvas(width, height);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  return canvas;
}

function context2d(canvas: Canvas): Context {
  const ctx = canvas.getContext("2d") as Context | null;
  if (!ctx) throw new Error("no 2D canvas");
  return ctx;
}

/** The size of the whole draft, in logical pixels, at ``cell``. */
export function pictureSize(picture: Picture, cell: number): { width: number; height: number } {
  return { width: picture.layout.width * cell, height: picture.layout.height * cell };
}

/**
 * Paints the draft. ``ctx`` must be scaled to logical pixels (``dpr``); the canvas
 * outside the draft is filled with paper. False when part of it was drawn from a stand-in
 * (thread cloth still being made at this zoom): paint again on the next frame.
 */
export function paintDraft(
  ctx: Context,
  picture: Picture,
  theme: ThemeData,
  options: RenderOptions,
  viewport: Viewport,
  grain: CanvasPattern | null = null,
): boolean {
  const painter = new Painter(ctx, picture, theme, options, viewport, grain);
  painter.paint();
  return !painter.incomplete;
}

class Painter {
  private readonly c: ThemeData["colors"];
  private readonly s: number;
  private readonly layout: Layout;
  /** Set when part of the cloth was drawn from a stand-in, to be painted again. */
  incomplete = false;
  /** The blocks of thread cloth this paint shows, which are kept. */
  private readonly onScreen = new Set<string>();

  constructor(
    private readonly ctx: Context,
    private readonly picture: Picture,
    private readonly theme: ThemeData,
    private readonly opt: RenderOptions,
    private readonly vp: Viewport,
    private readonly grain: CanvasPattern | null,
  ) {
    this.c = theme.colors;
    this.s = opt.cell;
    this.layout = picture.layout;
  }

  // ------------------------------------------------------------ geometry

  snap(v: number): number {
    return Math.round(v * this.vp.dpr) / this.vp.dpr;
  }

  blockOrigin(b: Block): [number, number] {
    return [this.snap(this.vp.x + b.x * this.s), this.snap(this.vp.y + b.y * this.s)];
  }

  blockRect(b: Block): { x: number; y: number; w: number; h: number } {
    const [x, y] = this.blockOrigin(b);
    return { x, y, w: b.cols * this.s, h: b.rows * this.s };
  }

  cellRect(b: Block, r: number, c: number): { x: number; y: number; w: number; h: number } {
    const [x, y] = this.blockOrigin(b);
    return { x: x + c * this.s, y: y + r * this.s, w: this.s, h: this.s };
  }

  /** Displayed rows [r0, r1) and columns [c0, c1) inside the canvas, one cell to spare. */
  window(b: Block): [number, number, number, number] | null {
    if (b.rows === 0 || b.cols === 0) return null;
    const [ox, oy] = this.blockOrigin(b);
    const s = this.s;
    const c0 = Math.max(0, Math.floor((0 - ox) / s) - 1);
    const c1 = Math.min(b.cols, Math.ceil((this.vp.width - ox) / s) + 1);
    const r0 = Math.max(0, Math.floor((0 - oy) / s) - 1);
    const r1 = Math.min(b.rows, Math.ceil((this.vp.height - oy) / s) + 1);
    if (r0 >= r1 || c0 >= c1) return null;
    return [r0, r1, c0, c1];
  }

  // ------------------------------------------------------------ painting

  paint(): void {
    const { ctx } = this;
    ctx.save();
    ctx.fillStyle = this.c.paper;
    ctx.fillRect(0, 0, this.vp.width, this.vp.height);
    this.paper();
    const b = this.layout.blocks;
    const v = this.picture.view;
    if (!b.threading || !b.drawdown) {
      ctx.restore();
      return;
    }
    this.gridCells(b.threading, v.threading, this.opt.threadingStyle);
    if (b.tieup && v.tieup) this.gridCells(b.tieup, v.tieup, this.opt.tieupStyle);
    if (b.treadling && v.treadling)
      this.gridCells(b.treadling, v.treadling, this.opt.treadlingStyle);
    if (b.liftplan && v.liftplan) this.gridCells(b.liftplan, v.liftplan, this.opt.treadlingStyle);
    this.drawdown(b.drawdown);
    if (b.warp_colors && b.weft_colors) {
      this.swatches(b.warp_colors, v.warp_colors, true);
      this.swatches(b.weft_colors, v.weft_colors, false);
    }
    if (this.opt.current) this.current(this.opt.current);
    if (b.shaft_numbers && this.s >= MIN_CELL_FOR_NUMBERS) this.numbers();
    ctx.restore();
  }

  /** Contiguous runs of displayed indices, as [first, last]. */
  static runs(indices: number[]): [number, number][] {
    const sorted = [...new Set(indices)].sort((a, b) => a - b);
    const out: [number, number][] = [];
    for (const i of sorted) {
      const last = out[out.length - 1];
      if (last && i === last[1] + 1) last[1] = i;
      else out.push([i, i]);
    }
    return out;
  }

  /** The companion's pick (a band across) or ends (a band down), outlined. */
  current({ rows, cols }: { rows: number[]; cols: number[] }): void {
    const b = this.layout.blocks;
    const across = [b.drawdown, b.treadling, b.liftplan, b.weft_colors].filter(
      (x): x is Block => x !== undefined && x.rows > 0,
    );
    const down = [b.warp_colors, b.threading, b.drawdown].filter(
      (x): x is Block => x !== undefined && x.cols > 0,
    );
    const s = this.s;
    const boxes: { x: number; y: number; w: number; h: number }[] = [];
    if (across.length > 0 && b.drawdown) {
      const left = Math.min(...across.map((x) => this.blockRect(x).x));
      const right = Math.max(...across.map((x) => this.blockRect(x).x + x.cols * s));
      const top = this.blockRect(b.drawdown).y;
      for (const [r0, r1] of Painter.runs(rows)) {
        boxes.push({ x: left, y: top + r0 * s, w: right - left, h: (r1 - r0 + 1) * s });
      }
    }
    if (down.length > 0 && b.drawdown) {
      const top = Math.min(...down.map((x) => this.blockRect(x).y));
      const bottom = Math.max(...down.map((x) => this.blockRect(x).y + x.rows * s));
      const left = this.blockRect(b.drawdown).x;
      for (const [c0, c1] of Painter.runs(cols)) {
        boxes.push({ x: left + c0 * s, y: top, w: (c1 - c0 + 1) * s, h: bottom - top });
      }
    }
    const { ctx } = this;
    const outer = Math.max(2, this.snap(3));
    const inner = 1;
    ctx.save();
    for (const box of boxes) {
      // A paper line just inside the accent, so the outline shows on any cloth color.
      ctx.strokeStyle = this.c.paper;
      ctx.lineWidth = inner;
      ctx.strokeRect(box.x + inner / 2, box.y + inner / 2, box.w - inner, box.h - inner);
      ctx.strokeStyle = this.c.accent;
      ctx.lineWidth = outer;
      ctx.strokeRect(box.x - outer / 2, box.y - outer / 2, box.w + outer, box.h + outer);
    }
    ctx.restore();
  }

  paper(): void {
    if (!this.opt.grain || !this.grain || this.theme.grain_opacity <= 0) return;
    const { ctx } = this;
    ctx.save();
    ctx.globalCompositeOperation = "soft-light";
    ctx.globalAlpha = this.theme.grain_opacity;
    this.grain.setTransform(new DOMMatrix([1, 0, 0, 1, this.vp.x, this.vp.y]));
    ctx.fillStyle = this.grain;
    ctx.fillRect(this.vp.x, this.vp.y, this.layout.width * this.s, this.layout.height * this.s);
    ctx.restore();
  }

  rules(
    b: Block,
    {
      alpha = 1,
      base,
      colors,
      mode,
    }: {
      alpha?: number;
      base?: string;
      colors?: [string, string];
      mode?: GlobalCompositeOperation;
    } = {},
  ): void {
    const win = this.window(b);
    if (!win) return;
    const [r0, r1, c0, c1] = win;
    const { ctx } = this;
    const dpr = this.vp.dpr;
    const rect = this.blockRect(b);
    const k = this.opt.strongEvery;
    const [fineHex, strongHex] = colors ?? [base ?? this.c.rule_fine, base ?? this.c.rule_strong];
    const fine = rgba(fineHex, alpha);
    const strong = rgba(strongHex, alpha);
    ctx.save();
    if (mode) ctx.globalCompositeOperation = mode;
    const thin = 1 / dpr;
    const thick = Math.max(thin, this.snap(1));
    const line = (pos: number, vertical: boolean, isStrong: boolean) => {
      const w = isStrong ? thick : thin;
      const wDev = Math.max(1, Math.round(w * dpr));
      const start = (Math.round(pos * dpr) - Math.floor(wDev / 2)) / dpr;
      ctx.fillStyle = isStrong ? strong : fine;
      if (vertical) ctx.fillRect(start, rect.y, w, rect.h + thin);
      else ctx.fillRect(rect.x, start, rect.w + thin, w);
    };
    for (const strongPass of [false, true]) {
      for (let i = c0; i <= c1; i++) {
        const n = boundaryCount(i, b.cols, b.colsReversed);
        const isStrong = k > 0 && n % k === 0 && n > 0 && n < b.cols;
        if (isStrong === strongPass) line(rect.x + i * this.s, true, isStrong);
      }
      for (let i = r0; i <= r1; i++) {
        const n = boundaryCount(i, b.rows, b.rowsReversed);
        const isStrong = k > 0 && n % k === 0 && n > 0 && n < b.rows;
        if (isStrong === strongPass) line(rect.y + i * this.s, false, isStrong);
      }
    }
    ctx.restore();
  }

  gridCells(b: Block, grid: Grid, style: CellStyle): void {
    this.rules(b);
    const win = this.window(b);
    if (!win) return;
    const [r0, r1, c0, c1] = win;
    const { ctx } = this;
    const s = this.s;
    ctx.save();
    ctx.fillStyle = this.c.ink;
    ctx.strokeStyle = this.c.ink;
    if (style === "mark") {
      ctx.lineWidth = Math.max(1, s * MARK_WIDTH);
      ctx.lineCap = "round";
    } else if (style === "numeral") {
      ctx.font = `500 ${String(s * NUMERAL_SIZE)}px "${this.theme.fonts.numerals}"`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
    }
    // The numeral in a cell: the shaft for the threading and tie-up, otherwise the column.
    const numeral = (r: number, c: number) =>
      b.area === "threading" || b.area === "tieup" ? b.rowIndex(r) + 1 : c + 1;
    if (style === "ink") ctx.beginPath();
    for (let r = r0; r < r1; r++) {
      for (let c = c0; c < c1; c++) {
        if (!grid.cells[r * grid.cols + c]) continue;
        const rect = this.cellRect(b, r, c);
        if (style === "ink") {
          const inset = s * INK_INSET;
          ctx.roundRect(
            rect.x + inset,
            rect.y + inset,
            s - 2 * inset,
            s - 2 * inset,
            s * INK_RADIUS,
          );
        } else if (style === "dot") {
          ctx.beginPath();
          ctx.arc(rect.x + s / 2, rect.y + s / 2, (s * DOT_DIAMETER) / 2, 0, 2 * Math.PI);
          ctx.fill();
        } else if (style === "mark") {
          const m = s * MARK_INSET;
          ctx.beginPath();
          ctx.moveTo(rect.x + m, rect.y + s - m);
          ctx.lineTo(rect.x + s - m, rect.y + m);
          ctx.stroke();
        } else {
          ctx.fillText(String(numeral(r, c)), rect.x + s / 2, rect.y + s / 2);
        }
      }
    }
    if (style === "ink") ctx.fill();
    ctx.restore();
  }

  /** The cloth, one image pixel per cell (ink and color), drawn without smoothing. */
  clothImage(mode: "ink" | "color"): Canvas {
    const key = mode === "ink" ? `ink:${this.inkCloth().name}` : `color:${this.theme.name}`;
    const cached = this.picture.cache.get(key);
    if (cached) return cached;
    const v = this.picture.view;
    const { rows, cols, cells } = v.drawdown;
    const canvas = makeCanvas(Math.max(1, cols), Math.max(1, rows));
    const ctx = context2d(canvas);
    const image = ctx.createImageData(Math.max(1, cols), Math.max(1, rows));
    const data = image.data;
    const ink = rgb(this.inkCloth().colors.ink);
    const palette = v.palette.map((p) => rgb(p.hex));
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const i = r * cols + c;
        const up = cells[i] === 1;
        let color: RGB | null;
        if (mode === "ink") color = up ? ink : null;
        else color = palette[(up ? v.warp_colors[c] : v.weft_colors[r]) ?? 0] ?? null;
        if (!color) continue;
        data[i * 4] = color[0];
        data[i * 4 + 1] = color[1];
        data[i * 4 + 2] = color[2];
        data[i * 4 + 3] = 255;
      }
    }
    ctx.putImageData(image, 0, 0);
    this.picture.cache.set(key, canvas);
    return canvas;
  }

  drawdown(b: Block): void {
    const win = this.window(b);
    if (!win) return;
    const [r0, r1, c0, c1] = win;
    const k = Math.round(this.s * this.vp.dpr);
    const mode = this.opt.drawdown;
    if (mode === "thread" && k >= MIN_THREAD_PIXELS) {
      this.threadDrawdown(b, win, Math.min(k, MAX_THREAD_PIXELS));
      this.clothEdge(b);
      return;
    }
    const { ctx } = this;
    const [ox, oy] = this.blockOrigin(b);
    const s = this.s;
    const cloth = this.inkCloth();
    if (mode === "ink") {
      if (cloth !== this.theme) {
        // Black and white cloth is dark on light in every theme (DECISIONS 2026-12-17).
        ctx.fillStyle = cloth.colors.paper;
        ctx.fillRect(ox + c0 * s, oy + r0 * s, (c1 - c0) * s, (r1 - r0) * s);
      }
      this.rules(b, { colors: [cloth.colors.rule_fine, cloth.colors.rule_strong] });
    }
    const image = this.clothImage(mode === "ink" ? "ink" : "color");
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(
      image,
      c0,
      r0,
      c1 - c0,
      r1 - r0,
      ox + c0 * s,
      oy + r0 * s,
      (c1 - c0) * s,
      (r1 - r0) * s,
    );
    ctx.restore();
    if (mode === "ink") {
      this.inkRules(b, cloth);
    } else {
      if (s >= MIN_CELL_FOR_CLOTH_RULES) {
        // Paper-colored hairlines on cloth that contrasts with the paper, then the usual
        // rules on cloth close to the paper color (ui/render.py).
        this.rules(b, { alpha: 0.22, base: this.c.paper });
        this.rules(b, { mode: this.towardInk() });
      }
      this.clothEdge(b);
    }
  }

  /** Darken on light paper, lighten on dark paper. */
  towardInk(): GlobalCompositeOperation {
    return relativeLuminance(this.c.ink) < relativeLuminance(this.c.paper) ? "darken" : "lighten";
  }

  /**
   * The theme the Black and white cloth is drawn in: this one when its ink is dark, else
   * Light, so raised warp is always dark on light, as in Color with the default colors.
   */
  inkCloth(): ThemeData {
    const { ink, paper } = this.c;
    return relativeLuminance(ink) < relativeLuminance(paper) ? this.theme : THEMES.light;
  }

  inkRules(b: Block, cloth: ThemeData): void {
    const [fineT, strongT] = cloth.ink_rule_mix as [number, number];
    const { ink, paper } = cloth.colors;
    const darkInk = relativeLuminance(ink) < relativeLuminance(paper);
    this.rules(b, {
      colors: [mix(ink, paper, fineT), mix(ink, paper, strongT)],
      mode: darkInk ? "lighten" : "darken",
    });
  }

  clothEdge(b: Block): void {
    if (!this.window(b)) return;
    const rect = this.blockRect(b);
    const t = 1 / this.vp.dpr;
    const { ctx } = this;
    ctx.save();
    ctx.fillStyle = this.c.rule_strong;
    const left = rect.x - t;
    const top = rect.y - t;
    ctx.fillRect(left, top, rect.w + 2 * t, t);
    ctx.fillRect(left, rect.y + rect.h, rect.w + 2 * t, t);
    ctx.fillRect(left, top, t, rect.h + 2 * t);
    ctx.fillRect(rect.x + rect.w, top, t, rect.h + 2 * t);
    ctx.restore();
  }

  /** One k x k tile per (thread on top, warp color, weft color): its pixels. */
  threadTile(warpOnTop: boolean, warp: number, weft: number, k: number): Uint8ClampedArray {
    const key = `${String(k)}:${warpOnTop ? "w" : "f"}:${String(warp)}:${String(weft)}`;
    const tiles = this.picture.threadTiles;
    const cached = tiles.get(key);
    if (cached) return cached;
    const palette = this.picture.view.palette;
    const wc = rgb(palette[warp]?.hex ?? "#000000");
    const fc = rgb(palette[weft]?.hex ?? "#000000");
    const data = new Uint8ClampedArray(k * k * 4);
    const half = THREAD_WIDTH / 2;
    const t = (i: number) => (i + 0.5) / k - 0.5;
    const across = (i: number) => 1 - THREAD_EDGE_SHADE * Math.min(1, Math.abs(t(i)) / half) ** 2;
    const along = (i: number) => 1 - THREAD_END_SHADE * (2 * Math.abs(t(i))) ** 4;
    const on = (i: number) => Math.abs(t(i)) <= half;
    for (let y = 0; y < k; y++) {
      for (let x = 0; x < k; x++) {
        // A warp on top runs down the cell (across x, along y); a weft the other way.
        const onTop = warpOnTop ? on(x) : on(y);
        const shade = warpOnTop ? along(y) * across(x) : across(y) * along(x);
        const top = warpOnTop ? wc : fc;
        const under = warpOnTop ? fc : wc;
        const o = (y * k + x) * 4;
        for (let ch = 0; ch < 3; ch++) {
          const value = onTop ? (top[ch] ?? 0) * shade : (under[ch] ?? 0) * THREAD_GAP_SHADE;
          data[o + ch] = Math.max(0, Math.min(255, Math.floor(value)));
        }
        data[o + 3] = 255;
      }
    }
    tiles.set(key, data);
    return data;
  }

  /**
   * A block of the thread cloth, ``n`` x ``n`` cells at ``k`` image pixels a cell, built
   * once from the tiles' pixels and kept (the most recently used, within a budget).
   */
  threadChunk(k: number, ci: number, cj: number): Canvas {
    const chunks = this.picture.threadChunks;
    const key = chunkKey(k, ci, cj);
    const cached = chunks.get(key);
    if (cached) {
      chunks.delete(key);
      chunks.set(key, cached);
      return cached;
    }
    const n = chunkCells(k);
    const v = this.picture.view;
    const { rows, cols, cells } = v.drawdown;
    const c0 = ci * n;
    const r0 = cj * n;
    const nc = Math.min(n, cols - c0);
    const nr = Math.min(n, rows - r0);
    const width = nc * k;
    const canvas = makeCanvas(width, nr * k);
    const ctx = context2d(canvas);
    const image = ctx.createImageData(width, nr * k);
    // Whole pixels at a time; tiles looked up by number, not by name, per cell.
    const data = new Uint32Array(image.data.buffer);
    const colors = v.palette.length;
    const tiles: (Uint32Array | undefined)[] = [];
    for (let r = 0; r < nr; r++) {
      const weft = v.weft_colors[r0 + r] ?? 0;
      for (let c = 0; c < nc; c++) {
        const up = cells[(r0 + r) * cols + c0 + c] === 1;
        const warp = v.warp_colors[c0 + c] ?? 0;
        const index = ((warp * colors + weft) << 1) | (up ? 1 : 0);
        let tile = tiles[index];
        if (!tile) {
          tile = new Uint32Array(this.threadTile(up, warp, weft, k).buffer);
          tiles[index] = tile;
        }
        let at = r * k * width + c * k;
        for (let y = 0, from = 0; y < k; y++, at += width) {
          for (let x = 0; x < k; x++, from++) data[at + x] = tile[from] ?? 0;
        }
      }
    }
    ctx.putImageData(image, 0, 0);
    chunks.set(key, canvas);
    // The least recently used go first, so memory stays bounded at any zoom.
    let pixels = 0;
    for (const chunk of chunks.values()) pixels += chunk.width * chunk.height;
    // Never those on screen now, however large the screen.
    for (const [old, chunk] of chunks) {
      if (pixels <= THREAD_CHUNK_BUDGET) break;
      if (this.onScreen.has(old)) continue;
      pixels -= chunk.width * chunk.height;
      chunks.delete(old);
    }
    return canvas;
  }

  /**
   * Blocks already made at another size that together cover block (ci, cj) at size
   * ``k``, the nearest size first; null if no size covers all of it.
   */
  threadStandIn(k: number, ci: number, cj: number): [number, number, number][] | null {
    const chunks = this.picture.threadChunks;
    const { rows, cols } = this.picture.view.drawdown;
    const n = chunkCells(k);
    const c1 = Math.min(cols, (ci + 1) * n) - 1;
    const r1 = Math.min(rows, (cj + 1) * n) - 1;
    const others = THREAD_LEVELS.filter((level) => level !== k).sort(
      (a, b) => Math.abs(Math.log(a / k)) - Math.abs(Math.log(b / k)),
    );
    for (const level of others) {
      const m = chunkCells(level);
      const found: [number, number, number][] = [];
      let all = true;
      for (let y = Math.floor((cj * n) / m); all && y <= Math.floor(r1 / m); y++) {
        for (let x = Math.floor((ci * n) / m); x <= Math.floor(c1 / m); x++) {
          if (!chunks.has(chunkKey(level, x, y))) {
            all = false;
            break;
          }
          found.push([level, x, y]);
        }
      }
      if (all) return found;
    }
    return null;
  }

  /** Draws block (ci, cj) made at size ``k``, scaled to the zoom, on device pixels. */
  drawChunk(b: Block, chunk: Canvas, k: number, ci: number, cj: number): void {
    const n = chunkCells(k);
    const [ox, oy] = this.blockOrigin(b);
    const s = this.s;
    const x0 = this.snap(ox + ci * n * s);
    const y0 = this.snap(oy + cj * n * s);
    const x1 = this.snap(ox + (ci * n + chunk.width / k) * s);
    const y1 = this.snap(oy + (cj * n + chunk.height / k) * s);
    this.ctx.drawImage(chunk, x0, y0, x1 - x0, y1 - y0);
  }

  /**
   * The thread cloth: drawn from blocks of cells made at one of a few fixed sizes and
   * scaled to the zoom, so pinching and panning draw a handful of images, never one a
   * cell. While zooming, blocks not yet made at the new size show the nearest size
   * already made, scaled, and are made over the next frames, a few milliseconds' worth
   * each (MOBILE-SPEC section 10, the repaint budget).
   */
  threadDrawdown(b: Block, win: [number, number, number, number], k: number): void {
    const [r0, r1, c0, c1] = win;
    const level = threadLevel(k);
    const n = chunkCells(level);
    const chunks = this.picture.threadChunks;
    const { ctx } = this;
    const began = performance.now();
    // The first time, all of it is made at once (the thread drawdown as first shown).
    const first = chunks.size === 0;
    for (let cj = Math.floor(r0 / n); cj * n < r1; cj++) {
      for (let ci = Math.floor(c0 / n); ci * n < c1; ci++)
        this.onScreen.add(chunkKey(level, ci, cj));
    }
    const ready: [Canvas, number, number][] = [];
    const standIns: [number, number, number][] = [];
    const flat: [number, number][] = [];
    for (let cj = Math.floor(r0 / n); cj * n < r1; cj++) {
      for (let ci = Math.floor(c0 / n); ci * n < c1; ci++) {
        const late = !first && performance.now() - began > THREAD_BUILD_MS;
        if (late && !chunks.has(chunkKey(level, ci, cj))) {
          // Another size, scaled, or else the plain color cloth, until it is made.
          const standIn = this.threadStandIn(level, ci, cj);
          if (standIn) standIns.push(...standIn);
          else flat.push([ci, cj]);
          this.incomplete = true;
          continue;
        }
        ready.push([this.threadChunk(level, ci, cj), ci, cj]);
      }
    }
    ctx.save();
    if (flat.length > 0) {
      const image = this.clothImage("color");
      const [ox, oy] = this.blockOrigin(b);
      const s = this.s;
      const { rows, cols } = this.picture.view.drawdown;
      ctx.imageSmoothingEnabled = false;
      for (const [ci, cj] of flat) {
        const w = Math.min(n, cols - ci * n);
        const h = Math.min(n, rows - cj * n);
        ctx.drawImage(image, ci * n, cj * n, w, h, ox + ci * n * s, oy + cj * n * s, w * s, h * s);
      }
    }
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    for (const [other, x, y] of standIns) {
      const chunk = chunks.get(chunkKey(other, x, y));
      if (chunk) this.drawChunk(b, chunk, other, x, y);
    }
    for (const [chunk, ci, cj] of ready) this.drawChunk(b, chunk, level, ci, cj);
    ctx.restore();
  }

  swatches(b: Block, colors: number[], vertical: boolean): void {
    const win = this.window(b);
    if (!win) return;
    const [r0, r1, c0, c1] = win;
    const { ctx } = this;
    const s = this.s;
    const palette = this.picture.view.palette;
    ctx.save();
    ctx.strokeStyle = rgba(this.c.ink_soft, 0.55);
    ctx.lineWidth = 1 / this.vp.dpr;
    const from = vertical ? c0 : r0;
    const to = vertical ? c1 : r1;
    for (let i = from; i < to; i++) {
      const base = rgb(palette[colors[i] ?? 0]?.hex ?? "#000000");
      const rect = vertical ? this.cellRect(b, 0, i) : this.cellRect(b, i, 0);
      const across = s * SWATCH_ACROSS;
      const along = s * SWATCH_ALONG;
      const cx = rect.x + s / 2;
      const cy = rect.y + s / 2;
      const [w, h] = vertical ? [across, along] : [along, across];
      const grad = vertical
        ? ctx.createLinearGradient(cx - across / 2, 0, cx + across / 2, 0)
        : ctx.createLinearGradient(0, cy - across / 2, 0, cy + across / 2);
      grad.addColorStop(0, rgba(hexOf(darker(base, 112))));
      grad.addColorStop(0.45, rgba(hexOf(lighter(base, 108))));
      grad.addColorStop(1, rgba(hexOf(darker(base, 118))));
      ctx.beginPath();
      ctx.roundRect(cx - w / 2, cy - h / 2, w, h, across / 2);
      ctx.fillStyle = grad;
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
  }

  /** The numbers beside the grids (see ``placeNumbers``). */
  numbers(): void {
    const { ctx } = this;
    const s = this.s;
    // The desktop's size at Normal text. Larger text sizes grow the numbers, but never
    // past what fits in a cell.
    const base = Math.min(13, Math.max(8, s * 0.62));
    const t = this.opt.textScale ?? 1;
    const size = t > 1 ? Math.max(base, Math.min(13 * t, s * 0.62 * t, s * 0.85)) : base;
    const placed = placeNumbers(this.layout, this.opt, this.vp, size);
    ctx.save();
    const line = 1 / this.vp.dpr;
    for (const band of placed.bands) {
      ctx.fillStyle = this.c.paper;
      ctx.fillRect(band.x, band.y, band.w, band.h);
      // A fine rule where the band meets the grid it covers.
      ctx.fillStyle = this.c.rule_strong;
      if (band.edge === "left") ctx.fillRect(band.x + band.w - line, band.y, line, band.h);
      if (band.edge === "right") ctx.fillRect(band.x, band.y, line, band.h);
      if (band.edge === "top") ctx.fillRect(band.x, band.y + band.h - line, band.w, line);
      if (band.edge === "bottom") ctx.fillRect(band.x, band.y, band.w, line);
    }
    ctx.font = `400 ${String(size)}px "${this.theme.fonts.numerals}"`;
    ctx.textBaseline = "middle";
    ctx.fillStyle = this.c.ink_soft;
    for (const label of placed.labels) {
      ctx.textAlign = label.align;
      ctx.fillText(label.text, label.x, label.y);
    }
    // Where a pinned row of numbers crosses a pinned column of them: plain paper.
    ctx.fillStyle = this.c.paper;
    for (const c of placed.corners) ctx.fillRect(c.x, c.y, c.w, c.h);
    ctx.restore();
  }
}

export interface NumberBand {
  x: number;
  y: number;
  w: number;
  h: number;
  /** The canvas edge the band is pinned to. */
  edge: "left" | "right" | "top" | "bottom";
}

export interface NumberLabel {
  text: string;
  x: number;
  y: number;
  align: "left" | "right" | "center";
  area: "shaft_numbers" | "pick_numbers" | "end_numbers" | "right_numbers";
}

/**
 * Where the end, shaft, pick and treadle numbers go. Where the draft runs off the canvas
 * they are pinned to its edges, like a spreadsheet's frozen headers, on a band of paper
 * just wide enough for them, over the grid, so they stay in sight at any scroll and zoom
 * (DECISIONS 2026-12-16). Where their own place is on the canvas they are drawn there,
 * as on the desktop.
 */
export function placeNumbers(
  layout: Layout,
  opt: Pick<RenderOptions, "cell" | "strongEvery">,
  vp: Viewport,
  fontSize: number,
): { bands: NumberBand[]; corners: Omit<NumberBand, "edge">[]; labels: NumberLabel[] } {
  const out = {
    bands: [] as NumberBand[],
    corners: [] as Omit<NumberBand, "edge">[],
    labels: [] as NumberLabel[],
  };
  const {
    shaft_numbers: shafts,
    right_numbers: right,
    end_numbers: ends,
    pick_numbers: picks,
  } = layout.blocks;
  if (!shafts || !right || !ends || !picks) return out;
  const s = opt.cell;
  const k = Math.max(1, opt.strongEvery);
  const W = vp.width;
  const H = vp.height;
  const PAD = 4;
  const snap = (v: number) => Math.round(v * vp.dpr) / vp.dpr;
  const origin = (b: Block) => ({ x: snap(vp.x + b.x * s), y: snap(vp.y + b.y * s) });
  /** How far a box at [at, at + size] moves to stay within [0, length]. */
  const pin = (at: number, size: number, length: number) =>
    Math.min(Math.max(at, 0), Math.max(0, length - size)) - at;
  // The widest number in a band (numerals are about 0.6 em wide), and the height of one.
  const textWidth = (count: number) => String(count).length * 0.62 * fontSize;
  const textHeight = fontSize * 1.3;
  /** The part of a box on the canvas, or null. */
  const onCanvas = (x: number, y: number, w: number, h: number) => {
    const x0 = Math.max(0, x);
    const y0 = Math.max(0, y);
    const x1 = Math.min(W, x + w);
    const y1 = Math.min(H, y + h);
    return x1 > x0 && y1 > y0 ? { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } : null;
  };
  const rowsOn = (b: Block, each: (r: number, y: number) => void) => {
    const oy = origin(b).y;
    const r0 = Math.max(0, Math.floor(-oy / s) - 1);
    const r1 = Math.min(b.rows, Math.ceil((H - oy) / s) + 1);
    for (let r = r0; r < r1; r++) each(r, oy + r * s);
  };
  const colsOn = (b: Block, each: (c: number, x: number) => void) => {
    const ox = origin(b).x;
    const c0 = Math.max(0, Math.floor(-ox / s) - 1);
    const c1 = Math.min(b.cols, Math.ceil((W - ox) / s) + 1);
    for (let c = c0; c < c1; c++) each(c, ox + c * s);
  };

  // Shaft numbers (right-aligned, left of the threading) and pick numbers (left-aligned,
  // right of the weft colors): columns, pinned to the left or right edge.
  const columns: { x: number; w: number }[] = [];
  const column = (b: Block, area: "shaft_numbers" | "pick_numbers") => {
    const o = origin(b);
    const shaft = area === "shaft_numbers";
    const anchor = shaft ? o.x + 1.7 * s : o.x + 0.25 * s;
    const w = textWidth(shaft ? (layout.blocks.threading?.rows ?? b.rows) : b.rows) + 2 * PAD;
    const left = shaft ? anchor + PAD - w : anchor - PAD;
    const dx = pin(left, w, W);
    if (dx !== 0) {
      const band = onCanvas(left + dx, o.y, w, b.rows * s);
      if (band) {
        out.bands.push({ ...band, edge: dx > 0 ? "left" : "right" });
        columns.push({ x: band.x, w: band.w });
      }
    }
    rowsOn(b, (r, y) => {
      const n = b.rowIndex(r);
      if (!shaft && n !== 0 && (n + 1) % k !== 0) return;
      out.labels.push({
        text: String(n + 1),
        x: anchor + dx,
        y: y + s / 2,
        align: shaft ? "right" : "left",
        area,
      });
    });
  };
  column(shafts, "shaft_numbers");
  column(picks, "pick_numbers");

  // End numbers (beside the warp colors) and treadle or shaft numbers over the tie-up or
  // liftplan: rows, pinned to the top or bottom edge, over the columns.
  const row = (b: Block, area: "end_numbers" | "right_numbers") => {
    const o = origin(b);
    const h = textHeight + PAD;
    const center = o.y + s / 2;
    const top = center - h / 2;
    const dy = pin(top, h, H);
    if (dy !== 0) {
      const band = onCanvas(o.x, top + dy, b.cols * s, h);
      if (band) {
        out.bands.push({ ...band, edge: dy > 0 ? "top" : "bottom" });
        for (const c of columns) {
          const corner = onCanvas(c.x, band.y, c.w, band.h);
          if (corner) out.corners.push(corner);
        }
      }
    }
    colsOn(b, (c, x) => {
      const n = area === "end_numbers" ? b.colIndex(c) : c;
      if (area === "end_numbers" && n !== 0 && (n + 1) % k !== 0) return;
      out.labels.push({ text: String(n + 1), x: x + s / 2, y: center + dy, align: "center", area });
    });
  };
  row(right, "right_numbers");
  row(ends, "end_numbers");
  return out;
}

function hexOf(color: RGB): string {
  return "#" + color.map((c) => c.toString(16).padStart(2, "0")).join("");
}
