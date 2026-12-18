// The first visit (MOBILE-SPEC section 10): Python's files are downloaded once, which
// takes about half a minute on a phone; until then this says so, with a progress bar.
import type { Download } from "../bridge/client";

export const GETTING_READY =
  "Getting Thrums ready to work offline. This happens once and takes about half a minute.";

export function GettingReady({ download }: { download: Download }) {
  const percent = Math.min(100, Math.floor((100 * download.loaded) / download.total));
  return (
    <div class="notice getting-ready" role="status">
      <p>{GETTING_READY}</p>
      <progress
        max={download.total}
        value={download.loaded}
        aria-label={`Getting ready: ${String(percent)}%`}
      >
        {percent}%
      </progress>
    </div>
  );
}
