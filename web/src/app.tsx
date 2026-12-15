// A placeholder screen until stage M2: it starts the drafting engine (Python in a
// worker) and can open a draft, to show the path from the page to Thrums works.
import { useEffect, useState } from "preact/hooks";
import type { BridgeClient } from "./bridge/client";

const ACCEPT = ".thrums,.wif";

export function App({ bridge }: { bridge: BridgeClient }) {
  const [status, setStatus] = useState("Starting the drafting engine...");
  const [ready, setReady] = useState(false);
  const [readyMs, setReadyMs] = useState<number | null>(null);
  const [opened, setOpened] = useState("");

  useEffect(() => {
    void bridge.ready.then(async (readiness) => {
      if (!readiness.ok) {
        setStatus("The drafting engine could not start. Reload the page to try again.");
        return;
      }
      setReadyMs(readiness.ms);
      const looms = await bridge.presets();
      setStatus(
        looms.ok ? `Ready, with ${String(looms.presets.length)} looms.` : looms.error.message,
      );
      setReady(looms.ok);
    });
  }, [bridge]);

  async function open(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    const result = await bridge.openBytes(new Uint8Array(await file.arrayBuffer()), file.name);
    if (!result.ok) {
      setOpened(result.error.message);
      return;
    }
    const s = result.summary;
    setOpened(
      `${s.title || file.name}: ${String(s.num_shafts)} shafts, ` +
        `${String(s.num_ends)} ends, ${String(s.num_picks)} picks.`,
    );
    await bridge.close(result.doc_id);
  }

  return (
    <main
      style={{
        minHeight: "100vh",
        margin: 0,
        padding: "24px",
        background: "var(--color-paper)",
        color: "var(--color-ink)",
        fontFamily: "var(--font-ui)",
      }}
    >
      <h1 style={{ fontFamily: "var(--font-heading)" }}>Thrums</h1>
      <p>The phone and tablet app is being built. Nothing here works yet.</p>
      <p role="status" data-ready-ms={readyMs ?? undefined}>
        {status}
      </p>
      <label>
        Open a draft{" "}
        <input
          type="file"
          accept={ACCEPT}
          disabled={!ready}
          onChange={(event) => void open(event.currentTarget)}
        />
      </label>
      <p aria-live="polite" data-testid="opened">
        {opened}
      </p>
    </main>
  );
}
