// What the phone does for the loom companion: keep the screen on (Screen Wake Lock API)
// and, if the weaver asks, a sound or a vibration at the end of each repeat
// (MOBILE-SPEC section 6; vibration works on Android only).
import { useEffect, useState } from "preact/hooks";
import type { CompanionSettings } from "../settings";

export type WakeState = "on" | "off" | "unsupported";

/** Keeps the screen on while the calling screen is open, and again on coming back to it. */
export function useWakeLock(): WakeState {
  const supported = typeof navigator !== "undefined" && "wakeLock" in navigator;
  const [state, setState] = useState<WakeState>(supported ? "off" : "unsupported");
  useEffect(() => {
    if (!supported) {
      document.documentElement.dataset.wakeLock = "unsupported";
      return;
    }
    let lock: WakeLockSentinel | null = null;
    let open = true;
    const show = (s: WakeState) => {
      setState(s);
      document.documentElement.dataset.wakeLock = s;
    };
    const request = async () => {
      if (document.visibilityState !== "visible" || lock) return;
      try {
        const got = await navigator.wakeLock.request("screen");
        if (!open) {
          void got.release();
          return;
        }
        lock = got;
        show("on");
        got.addEventListener("release", () => {
          if (lock === got) lock = null;
          show("off");
        });
      } catch {
        // Refused (battery saver, say): the screen may turn off.
        show("off");
      }
    };
    // The browser lets the lock go when the page is hidden; it is asked for again.
    const visible = () => {
      void request();
    };
    void request();
    document.addEventListener("visibilitychange", visible);
    return () => {
      open = false;
      document.removeEventListener("visibilitychange", visible);
      void lock?.release();
      lock = null;
      delete document.documentElement.dataset.wakeLock;
    };
  }, [supported]);
  return state;
}

let audio: AudioContext | null = null;

/** A short tone and/or vibration, as chosen in Settings, at the end of a repeat. */
export function endSignal(settings: CompanionSettings): void {
  document.documentElement.dataset.repeatEnded = String(
    Number(document.documentElement.dataset.repeatEnded ?? "0") + 1,
  );
  if (settings.vibrate && "vibrate" in navigator) navigator.vibrate(200);
  if (settings.sound && typeof AudioContext !== "undefined") {
    try {
      audio ??= new AudioContext();
      const tone = audio.createOscillator();
      const gain = audio.createGain();
      tone.frequency.value = 880;
      gain.gain.setValueAtTime(0.2, audio.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.25);
      tone.connect(gain).connect(audio.destination);
      tone.start();
      tone.stop(audio.currentTime + 0.25);
    } catch {
      // No sound on this device; the screen still shows the repeat.
    }
  }
}
