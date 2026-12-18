// Settings (MOBILE-SPEC sections 5 and 5.1): colors, drafting layout, text size.
import type { CustomConvention } from "../bridge/types";
import {
  updateSettings,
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

export function SettingsScreen({ settings, onBack }: { settings: Settings; onBack: () => void }) {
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
          Library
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
      </main>
    </div>
  );
}
