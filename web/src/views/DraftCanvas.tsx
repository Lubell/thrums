// The draft on a canvas, with pinch to zoom, panning with one or two fingers, the mouse
// wheel and the keyboard (MOBILE-SPEC section 5). Buttons elsewhere do the same, so no
// gesture is the only way to do something.
import { useEffect, useLayoutEffect, useRef } from "preact/hooks";
import { assetURL } from "../fonts";
import { paintDraft, type Picture, type RenderOptions, type ThemeData } from "../render/paint";
import { clampOffset, zoomAt, zoomFromCorner, type Size, type View2D } from "../render/viewport";

let grainImage: Promise<HTMLImageElement | null> | null = null;

function loadGrain(): Promise<HTMLImageElement | null> {
  grainImage ??= new Promise((resolve) => {
    const image = new Image();
    image.onload = () => {
      resolve(image);
    };
    image.onerror = () => {
      resolve(null);
    };
    image.src = assetURL("textures/paper-grain.png");
  });
  return grainImage;
}

export interface DraftCanvasProps {
  picture: Picture;
  theme: ThemeData;
  options: Omit<RenderOptions, "cell">;
  view: View2D;
  onView: (view: View2D) => void;
  onSize?: (size: Size) => void;
  /** Called after each paint, with how long it took (ms). */
  onPainted?: (ms: number) => void;
  label: string;
  /** Keys the canvas leaves alone (the loom companion's step keys). */
  ignoreKeys?: string[];
}

export function DraftCanvas(props: DraftCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const size = useRef<Size>({ width: 0, height: 0 });
  const latest = useRef(props);
  latest.current = props;
  const frame = useRef(0);
  const grain = useRef<CanvasPattern | null>(null);

  const paint = () => {
    cancelAnimationFrame(frame.current);
    frame.current = requestAnimationFrame(() => {
      const canvas = canvasRef.current;
      if (!canvas || size.current.width === 0) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const began = performance.now();
      const { picture, theme, options, view } = latest.current;
      const dpr = window.devicePixelRatio || 1;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const complete = paintDraft(
        ctx,
        picture,
        theme,
        { ...options, cell: view.cell },
        { x: view.x, y: view.y, width: size.current.width, height: size.current.height, dpr },
        grain.current,
      );
      // For the performance budgets (tests/perf): every paint is measured.
      performance.measure("thrums:paint", { start: began });
      latest.current.onPainted?.(performance.now() - began);
      // Thread cloth still being made at this zoom: the next frame shows more of it.
      if (!complete) paint();
    });
  };

  // Size the canvas to its box, in device pixels.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const observer = new ResizeObserver(() => {
      const box = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(box.width * dpr);
      canvas.height = Math.round(box.height * dpr);
      size.current = { width: box.width, height: box.height };
      latest.current.onSize?.(size.current);
      paint();
    });
    observer.observe(canvas);
    void loadGrain().then((image) => {
      const ctx = canvas.getContext("2d");
      if (image && ctx) grain.current = ctx.createPattern(image, "repeat");
      paint();
    });
    void document.fonts.ready.then(paint);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame.current);
    };
  }, []);

  // A layout effect, so the paint is asked for in the same frame as the change (Preact
  // runs plain effects only after the next frame, which would add a frame of delay).
  useLayoutEffect(paint, [props.picture, props.theme, props.options, props.view]);

  // Gestures: one finger (or the mouse) pans; two fingers pan and pinch.
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const setView = (view: View2D) => {
    const { picture } = latest.current;
    latest.current.onView(clampOffset(view, picture.layout, size.current));
  };
  const local = (event: PointerEvent | WheelEvent) => {
    const box = canvasRef.current?.getBoundingClientRect();
    return { x: event.clientX - (box?.left ?? 0), y: event.clientY - (box?.top ?? 0) };
  };

  const onPointerDown = (event: PointerEvent) => {
    canvasRef.current?.setPointerCapture(event.pointerId);
    pointers.current.set(event.pointerId, local(event));
  };
  const onPointerMove = (event: PointerEvent) => {
    const map = pointers.current;
    const before = map.get(event.pointerId);
    if (!before) return;
    const now = local(event);
    const view = latest.current.view;
    if (map.size === 1) {
      map.set(event.pointerId, now);
      setView({ ...view, x: view.x + now.x - before.x, y: view.y + now.y - before.y });
      return;
    }
    const others = [...map.entries()].filter(([id]) => id !== event.pointerId);
    const other = others[0]?.[1];
    if (!other) return;
    map.set(event.pointerId, now);
    const d0 = Math.hypot(before.x - other.x, before.y - other.y);
    const d1 = Math.hypot(now.x - other.x, now.y - other.y);
    const m0 = { x: (before.x + other.x) / 2, y: (before.y + other.y) / 2 };
    const m1 = { x: (now.x + other.x) / 2, y: (now.y + other.y) / 2 };
    const zoomed = d0 > 0 ? zoomAt(view, d1 / d0, m0.x, m0.y) : view;
    setView({ ...zoomed, x: zoomed.x + m1.x - m0.x, y: zoomed.y + m1.y - m0.y });
  };
  const onPointerUp = (event: PointerEvent) => {
    pointers.current.delete(event.pointerId);
  };
  const onWheel = (event: WheelEvent) => {
    event.preventDefault();
    const view = latest.current.view;
    if (event.ctrlKey || event.metaKey) {
      const p = local(event);
      setView(zoomAt(view, Math.exp(-event.deltaY / 200), p.x, p.y));
    } else {
      setView({ ...view, x: view.x - event.deltaX, y: view.y - event.deltaY });
    }
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (latest.current.ignoreKeys?.includes(event.key)) return;
    const view = latest.current.view;
    const step = view.cell * 4;
    const moves: Record<string, () => View2D> = {
      ArrowLeft: () => ({ ...view, x: view.x + step }),
      ArrowRight: () => ({ ...view, x: view.x - step }),
      ArrowUp: () => ({ ...view, y: view.y + step }),
      ArrowDown: () => ({ ...view, y: view.y - step }),
      // As the zoom buttons: the top-left corner of what is on screen stays in place.
      "+": () => zoomFromCorner(view, 1.25),
      "=": () => zoomFromCorner(view, 1.25),
      "-": () => zoomFromCorner(view, 0.8),
    };
    const move = moves[event.key];
    if (move) {
      event.preventDefault();
      setView(move());
    }
  };

  return (
    <canvas
      ref={canvasRef}
      class="draft-canvas"
      role="img"
      aria-label={props.label}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onWheel={onWheel}
      onKeyDown={onKeyDown}
    />
  );
}
