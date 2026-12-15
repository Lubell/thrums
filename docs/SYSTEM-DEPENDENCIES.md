# System dependencies

Thrums installs its Python dependencies with `uv`. Qt (PySide6) is the optional `gui` extra: `uv tool install "thrums[gui]"` (the one-line installer does this), and `uv sync` includes it for development. Without the extra, nothing below is needed. The GUI also needs a few system libraries that Qt loads at runtime. Headless tests (`QT_QPA_PLATFORM=offscreen`) do not need them.

## Required tools

- [`uv`](https://docs.astral.sh/uv/) (it downloads Python 3.12 automatically if needed)
- `git`
- [Node.js](https://nodejs.org/) 20.19 or newer, for the web app in `web/` (`scripts/check-web.sh`, which `scripts/check.sh` runs). The first run downloads Playwright's Chromium (about 130 MB) into `~/.cache/ms-playwright`, and Pyodide's packages: the ones the app ships (about 4 MB) into `web/.pyodide-cache`, and for one more test into `web/node_modules`. The app's Python files are built with `uv`.

## GUI runtime libraries

Qt 6.5 and later on X11 needs `libxcb-cursor`. The other packages below cover the XCB platform plugin and fonts on minimal installs; most desktop systems already have them.

| Purpose | Debian / Ubuntu | Fedora | Arch |
|---|---|---|---|
| XCB cursor (required for Qt 6.5+ on X11) | `libxcb-cursor0` | `xcb-util-cursor` | `xcb-util-cursor` |
| XCB plugin helpers | `libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0` | `libxkbcommon-x11 xcb-util-wm xcb-util-keysyms` | `libxkbcommon-x11 xcb-util-wm xcb-util-keysyms` |
| OpenGL / EGL | `libegl1 libgl1` | `mesa-libEGL mesa-libGL` | `mesa` |
| Font configuration | `libfontconfig1` | `fontconfig` | `fontconfig` |

Example (Debian/Ubuntu):

```
sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libegl1 libgl1 libfontconfig1
```

If the GUI fails to start with "could not load the Qt platform plugin xcb", run it once with `QT_DEBUG_PLUGINS=1` to see which library is missing.

Wayland sessions work through Qt's built-in Wayland plugin; XWayland falls back to XCB and needs the packages above.
