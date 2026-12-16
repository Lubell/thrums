#!/usr/bin/env bash
# Opens this checkout's web app on an Android phone over USB, for the real-device check
# before each mobile review stage (MOBILE-SPEC section 10).
#
#   scripts/phone-preview.sh          check adb and the phone, build the web app, copy two
#                                     sample drafts to the phone's Download folder, and
#                                     serve the app until you press Ctrl+C
#   scripts/phone-preview.sh --check  only check adb and the phone
#
# The phone reaches this computer through `adb reverse`, so on the phone the app is at
# http://localhost:4173. The phone's browser treats localhost as secure, which storing
# drafts on the device needs. With more than one phone connected, choose one with
# ANDROID_SERIAL=<serial number>. THRUMS_PHONE_PORT changes the port (for the tests).
set -euo pipefail

PORT="${THRUMS_PHONE_PORT:-4173}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB="$ROOT/web"
DOWNLOAD=/sdcard/Download

say() { printf '%s\n' "$*"; }
stop() {
  printf '\n%s\n' "$*" >&2
  exit 1
}

check_only=0
case "${1:-}" in
  "") ;;
  --check) check_only=1 ;;
  -h | --help)
    sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  *) stop "Unknown option: $1. Use --check, or no option at all." ;;
esac

# 1. adb, Android's tool for talking to a phone over USB.
if ! command -v adb >/dev/null 2>&1; then
  stop "adb is not installed. On Ubuntu or Debian, install it with:
  sudo apt install adb
Then run this script again."
fi

# 2. The phone.
devices="$(adb devices 2>/dev/null | tail -n +2 | grep -v '^[[:space:]]*$' || true)"
if [ -n "${ANDROID_SERIAL:-}" ]; then
  devices="$(printf '%s\n' "$devices" | awk -v s="$ANDROID_SERIAL" '$1 == s' || true)"
  if [ -z "$devices" ]; then
    stop "No phone with the serial number $ANDROID_SERIAL is connected.
Run \"adb devices\" to see the phones that are, or leave out ANDROID_SERIAL."
  fi
fi
ready="$(printf '%s\n' "$devices" | awk '$2 == "device" { print $1 }' || true)"
count="$(printf '%s' "$ready" | grep -c . || true)"
if [ "$count" -eq 0 ]; then
  if printf '%s\n' "$devices" | grep -q 'unauthorized'; then
    stop "The phone is connected but has not allowed this computer yet.
Unlock the phone and tap Allow when it asks \"Allow USB debugging?\".
Then run this script again."
  fi
  if printf '%s\n' "$devices" | grep -q 'offline'; then
    stop "The phone is connected but not answering.
Unplug the USB cable, plug it in again, and run this script again."
  fi
  stop "No phone found. Connect the phone with a USB cable and turn on USB debugging:
  1. On the phone, open Settings > About phone and tap Build number 7 times.
  2. Open Settings > System > Developer options and turn on USB debugging.
  3. Plug the phone in, unlock it, and tap Allow when it asks \"Allow USB debugging?\".
Then run this script again."
fi
if [ "$count" -gt 1 ]; then
  stop "More than one phone is connected. Choose one by its serial number, for example:
  ANDROID_SERIAL=$(printf '%s\n' "$ready" | head -n 1) scripts/phone-preview.sh
Connected: $(printf '%s' "$ready" | tr '\n' ' ')"
fi
export ANDROID_SERIAL="$ready"
model="$(adb shell getprop ro.product.model 2>/dev/null | tr -d '\r' || true)"
say "Phone found: ${model:-an Android phone} ($ANDROID_SERIAL)."
if [ "$check_only" -eq 1 ]; then
  exit 0
fi

# 3. The port, before the long build.
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  stop "Port $PORT on this computer is already in use (another preview, perhaps).
Stop that program, then run this script again."
fi

# 4. The web app, as the tests build it.
say "Building the web app. This takes a minute."
(cd "$WEB" && npm run build) || stop "The web app could not be built (see above)."
if [ -f "$WEB/public/python/offline.json" ]; then
  stop "The web app was built without Python: its packages could not be downloaded.
Connect this computer to the internet and run this script again."
fi

# 5. Two sample drafts in the phone's Download folder, for "Add a draft": one .thrums
#    file in color, and one .wif file with a liftplan.
samples="$(mktemp -d)"
trap 'rm -rf "$samples"' EXIT
python="$ROOT/.venv/bin/python"
if [ -x "$python" ]; then
  "$python" "$WEB/tests/e2e/make_drafts.py" "$samples" >/dev/null
else
  uv run --project "$ROOT" python "$WEB/tests/e2e/make_drafts.py" "$samples" >/dev/null
fi
for file in "$samples/Point twill.thrums" "$ROOT/tests/fixtures/wif/handwritten_liftplan.wif"; do
  name="$(basename "$file")"
  adb push "$file" "$DOWNLOAD/$name" >/dev/null ||
    stop "Could not copy $name to the phone. Is it still connected and unlocked?"
done
say "Copied two sample drafts to the phone's Download folder:"
say "  Point twill.thrums"
say "  handwritten_liftplan.wif"

# 6. The phone's localhost:PORT reaches this computer's, until this script stops.
adb reverse "tcp:$PORT" "tcp:$PORT" >/dev/null ||
  stop "Could not connect the phone to this computer (adb reverse failed).
Unplug the USB cable, plug it in again, and run this script again."
trap 'adb reverse --remove "tcp:$PORT" >/dev/null 2>&1 || true; rm -rf "$samples"' EXIT

say ""
say "On the phone, open this address in the browser:"
say "  http://localhost:$PORT"
say "Keep the phone connected. Press Ctrl+C here when you are done."
say ""
cd "$WEB"
npx vite preview --host 127.0.0.1 --port "$PORT" --strictPort
