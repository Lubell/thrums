#!/usr/bin/env bash
# Install (or update) Thrums for the current user on Linux, with one command:
#
#   curl -LsSf https://raw.githubusercontent.com/Lubell/thrums/main/install.sh | bash
#
# What it does, in order:
#   1. checks that curl is available (and says how to get it if not);
#   2. installs uv, the tool that installs Thrums, if it is missing;
#   3. installs Thrums with its window (the "gui" extra) from its latest desktop release
#      (a desktop-v* tag on GitHub), or updates it to that release if it is already
#      installed. It uses the computer's own Python when it is 3.12 or newer, and
#      downloads Python only when it is not;
#   4. adds Thrums to your applications menu and lets .thrums files open in it;
#   5. checks for the one system library Thrums's window needs, and offers to install it.
#
# Remove Thrums with:
#   curl -LsSf https://raw.githubusercontent.com/Lubell/thrums/main/install.sh | bash -s -- --uninstall
#
# Settings, used by tests:
#   THRUMS_SKIP_SYSTEM=1  skip step 5;
#   THRUMS_SOURCE         install this instead of the latest release (a wheel or folder,
#                         by path or address, or a git+https:// address);
#   THRUMS_RELEASES       where to look for releases (default: GitHub's list of releases).
set -euo pipefail

RELEASES="${THRUMS_RELEASES:-https://api.github.com/repos/Lubell/thrums/releases}"
GUIDE="https://lubell.github.io/thrums/"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
info() { printf '  %s\n' "$*"; }
fail() {
    printf '\n\033[1mThrums was not installed.\033[0m\n' >&2
    printf '  %s\n' "$@" >&2
    printf '\n  If you need help, see %sinstall/#if-something-goes-wrong\n' "$GUIDE" >&2
    exit 1
}

package_manager() {
    if command -v apt-get >/dev/null 2>&1; then echo apt
    elif command -v dnf >/dev/null 2>&1; then echo dnf
    elif command -v pacman >/dev/null 2>&1; then echo pacman
    elif command -v zypper >/dev/null 2>&1; then echo zypper
    else echo unknown
    fi
}

install_hint() {  # install_hint <apt pkg> <dnf pkg> <pacman pkg> <zypper pkg>
    case "$(package_manager)" in
        apt) echo "sudo apt install $1" ;;
        dnf) echo "sudo dnf install $2" ;;
        pacman) echo "sudo pacman -S $3" ;;
        zypper) echo "sudo zypper install $4" ;;
        *) echo "install the package named $1 (the name may differ on your system)" ;;
    esac
}

# ----------------------------------------------------------------- uninstall

if [[ "${1:-}" == "--uninstall" ]]; then
    data="${XDG_DATA_HOME:-$HOME/.local/share}"
    rm -f "$data/applications/thrums.desktop" "$data/mime/packages/thrums.xml" \
        "$data/icons/hicolor/scalable/apps/thrums.svg"
    command -v update-mime-database >/dev/null 2>&1 && update-mime-database "$data/mime" >/dev/null 2>&1 || true
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$data/applications" >/dev/null 2>&1 || true
    if command -v uv >/dev/null 2>&1; then uv tool uninstall thrums >/dev/null 2>&1 || true
    elif [[ -x "$HOME/.local/bin/uv" ]]; then "$HOME/.local/bin/uv" tool uninstall thrums >/dev/null 2>&1 || true
    fi
    say "Thrums has been removed."
    info "Your drafts were not touched. Your settings are in ~/.config/thrums if you want to delete them too."
    exit 0
fi

# ---------------------------------------------------------------- 1. checks

[[ "$(uname -s)" == "Linux" ]] || fail "This installer is for Linux. Thrums does not run on other systems yet."

say "Installing Thrums"
info "This takes a few minutes the first time. Please leave this window open until it says it is done."

if ! command -v curl >/dev/null 2>&1; then
    fail "Thrums needs a program called curl to download itself, and it is not installed." \
         "Install it by typing this line, pressing Enter, and typing your password when asked:" \
         "" "    $(install_hint curl curl curl curl)" "" \
         "Then run the Thrums install line again."
fi

# --------------------------------------------------------------------- 2. uv

if command -v uv >/dev/null 2>&1; then
    UV="$(command -v uv)"
elif [[ -x "$HOME/.local/bin/uv" ]]; then
    UV="$HOME/.local/bin/uv"
else
    say "Step 1 of 3: getting the installer tool (uv)"
    curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=0 sh >/dev/null \
        || fail "The installer tool (uv) could not be downloaded. Check your internet connection and try again."
    UV="$HOME/.local/bin/uv"
    [[ -x "$UV" ]] || UV="$(command -v uv || true)"
    [[ -n "$UV" && -x "$UV" ]] || fail "The installer tool (uv) was downloaded but could not be found."
fi

# ----------------------------------------------------------------- 3. Thrums

# The newest release comes first in the list; its wheel is the file to install. Beta
# releases (below 1.0) are marked as pre-releases on GitHub and count like any other.
# GITHUB_TOKEN, when set (as in GitHub Actions), is sent along: GitHub allows only 60
# requests an hour without one, shared by everyone on a CI runner's address.
latest_wheel() {
    local auth=()
    [[ -n "${GITHUB_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GITHUB_TOKEN")
    curl -fsSL "${auth[@]}" "$RELEASES" \
        | grep -o '"browser_download_url": *"[^"]*/desktop-v[^"/]*/thrums-[^"/]*\.whl"' \
        | head -n 1 | sed -e 's/^.*: *"//' -e 's/"$//'
}

if [[ -n "${THRUMS_SOURCE:-}" ]]; then
    source="$THRUMS_SOURCE"
else
    source="$(latest_wheel || true)"
    [[ -n "$source" ]] || fail "The newest Thrums release could not be found. Check your internet connection and try again."
fi
# The window is the "gui" extra. Releases before it existed (0.9.0) have Qt built in:
# uv only warns that the extra is missing, and the window still opens.
REPO="thrums[gui] @ $source"
# The computer's own Python if it is new enough; uv downloads one only if not. Ask for
# the Python versions Thrums supports (requires-python in pyproject.toml; a test keeps
# them equal): uv ignores a package's upper bound when it picks or downloads a Python,
# and would otherwise download the newest one. UV_PYTHON overrides it (used by tests).
PYTHONS=">=3.12,<3.15"
export UV_PYTHON_PREFERENCE="${UV_PYTHON_PREFERENCE:-system}"

if "$UV" tool list 2>/dev/null | grep -q '^thrums '; then
    say "Step 2 of 3: updating Thrums"
    "$UV" tool install --reinstall --quiet --python "${UV_PYTHON:-$PYTHONS}" "$REPO" \
        || fail "Thrums could not be updated. Check your internet connection and try again."
else
    say "Step 2 of 3: downloading and installing Thrums"
    "$UV" tool install --quiet --python "${UV_PYTHON:-$PYTHONS}" "$REPO" \
        || fail "Thrums could not be installed. Check your internet connection and try again."
fi

BIN="$("$UV" tool dir --bin)/thrums"
TOOL_PY="$("$UV" tool dir)/thrums/bin/python"
[[ -x "$BIN" ]] || fail "Thrums was installed but its program could not be found at $BIN."

# ------------------------------------------------- 4. applications menu entry

say "Step 3 of 3: adding Thrums to your applications menu"
src="$("$TOOL_PY" -c 'import pathlib, thrums.resources as r; print(pathlib.Path(r.__file__).parent / "desktop")')"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
install -d "$data/applications" "$data/mime/packages" "$data/icons/hicolor/scalable/apps"
sed -e "s|^Exec=.*|Exec=\"$BIN\" gui %F|" -e "s|^TryExec=.*|TryExec=$BIN|" \
    "$src/thrums.desktop" >"$data/applications/thrums.desktop"
install -m644 "$src/thrums.xml" "$data/mime/packages/thrums.xml"
install -m644 "$src/thrums.svg" "$data/icons/hicolor/scalable/apps/thrums.svg"
command -v update-mime-database >/dev/null 2>&1 && update-mime-database "$data/mime" >/dev/null 2>&1 || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$data/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$data/icons/hicolor" >/dev/null 2>&1 || true

# --------------------------------------------------------- 5. system library

missing_lib=0
if [[ "${THRUMS_SKIP_SYSTEM:-0}" != "1" ]]; then
    if command -v ldconfig >/dev/null 2>&1 && ! ldconfig -p 2>/dev/null | grep -q 'libxcb-cursor\.so\.0'; then
        missing_lib=1
    fi
fi

if [[ "$missing_lib" == "1" ]]; then
    hint="$(install_hint libxcb-cursor0 xcb-util-cursor xcb-util-cursor libxcb-cursor0)"
    say "One more thing: Thrums's window needs a small system library"
    info "It can be installed with this command:"
    info ""
    info "    $hint"
    info ""
    if [[ "$(package_manager)" != "unknown" && -r /dev/tty ]]; then
        info "Type y and press Enter to install it now (you will be asked for your password),"
        info "or just press Enter to skip and do it later."
        printf '  Install it now? [y/N] '
        read -r answer </dev/tty || answer=""
        if [[ "$answer" =~ ^[Yy] ]]; then
            if bash -c "$hint" </dev/tty; then
                missing_lib=0
            else
                info "That did not work. You can run the command above yourself later."
            fi
        fi
    fi
fi

# ------------------------------------------------------------------- done

say "Thrums is installed."
info "Open it from your applications menu: search for Thrums."
info "(If it does not appear yet, log out and back in once.)"
if [[ "$missing_lib" == "1" ]]; then
    info ""
    info "Remember to install the system library above before opening Thrums."
fi
info ""
info "To update Thrums later, run the same install line again."
info "The Thrums User Guide: $GUIDE"
