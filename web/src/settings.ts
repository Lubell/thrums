// The viewer's settings, remembered on this device (MOBILE-SPEC sections 5 and 5.1).
import { useEffect, useState } from "preact/hooks";
import type { CustomConvention } from "./bridge/types";
import type { Convention } from "./library";
import type { DrawdownMode } from "./render/paint";

export type ThemeChoice = "system" | "light" | "dark";
export type TextSize = "normal" | "large" | "larger";
export type LayoutChoice = "american" | "european" | "custom";

export interface Settings {
  theme: ThemeChoice;
  layout: LayoutChoice;
  custom: CustomConvention;
  drawdown: DrawdownMode;
  textSize: TextSize;
}

/** The desktop's Text Size steps (thrums/app/settings.py TEXT_SIZES). */
export const TEXT_SCALES: Record<TextSize, number> = { normal: 1, large: 1.25, larger: 1.5 };

export const DEFAULTS: Settings = {
  theme: "system",
  layout: "american",
  custom: { threading_above: true, end1_right: true, picks_top_down: true, filled_means: "rising" },
  drawdown: "ink",
  textSize: "normal",
};

const KEY = "thrums.settings";

function valid(value: unknown): Partial<Settings> {
  if (!value || typeof value !== "object") return {};
  const v = value as Record<string, unknown>;
  const out: Partial<Settings> = {};
  if (v.theme === "system" || v.theme === "light" || v.theme === "dark") out.theme = v.theme;
  if (v.layout === "american" || v.layout === "european" || v.layout === "custom")
    out.layout = v.layout;
  if (v.drawdown === "ink" || v.drawdown === "color" || v.drawdown === "thread")
    out.drawdown = v.drawdown;
  if (v.textSize === "normal" || v.textSize === "large" || v.textSize === "larger")
    out.textSize = v.textSize;
  const c = v.custom as Record<string, unknown> | undefined;
  if (
    c &&
    typeof c.threading_above === "boolean" &&
    typeof c.end1_right === "boolean" &&
    typeof c.picks_top_down === "boolean" &&
    (c.filled_means === "rising" || c.filled_means === "sinking")
  ) {
    out.custom = c as unknown as CustomConvention;
  }
  return out;
}

export function loadSettings(): Settings {
  try {
    return { ...DEFAULTS, ...valid(JSON.parse(localStorage.getItem(KEY) ?? "null")) };
  } catch {
    return { ...DEFAULTS };
  }
}

export function saveSettings(settings: Settings): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(settings));
  } catch {
    // Private browsing or full storage: the settings last until the page closes.
  }
}

export function conventionOf(settings: Settings): Convention {
  return settings.layout === "custom" ? settings.custom : settings.layout;
}

const listeners = new Set<(s: Settings) => void>();
let current = loadSettings();

export function getSettings(): Settings {
  return current;
}

export function updateSettings(change: Partial<Settings>): void {
  current = { ...current, ...change };
  saveSettings(current);
  for (const listener of listeners) listener(current);
}

export function useSettings(): Settings {
  const [settings, setSettings] = useState(current);
  useEffect(() => {
    listeners.add(setSettings);
    return () => {
      listeners.delete(setSettings);
    };
  }, []);
  return settings;
}
