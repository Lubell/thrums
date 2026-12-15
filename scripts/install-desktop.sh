#!/usr/bin/env bash
# Install the Thrums launcher, icon, and .thrums file type for the current user
# (SPEC 14.3), so double-clicking a draft opens it in Thrums.
# Run after `uv tool install ".[gui]"` (or any install that puts `thrums` on PATH).
# Undo with: scripts/install-desktop.sh --uninstall
set -euo pipefail
cd "$(dirname "$0")/.."

src="thrums/resources/desktop"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
apps="$data/applications"
mime="$data/mime"
icons="$data/icons/hicolor/scalable/apps"

refresh() {
    if command -v update-mime-database >/dev/null 2>&1; then
        update-mime-database "$mime" >/dev/null 2>&1 || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$apps" >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t "$data/icons/hicolor" >/dev/null 2>&1 || true
    fi
}

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$apps/thrums.desktop" "$mime/packages/thrums.xml" "$icons/thrums.svg"
    refresh
    echo "Removed the Thrums launcher and file type."
    exit 0
fi

if ! command -v thrums >/dev/null 2>&1; then
    echo "warning: 'thrums' is not on PATH yet; install it with: uv tool install '.[gui]'" >&2
fi

install -Dm644 "$src/thrums.desktop" "$apps/thrums.desktop"
install -Dm644 "$src/thrums.xml" "$mime/packages/thrums.xml"
install -Dm644 "$src/thrums.svg" "$icons/thrums.svg"
refresh
if command -v xdg-mime >/dev/null 2>&1; then
    xdg-mime default thrums.desktop application/x-thrums >/dev/null 2>&1 || true
fi
echo "Installed the Thrums launcher and the .thrums file type in $data."
