// The app's screens (MOBILE-SPEC stage M2): the library, the viewer and settings. Each
// screen is a browser history entry, so the phone's back button goes back, and a
// reload comes back to the same screen.
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import type { BridgeClient, Download } from "./bridge/client";
import { Library, type DraftEntry } from "./library";
import type { ThemeData } from "./render/paint";
import { conventionOf, TEXT_SCALES, useSettings } from "./settings";
import { THEMES, applyTheme, systemTheme } from "./theme";
import { LibraryScreen, type Notice } from "./views/LibraryScreen";
import { SettingsScreen } from "./views/SettingsScreen";
import { Viewer } from "./views/Viewer";

type Screen = { screen: "library" } | { screen: "viewer"; id: string } | { screen: "settings" };

/** How many of the app's own screens are behind this one in the browser's history. */
function depthOf(state: unknown): number {
  const depth = (state as { depth?: unknown } | null)?.depth;
  return typeof depth === "number" && depth > 0 ? depth : 0;
}

function screenOf(state: unknown): Screen {
  const s = state as Partial<{ screen: string; id: string }> | null;
  if (s?.screen === "viewer" && typeof s.id === "string") return { screen: "viewer", id: s.id };
  if (s?.screen === "settings") return { screen: "settings" };
  return { screen: "library" };
}

function usePrefersDark(): boolean {
  const query = useMemo(() => window.matchMedia("(prefers-color-scheme: dark)"), []);
  const [dark, setDark] = useState(query.matches);
  useEffect(() => {
    const change = () => {
      setDark(query.matches);
    };
    query.addEventListener("change", change);
    return () => {
      query.removeEventListener("change", change);
    };
  }, [query]);
  return dark;
}

const DOWNLOADED = "thrums.python-downloaded";
const downloadedAtStart = (() => {
  try {
    return localStorage.getItem(DOWNLOADED) === "yes";
  } catch {
    return false;
  }
})();

/** Whether Python was ready on this device before this page started. */
function downloadedBefore(): boolean {
  return downloadedAtStart;
}

function rememberDownloaded(): void {
  try {
    localStorage.setItem(DOWNLOADED, "yes");
  } catch {
    // Private browsing: the notice may show again on the next visit.
  }
}

export function App({ bridge }: { bridge: BridgeClient }) {
  const library = useMemo(() => new Library(bridge), [bridge]);
  const settings = useSettings();
  const prefersDark = usePrefersDark();
  const [screen, setScreen] = useState<Screen>(() => screenOf(history.state));
  const [entry, setEntry] = useState<DraftEntry | null>(null);
  const [pythonReady, setPythonReady] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  // The first visit's download of Python's files, while it lasts. Once Python has been
  // ready on this device, it is never shown again, even if a later start has to set
  // Python up afresh (a snapshot that could not be read, say): its files are cached.
  const [shown, setShown] = useState<Download | null>(null);
  const download = downloadedBefore() ? null : shown;
  useEffect(() => bridge.onDownload(setShown), [bridge]);

  const themeName = settings.theme === "system" ? systemTheme(prefersDark) : settings.theme;
  const theme: ThemeData = THEMES[themeName];

  useEffect(() => {
    const root = document.documentElement;
    applyTheme(root, THEMES[themeName]);
    root.style.setProperty("--text-scale", String(TEXT_SCALES[settings.textSize]));
    root.style.colorScheme = themeName === "dark" ? "dark" : "light";
    root.dataset.theme = themeName;
  }, [themeName, settings.textSize]);

  useEffect(() => {
    void bridge.ready.then((readiness) => {
      if (readiness.ok) {
        performance.mark("thrums:python-ready");
        rememberDownloaded();
      }
      setPythonReady(readiness.ok);
      document.documentElement.dataset.python = readiness.ok
        ? `ready ${String(readiness.ms)} ${readiness.from}`
        : "failed";
    });
  }, [bridge]);

  // Set while a step back is under way, so a double tap steps back once.
  const goingBack = useRef(false);

  useEffect(() => {
    if (!history.state) history.replaceState({ screen: "library", depth: 0 }, "");
    const pop = (event: PopStateEvent) => {
      goingBack.current = false;
      setScreen(screenOf(event.state));
    };
    window.addEventListener("popstate", pop);
    return () => {
      window.removeEventListener("popstate", pop);
    };
  }, []);

  // A viewer restored after a reload finds its draft again (or goes back to the library).
  useEffect(() => {
    if (screen.screen !== "viewer" || entry?.id === screen.id) return;
    void library.list().then((entries) => {
      const found = entries.find((e) => e.id === screen.id);
      if (found) setEntry(found);
      else {
        history.replaceState({ screen: "library", depth: depthOf(history.state) }, "");
        setScreen({ screen: "library" });
      }
    });
  }, [screen, entry, library]);

  const go = (next: Screen) => {
    history.pushState({ ...next, depth: depthOf(history.state) + 1 }, "");
    setScreen(next);
  };
  // The app's own way back: a step back in the browser's history when the screen before
  // is the app's, never out of the app.
  const back = () => {
    if (goingBack.current) return;
    if (depthOf(history.state) > 0) {
      goingBack.current = true;
      history.back();
    } else {
      history.replaceState({ screen: "library", depth: 0 }, "");
      setScreen({ screen: "library" });
    }
  };

  if (screen.screen === "settings") return <SettingsScreen settings={settings} onBack={back} />;
  if (screen.screen === "viewer") {
    if (!entry || entry.id !== screen.id) return <p role="status">Opening the draft.</p>;
    return (
      <Viewer
        library={library}
        entry={entry}
        settings={settings}
        theme={theme}
        pythonReady={pythonReady}
        download={download}
        onBack={back}
        onSettings={() => {
          go({ screen: "settings" });
        }}
      />
    );
  }
  return (
    <LibraryScreen
      library={library}
      convention={conventionOf(settings)}
      pythonReady={pythonReady}
      download={download}
      notice={notice}
      onNotice={setNotice}
      onOpen={(chosen) => {
        setEntry(chosen);
        go({ screen: "viewer", id: chosen.id });
      }}
      onSettings={() => {
        go({ screen: "settings" });
      }}
    />
  );
}
