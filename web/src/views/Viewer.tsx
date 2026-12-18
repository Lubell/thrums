// The viewer (MOBILE-SPEC stage M2): one draft, all quadrants, in the chosen drafting
// layout and drawdown style. Phone portrait shows one part at a time, with tabs and a
// small overview strip; wider screens show the four quadrants as on the desktop.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import type { Download } from "../bridge/client";
import type { View } from "../bridge/types";
import type { DraftEntry, Library } from "../library";
import { conventionKey } from "../library";
import type { Area } from "../render/layout";
import {
  clothHasColor,
  paintDraft,
  pictureOf,
  type DrawdownMode,
  type Picture,
  type ThemeData,
} from "../render/paint";
import {
  DEFAULT_CELL,
  clampOffset,
  fit,
  focusOn,
  keepCenter,
  zoomFromCorner,
  type Size,
  type View2D,
} from "../render/viewport";
import { conventionOf, TEXT_SCALES, updateSettings, type Settings } from "../settings";
import { DraftCanvas } from "./DraftCanvas";
import { GettingReady } from "./GettingReady";

const PORTRAIT = "(orientation: portrait) and (max-width: 599px)";
/** A phone on its side: one bar, at the bottom, so the draft keeps the height. */
const COMPACT = "(orientation: landscape) and (max-height: 500px)";

export const DRAWDOWN_LABELS: Record<DrawdownMode, string> = {
  ink: "Black and white",
  color: "Color",
  thread: "Thread",
};

function useMedia(media: string): boolean {
  const query = useMemo(() => window.matchMedia(media), [media]);
  const [matches, setMatches] = useState(query.matches);
  useEffect(() => {
    const change = () => {
      setMatches(query.matches);
    };
    query.addEventListener("change", change);
    return () => {
      query.removeEventListener("change", change);
    };
  }, [query]);
  return matches;
}

function tabsFor(view: View): { area: Area; label: string }[] {
  const tabs: { area: Area; label: string }[] = [
    { area: "drawdown", label: "Cloth" },
    { area: "threading", label: "Threading" },
  ];
  if (view.liftplan) tabs.push({ area: "liftplan", label: "Liftplan" });
  else tabs.push({ area: "tieup", label: "Tie-up" }, { area: "treadling", label: "Treadling" });
  return tabs;
}

function describe(view: View): string {
  const s = view.shape;
  const parts = [
    `${String(s.ends)} ends`,
    `${String(s.picks)} picks`,
    `${String(s.shafts)} shafts`,
  ];
  if (s.treadles > 0) parts.push(`${String(s.treadles)} treadles`);
  return parts.join(", ");
}

type Status =
  | { kind: "opening"; waitingForPython: boolean }
  | { kind: "shown"; source: "cache" | "python" }
  | { kind: "problem"; message: string };

export interface ViewerProps {
  library: Library;
  entry: DraftEntry;
  settings: Settings;
  theme: ThemeData;
  pythonReady: boolean;
  /** The first visit's download, while it lasts. */
  download: Download | null;
  onBack: () => void;
  onSettings: () => void;
  /** To the loom companion. */
  onWeave: () => void;
}

export function Viewer(props: ViewerProps) {
  const { library, entry, settings, theme, pythonReady, download, onBack, onSettings, onWeave } =
    props;
  const portrait = useMedia(PORTRAIT);
  const compact = useMedia(COMPACT);
  const convention = conventionOf(settings);
  const key = conventionKey(convention);
  const [status, setStatus] = useState<Status>({ kind: "opening", waitingForPython: false });
  const [picture, setPicture] = useState<Picture | null>(null);
  // The drawdown on screen: Color for a draft with color, otherwise the last one chosen.
  const [mode, setMode] = useState<DrawdownMode>(settings.drawdown);
  const [view, setView] = useState<View2D>({ cell: DEFAULT_CELL, x: 0, y: 0 });
  // The part in focus (phone portrait); none once the view moves away from it.
  const [tab, setTab] = useState<Area | null>("drawdown");
  const size = useRef<Size>({ width: 0, height: 0 });
  const placed = useRef(false);
  const painted = useRef(false);
  // The overview strip waits for the draft's first paint, so it never delays it.
  const [firstPainted, setFirstPainted] = useState(false);

  useEffect(() => {
    const run = { current: true };
    placed.current = false;
    void (async () => {
      const cached = await library.cachedView(entry, convention);
      if (!cached) setStatus({ kind: "opening", waitingForPython: !pythonReady });
      const opened = await library.open(entry, convention);
      if (!run.current) return;
      if (!opened.ok) {
        setStatus({ kind: "problem", message: opened.message });
        return;
      }
      setMode(clothHasColor(opened.value.view) ? "color" : settings.drawdown);
      setPicture(pictureOf(opened.value.view));
      setStatus({ kind: "shown", source: opened.value.fromCache ? "cache" : "python" });
    })();
    return () => {
      run.current = false;
    };
    // The convention is compared by its key.
  }, [library, entry, key]);

  const place = (pic: Picture, canvas: Size, area: Area = tab ?? "drawdown") => {
    if (canvas.width === 0) return;
    if (portrait) {
      setTab(area);
      setView(focusOn(pic.layout, area, canvas, DEFAULT_CELL));
    } else {
      // The whole draft when it fits; never larger than the default zoom.
      const whole = fit(pic.layout, canvas);
      setView(whole.cell > DEFAULT_CELL ? { cell: DEFAULT_CELL, ...centered(pic, canvas) } : whole);
    }
    placed.current = true;
  };

  const centered = (pic: Picture, canvas: Size) => ({
    x: Math.max(0, (canvas.width - pic.layout.width * DEFAULT_CELL) / 2),
    y: Math.max(0, (canvas.height - pic.layout.height * DEFAULT_CELL) / 2),
  });

  useEffect(() => {
    if (picture && !placed.current) place(picture, size.current);
  }, [picture]);

  // Rotating the phone keeps the draft where it was; switching to portrait refocuses.
  const wasPortrait = useRef(portrait);
  useEffect(() => {
    if (picture && wasPortrait.current !== portrait) place(picture, size.current);
    wasPortrait.current = portrait;
  }, [portrait]);

  const onSize = (next: Size) => {
    const before = size.current;
    size.current = next;
    if (!picture) return;
    if (!placed.current) place(picture, next);
    else setView((v) => clampOffset(keepCenter(v, before, next), picture.layout, next));
  };

  const options = useMemo(
    () => ({
      strongEvery: 4,
      threadingStyle: "ink" as const,
      tieupStyle: "ink" as const,
      treadlingStyle: "ink" as const,
      drawdown: mode,
      grain: true,
      textScale: TEXT_SCALES[settings.textSize],
    }),
    [mode, settings.textSize],
  );

  // The marker says the draft now on screen has been painted (tests and budgets wait on
  // it), so it goes when the viewer does.
  useEffect(
    () => () => {
      delete document.documentElement.dataset.draftPainted;
    },
    [],
  );

  const onPainted = () => {
    if (painted.current || !picture) return;
    painted.current = true;
    setFirstPainted(true);
    performance.mark("thrums:draft-painted", {
      detail: { source: status.kind === "shown" ? status.source : "unknown" },
    });
    document.documentElement.dataset.draftPainted = String(performance.now());
  };

  // The zoom buttons keep the top-left corner of what is on screen in place.
  const zoom = (factor: number) => {
    if (!picture) return;
    setView((v) => clampOffset(zoomFromCorner(v, factor), picture.layout, size.current));
  };
  const wholeDraft = () => {
    if (!picture) return;
    setTab(null);
    setView(fit(picture.layout, size.current));
  };
  // Less-used actions and the draft's size, behind More (MOBILE-SPEC section 5.1: in
  // portrait the draft keeps at least 60% of the screen at every text size).
  const [moreOpen, setMoreOpen] = useState(false);

  const title = entry.title;
  const notation =
    picture?.view.layout.notation_differs === true
      ? picture.view.layout.filled_means === "rising"
        ? "Filled = shaft rises"
        : "Filled = shaft sinks"
      : null;

  const wholeButton = (
    <button class="button" type="button" onClick={wholeDraft}>
      Whole draft
    </button>
  );

  const libraryButton = (
    <button class="button" type="button" onClick={onBack}>
      Library
    </button>
  );

  const titleBlock = (
    <div class="title-block">
      <h1 class="title">{title}</h1>
      {(portrait || compact) && notation && <span class="subtitle">{notation}</span>}
    </div>
  );

  // A phone on its side: when the three drawdown choices don't fit in the one bar (larger
  // text), they become one button showing the current choice, with a menu.
  const [styleOpen, setStyleOpen] = useState(false);
  const [choicesFit, setChoicesFit] = useState(true);
  const barRef = useRef<HTMLElement>(null);
  const measureRef = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const bar = barRef.current;
    const measure = measureRef.current;
    if (!compact || !bar || !measure) return;
    const check = () => {
      const style = getComputedStyle(bar);
      const gap = parseFloat(style.columnGap) || 0;
      const room = bar.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      const title = bar.querySelector<HTMLElement>(".title-block");
      const titleMin = title ? parseFloat(getComputedStyle(title).minWidth) || 0 : 0;
      let used = titleMin + measure.scrollWidth;
      let items = 2;
      for (const child of Array.from(bar.children) as HTMLElement[]) {
        if (child.matches(".button, .end")) {
          used += child.offsetWidth;
          items++;
        }
      }
      setChoicesFit(used + gap * (items - 1) <= room);
    };
    check();
    const observer = new ResizeObserver(check);
    observer.observe(bar);
    observer.observe(measure);
    return () => {
      observer.disconnect();
    };
  }, [compact, picture]);
  const collapsed = compact && !choicesFit;

  const more = picture && (
    <>
      <button
        class="button"
        type="button"
        aria-expanded={moreOpen}
        aria-controls="viewer-more"
        onClick={() => {
          setMoreOpen(!moreOpen);
          setStyleOpen(false);
        }}
      >
        More
      </button>
      {moreOpen && (
        <div id="viewer-more" class="menu" role="group" aria-label="More">
          <p class="secondary">{describe(picture.view)}</p>
          <div class="menu-row">
            <button
              class="button"
              type="button"
              onClick={() => {
                zoom(0.8);
              }}
            >
              Zoom out
            </button>
            <button
              class="button"
              type="button"
              onClick={() => {
                zoom(1.25);
              }}
            >
              Zoom in
            </button>
          </div>
          {compact && (
            // On its side the bar at the bottom has no room for Weave, so it is here.
            <button class="button" type="button" onClick={onWeave}>
              Weave at the loom
            </button>
          )}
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
        </div>
      )}
    </>
  );

  const choiceButtons = (focusable: boolean) =>
    (Object.keys(DRAWDOWN_LABELS) as DrawdownMode[]).map((choice) => (
      <button
        key={choice}
        type="button"
        class="button"
        tabIndex={focusable ? undefined : -1}
        aria-pressed={mode === choice}
        onClick={() => {
          setMode(choice);
          updateSettings({ drawdown: choice });
          setStyleOpen(false);
        }}
      >
        {DRAWDOWN_LABELS[choice]}
      </button>
    ));

  const choices = (
    <div class="choices" role="group" aria-label="Drawdown">
      {choiceButtons(true)}
    </div>
  );

  const styleButton = (
    <button
      class="button"
      type="button"
      aria-label={`Drawdown: ${DRAWDOWN_LABELS[mode]}`}
      aria-expanded={styleOpen}
      aria-controls="viewer-style"
      onClick={() => {
        setStyleOpen(!styleOpen);
        setMoreOpen(false);
      }}
    >
      {DRAWDOWN_LABELS[mode]}
    </button>
  );

  // Weave: in the top bar where it fits, floating over the draft on a phone standing up,
  // and in More on a phone on its side (DECISIONS 2026-12-18).
  const weaveButton = (
    <button class="button" type="button" aria-label="Weave at the loom" onClick={onWeave}>
      Weave
    </button>
  );

  const source = status.kind === "shown" ? status.source : "";

  return (
    <div class="screen">
      {!compact && (
        <header class="top-bar viewer-top">
          {libraryButton}
          {titleBlock}
          <div class="end">
            {!portrait && weaveButton}
            {more}
          </div>
        </header>
      )}
      {status.kind === "problem" ? (
        <div class="content">
          <div class="notice problem" role="alert">
            <p>{status.message}</p>
          </div>
          <button class="button" type="button" onClick={onBack}>
            Back to the library
          </button>
        </div>
      ) : (
        <div class="viewer-body">
          {picture && !portrait && !compact && (
            <div class="viewer-info">
              <span class="secondary">{describe(picture.view)}</span>
              {notation && <span class="chip">{notation}</span>}
            </div>
          )}
          {portrait && picture && (
            <div class="tabs" role="group" aria-label="Part of the draft">
              {tabsFor(picture.view).map((t) => (
                <button
                  key={t.area}
                  type="button"
                  class="button"
                  aria-pressed={tab === t.area}
                  onClick={() => {
                    setTab(t.area);
                    setView(focusOn(picture.layout, t.area, size.current, view.cell));
                  }}
                >
                  {t.label}
                </button>
              ))}
            </div>
          )}
          {status.kind === "opening" && (
            <div class="content">
              <p role="status">
                {status.waitingForPython
                  ? "Opening the draft. The first time, Thrums needs a moment to get ready."
                  : "Opening the draft."}
              </p>
              {download && <GettingReady download={download} />}
            </div>
          )}
          {picture && (
            <DraftCanvas
              picture={picture}
              theme={theme}
              options={options}
              view={view}
              onView={(v) => {
                setTab(null);
                setView(v);
              }}
              onSize={onSize}
              onPainted={onPainted}
              label={`${title}: ${describe(picture.view)}`}
            />
          )}
          {portrait && picture && (
            // Standing up, the top bar has no room beside the title: Weave floats over
            // the draft's corner, above the overview, in thumb reach.
            <div class="weave-float">{weaveButton}</div>
          )}
          {portrait && picture && (
            <div class="overview-row">
              <Overview
                ready={firstPainted}
                picture={picture}
                theme={theme}
                view={view}
                mainSize={size.current}
                onMove={(v) => {
                  setTab(null);
                  setView(clampOffset(v, picture.layout, size.current));
                }}
              />
              {wholeButton}
            </div>
          )}
        </div>
      )}
      {compact ? (
        <footer ref={barRef} class="bottom-bar viewer-bar compact" data-source={source}>
          {libraryButton}
          {titleBlock}
          {picture && (
            <div class="actions">
              {wholeButton}
              {collapsed ? styleButton : choices}
            </div>
          )}
          {picture && (
            // The width the actions need with all three choices, measured off screen.
            <div ref={measureRef} class="actions measure" aria-hidden="true" inert>
              {wholeButton}
              <div class="choices">{choiceButtons(false)}</div>
            </div>
          )}
          {collapsed && styleOpen && (
            <div id="viewer-style" class="menu" role="group" aria-label="Drawdown">
              {choiceButtons(true)}
            </div>
          )}
          <div class="end">{more}</div>
        </footer>
      ) : (
        picture && (
          <footer class="bottom-bar viewer-bar" data-source={source}>
            {!portrait && wholeButton}
            {choices}
          </footer>
        )
      )}
    </div>
  );
}

interface OverviewProps {
  /** False until the main canvas has painted: the overview draws after it. */
  ready: boolean;
  picture: Picture;
  theme: ThemeData;
  view: View2D;
  mainSize: Size;
  onMove: (view: View2D) => void;
}

const pictureIds = new WeakMap<object, number>();
let nextPictureId = 0;
/** Tells pictures and themes apart, so a cached overview is redrawn when either changes. */
function pictureId(picture: Picture, theme: ThemeData): string {
  const id = (o: object) => {
    let n = pictureIds.get(o);
    if (n === undefined) {
      n = nextPictureId++;
      pictureIds.set(o, n);
    }
    return String(n);
  };
  return `${id(picture)}-${id(theme)}`;
}

/** The whole draft, small, with the part on screen outlined; tap or drag to move there. */
function Overview({ ready, picture, theme, view, mainSize, onMove }: OverviewProps) {
  const ref = useRef<HTMLCanvasElement>(null);
  const scale = useRef({ cell: 1, x: 0, y: 0 });

  // The whole draft is drawn once (per draft, theme and size) into a bitmap; moving
  // only copies it and draws the outline, so the main canvas is never kept waiting.
  const bitmap = useRef<{ key: string; image: HTMLCanvasElement } | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || !ready) return;
    const box = canvas.getBoundingClientRect();
    const ctx = canvas.getContext("2d");
    if (!ctx || box.width === 0) return;
    const dpr = window.devicePixelRatio || 1;
    const width = Math.round(box.width * dpr);
    const height = Math.round(box.height * dpr);
    const cell = Math.min(box.width / picture.layout.width, box.height / picture.layout.height);
    const x = (box.width - picture.layout.width * cell) / 2;
    const y = (box.height - picture.layout.height * cell) / 2;
    scale.current = { cell, x, y };

    const key = `${String(width)}x${String(height)}`;
    if (
      bitmap.current?.key !== key ||
      bitmap.current.image.dataset.picture !== pictureId(picture, theme)
    ) {
      const image = document.createElement("canvas");
      image.width = width;
      image.height = height;
      image.dataset.picture = pictureId(picture, theme);
      const ictx = image.getContext("2d");
      if (!ictx) return;
      ictx.setTransform(dpr, 0, 0, dpr, 0, 0);
      paintDraft(
        ictx,
        picture,
        theme,
        {
          cell,
          strongEvery: 0,
          threadingStyle: "ink",
          tieupStyle: "ink",
          treadlingStyle: "ink",
          drawdown: "color",
          grain: false,
        },
        { x, y, width: box.width, height: box.height, dpr },
      );
      bitmap.current = { key, image };
    }

    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(bitmap.current.image, 0, 0);
    // The part on the main canvas.
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const k = cell / view.cell;
    ctx.strokeStyle = theme.colors.accent;
    ctx.lineWidth = 2;
    ctx.strokeRect(x - view.x * k, y - view.y * k, mainSize.width * k, mainSize.height * k);
  }, [ready, picture, theme, view, mainSize]);

  const move = (event: PointerEvent) => {
    const box = ref.current?.getBoundingClientRect();
    if (!box) return;
    const s = scale.current;
    // The tapped point, in cells, goes to the middle of the main canvas.
    const cx = (event.clientX - box.left - s.x) / s.cell;
    const cy = (event.clientY - box.top - s.y) / s.cell;
    onMove({
      cell: view.cell,
      x: mainSize.width / 2 - cx * view.cell,
      y: mainSize.height / 2 - cy * view.cell,
    });
  };

  return (
    <canvas
      ref={ref}
      class="overview"
      aria-label="Overview of the whole draft. Tap to move there."
      role="img"
      onPointerDown={(event) => {
        ref.current?.setPointerCapture(event.pointerId);
        move(event);
      }}
      onPointerMove={(event) => {
        if (event.buttons) move(event);
      }}
    />
  );
}
