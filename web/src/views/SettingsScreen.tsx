// Settings (MOBILE-SPEC sections 5, 5.1 and 6): colors, drafting layout, text size,
// and the loom companion's keys, pedals and end-of-repeat signals.
import { useLayoutEffect, useState } from "preact/hooks";
import type { CustomConvention } from "../bridge/types";
import {
  DEFAULT_KEYS,
  updateSettings,
  type CompanionSettings,
  type LayoutChoice,
  type Settings,
  type TextSize,
  type ThemeChoice,
} from "../settings";

const THEMES: [ThemeChoice, string][] = [
  ["system", "Same as this device"],
  ["light", "Light"],
  ["dark", "Evening"],
];
const LAYOUTS: [LayoutChoice, string][] = [
  ["american", "American"],
  ["european", "European"],
  ["custom", "Custom"],
];
const SIZES: [TextSize, string][] = [
  ["normal", "Normal"],
  ["large", "Large"],
  ["larger", "Larger"],
];

function Choices<T extends string>(props: {
  legend: string;
  choices: [T, string][];
  value: T;
  onChoose: (value: T) => void;
}) {
  return (
    <fieldset class="group">
      <legend>{props.legend}</legend>
      <div class="choices">
        {props.choices.map(([value, label]) => (
          <button
            key={value}
            type="button"
            class="button"
            aria-pressed={props.value === value}
            onClick={() => {
              props.onChoose(value);
            }}
          >
            {label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

const KEY_NAMES: Record<string, string> = {
  " ": "Space",
  Enter: "Enter",
  ArrowRight: "Right arrow",
  ArrowLeft: "Left arrow",
  ArrowUp: "Up arrow",
  ArrowDown: "Down arrow",
  PageUp: "Page Up",
  PageDown: "Page Down",
  Backspace: "Backspace",
};

/** A key as people name it: "Page Down", "Space", "B". */
export function keyName(key: string): string {
  return KEY_NAMES[key] ?? (key.length === 1 ? key.toUpperCase() : key);
}

type Direction = "next" | "previous";

/** The companion's keys and pedals: listed, added by pressing them, reset. */
function Keys({ companion }: { companion: CompanionSettings }) {
  const [listening, setListening] = useState<Direction | null>(null);
  // Before the "Press the key" message is drawn, so a key pressed as soon as it shows counts.
  useLayoutEffect(() => {
    if (!listening) return;
    const down = (event: KeyboardEvent) => {
      // Tab moves on as usual, so the question can always be left without a mouse.
      if (event.key === "Tab" || ["Control", "Alt", "Shift", "Meta"].includes(event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      if (event.key !== "Escape") {
        const other: Direction = listening === "next" ? "previous" : "next";
        updateSettings({
          companion: {
            ...companion,
            [listening]: [...companion[listening].filter((k) => k !== event.key), event.key],
            [other]: companion[other].filter((k) => k !== event.key),
          },
        });
      }
      setListening(null);
    };
    window.addEventListener("keydown", down, { capture: true });
    return () => {
      window.removeEventListener("keydown", down, { capture: true });
    };
  }, [listening, companion]);

  const row = (direction: Direction, label: string) => (
    <div class="key-row">
      <p>
        <strong>{label}:</strong>{" "}
        {companion[direction].length > 0 ? companion[direction].map(keyName).join(", ") : "none"}
      </p>
      {listening === direction ? (
        <div class="choices">
          <p role="status" class="listening">
            Press the key or pedal now.
          </p>
          <button
            class="button"
            type="button"
            onClick={() => {
              setListening(null);
            }}
          >
            Cancel
          </button>
        </div>
      ) : (
        <button
          class="button"
          type="button"
          aria-label={`Add a key for ${label.toLowerCase()}`}
          onClick={() => {
            setListening(direction);
          }}
        >
          Add a key
        </button>
      )}
    </div>
  );

  return (
    <>
      <p class="secondary">
        Keyboards and page-turner pedals step through the draft at the loom. Most pedals send Page
        Down and Page Up, or the arrow keys.
      </p>
      {row("next", "Next")}
      {row("previous", "Previous")}
      <button
        class="button"
        type="button"
        onClick={() => {
          setListening(null);
          updateSettings({ companion: { ...companion, ...DEFAULT_KEYS } });
        }}
      >
        Reset keys
      </button>
    </>
  );
}

export function SettingsScreen({
  settings,
  backLabel = "Library",
  onBack,
}: {
  settings: Settings;
  /** Where the back button goes: "Library", or "Draft" when opened from a draft. */
  backLabel?: string;
  onBack: () => void;
}) {
  const custom = settings.custom;
  const setCustom = (change: Partial<CustomConvention>) => {
    updateSettings({ custom: { ...custom, ...change } });
  };
  const check = (label: string, checked: boolean, change: (value: boolean) => void) => (
    <label class="check">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => {
          change(event.currentTarget.checked);
        }}
      />
      {label}
    </label>
  );
  return (
    <div class="screen">
      <header class="top-bar">
        <button class="button" type="button" onClick={onBack}>
          {backLabel}
        </button>
        <h1 class="title">Settings</h1>
      </header>
      <main class="content">
        <Choices
          legend="Colors"
          choices={THEMES}
          value={settings.theme}
          onChoose={(theme) => {
            updateSettings({ theme });
          }}
        />
        <Choices
          legend="Drafting layout"
          choices={LAYOUTS}
          value={settings.layout}
          onChoose={(layout) => {
            updateSettings({ layout });
          }}
        />
        {settings.layout === "custom" && (
          <fieldset class="group">
            <legend>Custom layout</legend>
            {check("Threading below the drawdown", !custom.threading_above, (v) => {
              setCustom({ threading_above: !v });
            })}
            {check("End 1 on the left", !custom.end1_right, (v) => {
              setCustom({ end1_right: !v });
            })}
            {check("Treadling read bottom up", !custom.picks_top_down, (v) => {
              setCustom({ picks_top_down: !v });
            })}
            {check("Filled cell means the shaft sinks", custom.filled_means === "sinking", (v) => {
              setCustom({ filled_means: v ? "sinking" : "rising" });
            })}
          </fieldset>
        )}
        <Choices
          legend="Text size"
          choices={SIZES}
          value={settings.textSize}
          onChoose={(textSize) => {
            updateSettings({ textSize });
          }}
        />
        <fieldset class="group">
          <legend>At the loom</legend>
          <Keys companion={settings.companion} />
          {check("Sound at the end of each repeat", settings.companion.sound, (sound) => {
            updateSettings({ companion: { ...settings.companion, sound } });
          })}
          {check(
            "Vibrate at the end of each repeat (Android)",
            settings.companion.vibrate,
            (vibrate) => {
              updateSettings({ companion: { ...settings.companion, vibrate } });
            },
          )}
        </fieldset>
      </main>
    </div>
  );
}
