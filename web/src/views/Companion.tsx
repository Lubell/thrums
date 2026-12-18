// The loom companion (MOBILE-SPEC section 6, stage M3): follow a draft at the loom, one
// pick (or, when threading, one end or a group of ends) at a time. It works from the
// draft's cached view, so it never waits for Python, keeps the screen awake, steps with
// big buttons, keys and page-turner pedals, and remembers where the weaver is.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import type { PaletteEntry, View } from "../bridge/types";
import {
  clampPosition,
  endInfo,
  endsRepeat,
  groupEnds,
  listOf,
  move,
  pickInfo,
  type CompanionMode,
  type Position,
} from "../companion/model";
import { leaveCompanion, loadPosition, positionKey, savePosition } from "../companion/position";
import { endSignal, useWakeLock } from "../companion/device";
import type { DraftEntry, Library } from "../library";
import { conventionKey } from "../library";
import { clothHasColor, pictureOf, type Picture, type ThemeData } from "../render/paint";
import { DEFAULT_CELL, follow, type Size, type View2D } from "../render/viewport";
import { conventionOf, TEXT_SCALES, updateSettings, type Settings } from "../settings";
import { DraftCanvas } from "./DraftCanvas";

export interface CompanionProps {
  library: Library;
  entry: DraftEntry;
  settings: Settings;
  theme: ThemeData;
  /** Back to the draft (the viewer). */
  onBack: () => void;
  onSettings: () => void;
}

type Status = { kind: "opening" } | { kind: "shown" } | { kind: "problem"; message: string };

function colorName(palette: PaletteEntry[], index: number): string {
  const entry = palette[index];
  return entry?.name ?? `Color ${String(index + 1)}`;
}

function plural(n: number, one: string, many: string): string {
  return n === 1 ? one : many;
}

/** What to do at this pick, in words: "Treadle 3", "Lift shafts 1 and 2". */
export function pickWords(view: View, pick: number): { big: string; small: string | null } {
  const info = pickInfo(view, pick);
  const verb = info.motion === "rise" ? "Lift" : "Lower";
  const shafts =
    info.shafts.length > 0
      ? `${verb} ${plural(info.shafts.length, "shaft", "shafts")} ${listOf(info.shafts)}`
      : "No shafts move";
  if (view.liftplan) return { big: shafts, small: null };
  const treadles =
    info.treadles.length > 0
      ? `${plural(info.treadles.length, "Treadle", "Treadles")} ${listOf(info.treadles)}`
      : "No treadle";
  return { big: treadles, small: info.treadles.length > 0 ? shafts : null };
}

function Swatch({ hex }: { hex: string }) {
  // The draft's own color: data, not a theme color.
  return <span class="swatch" style={{ background: hex }} aria-hidden="true" />;
}

/** A second tap on Previous or Next sooner than this after the last is taken as a slip. */
export const TAP_REPEAT_MS = 400;
/** A second key or pedal press in the same direction sooner than this is taken as a
 * bounce (cheap pedals send one press as two). */
export const KEY_REPEAT_MS = 250;

export function Companion(props: CompanionProps) {
  const { library, entry, settings, theme, onBack, onSettings } = props;
  const convention = conventionOf(settings);
  const key = conventionKey(convention);
  const saveKey = positionKey(entry.hash, entry.name);
  const [status, setStatus] = useState<Status>({ kind: "opening" });
  const [picture, setPicture] = useState<Picture | null>(null);
  const [at, setAt] = useState<Position>(() => loadPosition(saveKey));
  const [view, setView] = useState<View2D>({ cell: DEFAULT_CELL, x: 0, y: 0 });
  const [moreOpen, setMoreOpen] = useState(false);
  const [confirmStart, setConfirmStart] = useState(false);
  const size = useRef<Size>({ width: 0, height: 0 });
  const painted = useRef(false);
  const nextButton = useRef<HTMLButtonElement>(null);
  // Once the step buttons show, Next has the focus: Space and Enter (which some pedals
  // send) step forward, and a button of the screen before can't keep the focus.
  const hasSteps = picture !== null;
  useLayoutEffect(() => {
    if (hasSteps) nextButton.current?.focus({ preventScroll: true });
  }, [hasSteps]);
  const companion = settings.companion;
  const wake = useWakeLock();

  useEffect(() => {
    const run = { current: true };
    void (async () => {
      const opened = await library.open(entry, convention);
      if (!run.current) return;
      if (!opened.ok) {
        setStatus({ kind: "problem", message: opened.message });
        return;
      }
      const v = opened.value.view;
      setAt((p) => clampPosition(v, p));
      setPicture(pictureOf(v));
      setStatus({ kind: "shown" });
    })();
    return () => {
      run.current = false;
    };
    // The convention is compared by its key.
  }, [library, entry, key]);

  // Remembered on every step, so closing the tab at the loom loses nothing. A layout
  // effect runs in the same task as the tap or key, not a frame later.
  useLayoutEffect(() => {
    if (picture) savePosition(saveKey, at, true);
  }, [at, picture, saveKey]);

  const v = picture?.view ?? null;
  const group = companion.group;
  const ends = v && at.mode === "threading" ? groupEnds(at.end, v.shape.ends, group) : [];

  // The current pick or ends, followed on the canvas.
  const place = (p: Position, pic: Picture, canvas: Size) => {
    if (canvas.width === 0) return;
    const cell = view.cell;
    if (p.mode === "weaving") {
      const row = pickInfo(pic.view, p.pick).row;
      setView(follow(pic.layout, { row }, canvas, cell));
    } else {
      const col = endInfo(pic.view, p.end).col;
      setView(follow(pic.layout, { col }, canvas, cell));
    }
  };

  useEffect(() => {
    if (picture) place(at, picture, size.current);
  }, [picture, at.mode, at.pick, at.end]);

  const stepBy = (direction: 1 | -1) => {
    if (!v) return;
    setAt((p) => {
      const next = move(v, p, direction, group);
      if (direction === 1) {
        const n =
          p.mode === "weaving" ? p.pick : (groupEnds(p.end, v.shape.ends, group).pop() ?? p.end);
        const length = p.mode === "weaving" ? v.repeat.picks : v.repeat.ends;
        const total = p.mode === "weaving" ? v.shape.picks : v.shape.ends;
        if (endsRepeat(n, length, total)) endSignal(companion);
      }
      return next;
    });
  };

  // Keyboards and page-turner pedals (configurable in Settings).
  useEffect(() => {
    const down = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.altKey || event.metaKey || moreOpen) return;
      const target = event.target;
      // Space and Enter on a focused button press the button instead.
      const onControl =
        target instanceof Element && target.closest("button, input, select, dialog") !== null;
      if (onControl && [" ", "Enter"].includes(event.key)) return;
      if (companion.next.includes(event.key)) {
        event.preventDefault();
        keyStep(1, event.timeStamp);
      } else if (companion.previous.includes(event.key)) {
        event.preventDefault();
        keyStep(-1, event.timeStamp);
      }
    };
    window.addEventListener("keydown", down);
    return () => {
      window.removeEventListener("keydown", down);
    };
  });

  const setMode = (mode: CompanionMode) => {
    setAt((p) => ({ ...p, mode }));
  };

  const back = () => {
    leaveCompanion(saveKey);
    onBack();
  };

  const onSize = (next: Size) => {
    size.current = next;
    if (picture) place(at, picture, next);
  };

  // Tests and budgets wait on this marker, as in the viewer.
  useEffect(
    () => () => {
      delete document.documentElement.dataset.draftPainted;
    },
    [],
  );
  const onPainted = () => {
    if (painted.current) return;
    painted.current = true;
    performance.mark("thrums:draft-painted");
    document.documentElement.dataset.draftPainted = String(performance.now());
  };

  const options = useMemo(() => {
    if (!v) return null;
    const current =
      at.mode === "weaving"
        ? { rows: [pickInfo(v, at.pick).row], cols: [] }
        : { rows: [], cols: ends.map((e) => endInfo(v, e).col) };
    return {
      strongEvery: 4,
      threadingStyle: "ink" as const,
      tieupStyle: "ink" as const,
      treadlingStyle: "ink" as const,
      drawdown: clothHasColor(v) ? ("color" as const) : settings.drawdown,
      grain: true,
      textScale: TEXT_SCALES[settings.textSize],
      current,
    };
  }, [v, at.mode, at.pick, at.end, group, settings.drawdown, settings.textSize]);

  // A shaky tap that comes out double would step two picks, and the weaver would press
  // the wrong treadle. A tap in the same direction within TAP_REPEAT_MS of the last one
  // that counted is ignored: nobody weaves two picks that fast. Keys and pedals get a
  // shorter window, KEY_REPEAT_MS, for pedals that bounce. Space and Enter on a button
  // count as keys (the browser gives their clicks a detail of 0).
  const lastTap = useRef<{ by: 1 | -1 | 0; at: number }>({ by: 0, at: -Infinity });
  const lastKey = useRef<{ by: 1 | -1 | 0; at: number }>({ by: 0, at: -Infinity });
  function keyStep(by: 1 | -1, at: number) {
    if (lastKey.current.by === by && at - lastKey.current.at < KEY_REPEAT_MS) return;
    lastKey.current = { by, at };
    stepBy(by);
  }
  const tapStep = (by: 1 | -1, event: MouseEvent) => {
    if (event.detail === 0) {
      keyStep(by, event.timeStamp);
      return;
    }
    const now = event.timeStamp;
    if (lastTap.current.by === by && now - lastTap.current.at < TAP_REPEAT_MS) return;
    lastTap.current = { by, at: now };
    stepBy(by);
  };

  // The step buttons say only Previous and Next, which fit at every text size; their
  // names say what they step, and the readout above shows it.
  const stepNoun = at.mode === "weaving" ? "pick" : group > 1 ? "ends" : "end";

  const readout = () => {
    if (!v) return null;
    if (at.mode === "weaving") {
      const info = pickInfo(v, at.pick);
      const words = pickWords(v, at.pick);
      const weft = v.palette[info.weft];
      return (
        <section class="readout" aria-label="This pick" aria-live="polite">
          <p class="readout-place">
            Pick <strong>{info.pick}</strong> of {info.picks}
          </p>
          <p class="readout-big">{words.big}</p>
          {words.small && <p class="readout-small">{words.small}</p>}
          <p class="readout-color">
            {weft && <Swatch hex={weft.hex} />}
            Weft: {colorName(v.palette, info.weft)}
          </p>
          {info.repeat && (
            <p class="secondary">
              {`Pick ${String(info.repeat.at)} of ${String(info.repeat.of)} in the repeat, repeat ${String(info.repeat.repeat)}`}
            </p>
          )}
        </section>
      );
    }
    const infos = ends.map((e) => endInfo(v, e));
    const first = infos[0];
    if (!first) return null;
    const last = infos[infos.length - 1] ?? first;
    const shaft = (s: number | null) => (s === null ? "no shaft" : `shaft ${String(s)}`);
    return (
      <section class="readout" aria-label="These ends" aria-live="polite">
        <p class="readout-place">
          {infos.length === 1 ? (
            <>
              End <strong>{first.end}</strong> of {first.ends}
            </>
          ) : (
            <>
              Ends <strong>{first.end}</strong> to <strong>{last.end}</strong> of {first.ends}
            </>
          )}
        </p>
        {infos.length === 1 ? (
          <p class="readout-big">
            {first.shaft === null ? "No shaft" : `Shaft ${String(first.shaft)}`}
          </p>
        ) : (
          <ol class="readout-ends">
            {infos.map((i) => (
              <li key={i.end}>
                <span class="secondary">End {i.end}</span> <strong>{shaft(i.shaft)}</strong>
              </li>
            ))}
          </ol>
        )}
        <p class="readout-color">
          {v.palette[first.warp] && <Swatch hex={v.palette[first.warp]?.hex ?? ""} />}
          Warp: {colorName(v.palette, first.warp)}
          {infos.some((i) => i.warp !== first.warp) && " and others"}
        </p>
        {first.repeat && (
          <p class="secondary">
            {`End ${String(first.repeat.at)} of ${String(first.repeat.of)} in the repeat, repeat ${String(first.repeat.repeat)}`}
          </p>
        )}
      </section>
    );
  };

  const groupLabel = (g: 1 | 4 | 8) => (g === 1 ? "One end" : `${String(g)} ends`);

  return (
    <div class="screen companion">
      <header class="top-bar viewer-top">
        <button class="button" type="button" onClick={back}>
          Draft
        </button>
        <div class="title-block">
          <h1 class="title">{entry.title}</h1>
        </div>
        <div class="end">
          <button
            class="button"
            type="button"
            aria-expanded={moreOpen}
            aria-controls="companion-more"
            onClick={() => {
              setMoreOpen(!moreOpen);
              setConfirmStart(false);
            }}
          >
            More
          </button>
          {moreOpen && (
            <div id="companion-more" class="menu" role="group" aria-label="More">
              {confirmStart ? (
                <>
                  <p>
                    {at.mode === "weaving"
                      ? "Start over at pick 1? Thrums forgets the pick you are on."
                      : "Start over at end 1? Thrums forgets the end you are on."}
                  </p>
                  <div class="menu-row">
                    <button
                      class="button"
                      type="button"
                      onClick={() => {
                        setConfirmStart(false);
                      }}
                    >
                      Cancel
                    </button>
                    <button
                      class="button"
                      type="button"
                      onClick={() => {
                        setAt((p) => (p.mode === "weaving" ? { ...p, pick: 1 } : { ...p, end: 1 }));
                        setConfirmStart(false);
                        setMoreOpen(false);
                      }}
                    >
                      Start over
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <button
                    class="button"
                    type="button"
                    onClick={() => {
                      setConfirmStart(true);
                    }}
                  >
                    Start over
                  </button>
                  {at.mode === "threading" && (
                    <div class="menu-row" role="group" aria-label="Ends per step">
                      {([1, 4, 8] as const).map((g) => (
                        <button
                          key={g}
                          class="button"
                          type="button"
                          aria-pressed={group === g}
                          onClick={() => {
                            updateSettings({ companion: { ...companion, group: g } });
                            // Onto the start of the group the current end is in.
                            setAt((p) => ({ ...p, end: Math.floor((p.end - 1) / g) * g + 1 }));
                          }}
                        >
                          {groupLabel(g)}
                        </button>
                      ))}
                    </div>
                  )}
                  <p class="secondary">
                    {wake === "on"
                      ? "The screen stays on while this is open."
                      : wake === "unsupported"
                        ? "This browser cannot keep the screen on. Turn up the screen timeout in the phone's settings."
                        : "The screen may turn off. To keep it on, turn up the screen timeout in the phone's settings."}
                  </p>
                  <button class="button" type="button" onClick={onSettings}>
                    Settings
                  </button>
                  <button
                    class="button"
                    type="button"
                    onClick={() => {
                      setMoreOpen(false);
                    }}
                  >
                    Close
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </header>
      {status.kind === "problem" ? (
        <div class="content">
          <div class="notice problem" role="alert">
            <p>{status.message}</p>
          </div>
          <button class="button" type="button" onClick={back}>
            Back to the draft
          </button>
        </div>
      ) : (
        <div class="companion-body">
          <div class="tabs" role="group" aria-label="At the loom">
            <button
              class="button"
              type="button"
              aria-pressed={at.mode === "weaving"}
              onClick={() => {
                setMode("weaving");
              }}
            >
              Weaving
            </button>
            <button
              class="button"
              type="button"
              aria-pressed={at.mode === "threading"}
              onClick={() => {
                setMode("threading");
              }}
            >
              Threading
            </button>
          </div>
          {status.kind === "opening" && (
            <div class="content">
              <p role="status">Opening the draft.</p>
            </div>
          )}
          {picture && options && (
            <DraftCanvas
              picture={picture}
              theme={theme}
              options={options}
              view={view}
              onView={setView}
              onSize={onSize}
              onPainted={onPainted}
              label={`${entry.title}, at the loom`}
              ignoreKeys={[...companion.next, ...companion.previous]}
            />
          )}
          {readout()}
        </div>
      )}
      {picture && (
        <footer class="bottom-bar step-bar">
          <button
            class="button step"
            type="button"
            aria-label={`Previous ${stepNoun}`}
            onClick={(event) => {
              tapStep(-1, event);
            }}
          >
            Previous
          </button>
          <button
            ref={nextButton}
            class="button step primary"
            type="button"
            aria-label={`Next ${stepNoun}`}
            onClick={(event) => {
              tapStep(1, event);
            }}
          >
            Next
          </button>
        </footer>
      )}
    </div>
  );
}
