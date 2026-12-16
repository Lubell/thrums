"""Regenerate the screenshots in docs/user/images/ from the real app.

Run from the repository root:

    uv run python docs/user/tools/make_screenshots.py

Every picture is taken from Thrums itself (headless), so the guide can be
refreshed whenever the interface changes. Callouts (numbered circles and
outlines) are drawn on top with Pillow, using the theme's madder accent.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="thrums-docs-")
for _key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_key] = os.path.join(_TMP, _key)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from thrums.app.settings import Settings  # noqa: E402
from thrums.core.model import Color, Draft, PaletteEntry  # noqa: E402
from thrums.io import native  # noqa: E402
from thrums.ui.application import ThrumsApp, default_draft  # noqa: E402
from thrums.ui.layout import Area  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "user" / "images"
FONT = ROOT / "thrums" / "resources" / "fonts" / "IBMPlexSans-SemiBold.ttf"
ACCENT = (181, 101, 58)  # theme accent_warm (madder)
WHITE = (255, 255, 255)

qapp = QApplication(sys.argv[:1])
app = ThrumsApp(qapp, Settings(grain=False))


# ------------------------------------------------------------------ helpers


def grab(widget: QWidget) -> Image.Image:
    qapp.processEvents()
    pix = widget.grab()
    path = os.path.join(_TMP, "grab.png")
    pix.save(path)
    return Image.open(path).convert("RGB")


def rect_in(
    window: QWidget, widget: QWidget, rect: QRect | None = None
) -> tuple[int, int, int, int]:
    """``rect`` (in ``widget`` coordinates; whole widget if None) in ``window`` coordinates."""
    r = rect if rect is not None else widget.rect()
    tl = widget.mapTo(window, r.topLeft())
    return (tl.x(), tl.y(), tl.x() + r.width(), tl.y() + r.height())


def area_box(window, area: Area) -> tuple[int, int, int, int]:
    canvas = window.canvas
    return rect_in(window, canvas, canvas.block_rect(area).toAlignedRect())


def cells_box(window, area: Area, cells: list[tuple[int, int]]) -> tuple[int, int, int, int]:
    canvas = window.canvas
    boxes = [
        rect_in(window, canvas, canvas.cell_rect((area, r, c)).toAlignedRect()) for r, c in cells
    ]
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def outline(img: Image.Image, box, pad: int = 4, width: int = 3) -> None:
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    d.rounded_rectangle(
        (x0 - pad, y0 - pad, x1 + pad, y1 + pad), radius=8, outline=ACCENT, width=width
    )


def badge(img: Image.Image, xy: tuple[int, int], label: str, r: int = 15) -> None:
    d = ImageDraw.Draw(img)
    x, y = xy
    d.ellipse((x - r, y - r, x + r, y + r), fill=ACCENT, outline=WHITE, width=2)
    font = ImageFont.truetype(str(FONT), int(r * 1.15))
    d.text((x, y + 1), label, fill=WHITE, font=font, anchor="mm")


def crop(
    img: Image.Image, box, pad: int = 24, *, top=None, bottom=None, left=None, right=None
) -> Image.Image:
    x0, y0, x1, y1 = box
    t = pad if top is None else top
    b = pad if bottom is None else bottom
    lft = pad if left is None else left
    r = pad if right is None else right
    return img.crop(
        (max(x0 - lft, 0), max(y0 - t, 0), min(x1 + r, img.width), min(y1 + b, img.height))
    )


def union(*boxes):
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def save(img: Image.Image, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name)
    print("wrote", name)


def click(window, area: Area, row: int, col: int) -> None:
    """The same as clicking a cell with the Draw tool."""
    window.canvas.begin_stroke((area, row, col))
    window.canvas.end_stroke()
    qapp.processEvents()


def open_window(draft: Draft, size=(1280, 800), zoom: int | None = None):
    w = app.new_draft(draft)
    w.resize(*size)
    w.show()
    qapp.processEvents()
    if zoom is None:
        lay = w.canvas.layout_cells
        vp = w.canvas.viewport().rect()
        zoom = int(min(vp.width() / lay.width, vp.height() / lay.height))
    w.canvas.set_zoom(zoom, animate=False)
    qapp.processEvents()
    w.canvas.horizontalScrollBar().setValue(0)
    w.canvas.verticalScrollBar().setValue(0)
    qapp.processEvents()
    return w


# ------------------------------------------------------------- sample drafts

INDIGO = Color(62, 92, 118, "Indigo")
MADDER = Color(181, 101, 58, "Madder")
LINEN = Color(232, 222, 202, "Linen")
WELD = Color(201, 162, 39, "Weld")


def sample_twill() -> Draft:
    """A 4-shaft point twill with stripes, for the screen tour."""
    d = default_draft()
    ends, picks = 36, 30
    d = Draft.new(d.loom, ends, picks)
    d.meta.title = "Point twill towel"
    seq = [0, 1, 2, 3, 2, 1]
    for e in range(ends):
        d.threading[e, seq[e % 6]] = True
    for t, shafts in enumerate([(0, 1), (1, 2), (2, 3), (3, 0)]):
        for s in shafts:
            d.tieup[t, s] = True
    tseq = [0, 1, 2, 3, 2, 1]
    for p in range(picks):
        d.treadling[p, tseq[p % 6]] = True
    d.palette = [
        PaletteEntry(LINEN),
        PaletteEntry(INDIGO),
        PaletteEntry(MADDER),
        PaletteEntry(WELD),
    ]
    d.warp_colors = np.array([0 if (e // 6) % 4 else 2 for e in range(ends)], dtype=np.intp)
    d.weft_colors = np.array([1 if (p // 6) % 3 else 3 for p in range(picks)], dtype=np.intp)
    d.check_shapes()
    return d


def small_empty() -> Draft:
    base = default_draft()
    d = Draft.new(base.loom, 16, 16)
    return d


# ---------------------------------------------------------------- the shots


def shot_tour() -> None:
    from thrums.ui.render import DrawdownMode

    app.set_drawdown(DrawdownMode.COLOR)
    w = open_window(sample_twill())
    img = grab(w)
    help_menu = w.menuBar().actions()[-1]
    hr = w.menuBar().actionGeometry(help_menu)
    marks = [
        ("1", rect_in(w, w.menuBar(), hr), "menu"),
        ("2", area_box(w, Area.THREADING), "left"),
        ("3", area_box(w, Area.TIEUP), "right"),
        ("4", area_box(w, Area.TREADLING), "below"),
        ("5", area_box(w, Area.DRAWDOWN), "left"),
        ("6", area_box(w, Area.WARP_COLORS), "top"),
        ("7", area_box(w, Area.WEFT_COLORS), "top"),
        ("8", rect_in(w, w.sidebar), "top"),
    ]
    rail = w.findChild(QWidget, "ToolRail")
    if rail is not None:
        marks.append(("9", rect_in(w, rail), "rail"))
    for label, box, side in marks:
        if label != "1":
            outline(img, box, pad=3, width=2)
        x0, y0, x1, y1 = box
        if side == "menu":
            pos = (x1 + 24, (y0 + y1) // 2)
        elif side == "left":
            pos = (x0 - 24, (y0 + y1) // 2)
        elif side == "right":
            pos = (x1 + 26, (y0 + y1) // 2)
        elif side == "below":
            pos = ((x0 + x1) // 2, y1 + 16)
        elif side == "rail":
            pos = (x1 + 20, y0 + 38)
        else:
            pos = ((x0 + x1) // 2, max(y0 - 22, 16))
        badge(img, pos, label)
    save(img, "tour.png")
    w.close_without_prompt()
    app.set_drawdown(DrawdownMode.INK)


def shot_empty_window() -> None:
    w = open_window(default_draft())
    save(grab(w), "empty-window.png")
    w.close_without_prompt()


def shot_new_draft_dialog() -> None:
    dlg = app.make_new_draft_dialog()
    dlg.show()
    dlg.adjustSize()
    save(grab(dlg), "new-draft-dialog.png")
    dlg.close()


def shot_tutorial() -> None:
    w = open_window(small_empty(), size=(1280, 820), zoom=26)
    tie = area_box(w, Area.TIEUP)
    thr = area_box(w, Area.THREADING)
    trd = area_box(w, Area.TREADLING)
    dd = area_box(w, Area.DRAWDOWN)
    whole = union(thr, tie, trd, dd)
    # Room for the end numbers above and the pick numbers to the right, whole.
    top = thr[1] - area_box(w, Area.END_NUMBERS)[1] + 12
    right = area_box(w, Area.PICK_NUMBERS)[2] - whole[2] + 12

    img = grab(w)
    outline(img, thr)
    badge(img, (thr[0] - 48, (thr[1] + thr[3]) // 2), "1")
    outline(img, tie)
    badge(img, (tie[2] + 26, (tie[1] + tie[3]) // 2), "2")
    outline(img, trd)
    badge(img, ((trd[0] + trd[2]) // 2, trd[3] + 26), "3")
    save(crop(img, whole, pad=50, right=80, left=80, bottom=50), "tutorial-0-empty.png")

    # Step 1: threading 1, 2, 3, 4 starting at end 1.
    for end in range(4):
        click(w, Area.THREADING, end, end)
    img = grab(w)
    outline(img, cells_box(w, Area.THREADING, [(e, e) for e in range(4)]))
    save(crop(img, union(thr, tie), pad=30, top=top, bottom=14), "tutorial-1-threading-first.png")
    for end in range(4, 16):
        click(w, Area.THREADING, end, end % 4)
    img = grab(w)
    save(crop(img, union(thr, tie), pad=30, top=top, bottom=14), "tutorial-1-threading-done.png")

    # Step 2: tie-up for 2/2 twill.
    for t, shafts in enumerate([(0, 1), (1, 2), (2, 3), (3, 0)]):
        for s in shafts:
            click(w, Area.TIEUP, t, s)
    img = grab(w)
    outline(img, cells_box(w, Area.TIEUP, [(t, s) for t in range(4) for s in range(4)]))
    save(crop(img, union(thr, tie), pad=30, top=top, bottom=14), "tutorial-2-tieup.png")

    # Step 3: treadling 1, 2, 3, 4 repeated.
    for p in range(4):
        click(w, Area.TREADLING, p, p)
    img = grab(w)
    outline(img, cells_box(w, Area.TREADLING, [(p, p) for p in range(4)]))
    save(crop(img, whole, pad=30, top=top, right=right), "tutorial-3-treadling-first.png")
    for p in range(4, 16):
        click(w, Area.TREADLING, p, p % 4)
    img = grab(w)
    outline(img, dd)
    save(crop(img, whole, pad=30, top=top, right=right), "tutorial-3-drawdown.png")

    # Step 4: a weft color. Add Indigo to the palette, then paint the weft colors.
    draft = w.document.draft.copy()
    draft.palette = [*draft.palette, PaletteEntry(INDIGO)]
    w.close_without_prompt()
    w = open_window(draft, size=(1280, 820), zoom=26)
    from thrums.ui.render import DrawdownMode

    app.set_drawdown(DrawdownMode.COLOR)
    w.sidebar.palette_section.header.setChecked(True)
    w.set_current_color(2)
    qapp.processEvents()
    w.sidebar.draft_section.header.setChecked(False)
    w.sidebar.loom_section.header.setChecked(False)
    qapp.processEvents()
    save(grab(w.sidebar.palette_section), "tutorial-4-palette.png")
    for p in range(16):
        click(w, Area.WEFT_COLORS, p, 0)
    img = grab(w)
    weft = area_box(w, Area.WEFT_COLORS)
    outline(img, weft)
    whole = union(
        area_box(w, Area.THREADING), area_box(w, Area.TIEUP), area_box(w, Area.DRAWDOWN), weft
    )
    save(crop(img, whole, pad=30, top=top, right=right), "tutorial-4-color.png")
    app.set_drawdown(DrawdownMode.INK)
    w.close_without_prompt()


def shot_sidebar_and_dialogs() -> None:
    w = open_window(sample_twill())
    # Change Loom dialog
    from thrums.ui.dialogs.loom_browser import ChooseLoomDialog

    try:
        dlg = ChooseLoomDialog(app.library, w.document.draft.loom.preset_id, w)
    except TypeError:
        dlg = None
    if dlg is not None:
        dlg.resize(820, 560)
        dlg.show()
        save(grab(dlg), "change-loom-dialog.png")
        dlg.close()
    from thrums.ui.dialogs.colors import SequenceDialog

    dlg2 = SequenceDialog(w.document.draft, app.theme, w)
    dlg2.show()
    dlg2.adjustSize()
    save(grab(dlg2), "color-sequence-dialog.png")
    dlg2.close()
    w.show_shortcuts()
    qapp.processEvents()
    save(grab(w), "shortcuts.png")
    w.close_without_prompt()


def shot_cli_renders() -> None:
    path = Path(_TMP) / "sample.thrums"
    native.save(sample_twill(), path, backup=False)
    tiles = []
    for mode in ("ink", "color", "thread"):
        out = Path(_TMP) / f"{mode}.png"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "thrums.cli",
                "render",
                str(path),
                "-o",
                str(out),
                "--drawdown",
                mode,
                "--cloth-only",
            ],
            check=True,
        )
        tiles.append(Image.open(out).convert("RGB"))
    h = 260
    tiles = [t.resize((int(t.width * h / t.height), h)) for t in tiles]
    gap = 24
    font = ImageFont.truetype(str(FONT), 22)
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + gap * 4, h + 70), (244, 237, 225))
    x = gap
    for t, label in zip(tiles, ("Black and white", "Color", "Thread"), strict=True):
        sheet.paste(t, (x, 20))
        ImageDraw.Draw(sheet).text(
            (x + t.width // 2, h + 45), label, fill=(47, 42, 38), font=font, anchor="mm"
        )
        x += t.width + gap
    save(sheet, "drawdown-modes.png")

    pdf = Path(_TMP) / "cards.pdf"
    subprocess.run(
        [sys.executable, "-m", "thrums.cli", "cards", str(path), "-o", str(pdf)], check=True
    )
    subprocess.run(
        ["pdftoppm", "-png", "-r", "80", "-f", "1", "-l", "1", str(pdf), str(Path(_TMP) / "card")],
        check=True,
    )
    card = next(Path(_TMP).glob("card*.png"))
    save(Image.open(card).convert("RGB"), "loom-card.png")


if __name__ == "__main__":
    shot_tour()
    shot_empty_window()
    shot_new_draft_dialog()
    shot_tutorial()
    shot_sidebar_and_dialogs()
    shot_cli_renders()
    for win in list(app.windows):
        win.close_without_prompt()
