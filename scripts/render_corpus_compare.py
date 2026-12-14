"""Write side-by-side PNG renders of corpus drafts, to compare by eye with other programs.

    uv run python scripts/render_corpus_compare.py OUT_DIR [NAME ...]

Each PNG shows one draft three ways, left to right: the full draft with an ink
drawdown (American convention), the cloth in color, and the cloth as threads. Open the
same WIF file (tests/corpus/drafts/) in WIFViewer or WeaveDreamer and compare. Not part
of scripts/check.sh.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFont, QImage, QPainter

from thrums.core.model import Draft
from thrums.io.native import load
from thrums.io.wif import load_wif
from thrums.ui.assets import ensure_app
from thrums.ui.render import DrawdownMode, RenderOptions, render_image
from thrums.ui.theme import LIGHT

CORPUS = Path(__file__).resolve().parents[1] / "tests" / "corpus" / "drafts"
DEFAULT = [
    "wifviewer-houndstooth.wif",
    "wifviewer-dobby-liftplan.wif",
    "wifviewer-sinking-shed-3-1.wif",
    "weavedreamer-dummy.wif",
    "weavedreamer-dummy2.wif",
]
GAP = 24
LABEL = 28


def _open(path: Path) -> tuple[Draft, list[str]]:
    if path.suffix == ".wif":
        return load_wif(path)
    return load(path), []


def compare(path: Path, out_dir: Path) -> Path:
    draft, notes = _open(path)
    cell = 12 if max(draft.num_ends, draft.num_picks) <= 40 else 6
    panels = [
        ("Draft (ink, American)", RenderOptions(cell=cell, grain=False)),
        (
            "Cloth in color",
            RenderOptions(cell=cell, grain=False, cloth_only=True, drawdown=DrawdownMode.COLOR),
        ),
        (
            "Cloth as threads",
            RenderOptions(cell=cell, grain=False, cloth_only=True, drawdown=DrawdownMode.THREAD),
        ),
    ]
    images = [(title, render_image(draft, LIGHT, opts)) for title, opts in panels]
    header = 2 * LABEL + (LABEL if notes else 0)
    width = sum(img.width() for _, img in images) + GAP * (len(images) + 1)
    height = max(img.height() for _, img in images) + header + GAP
    page = QImage(width, height, QImage.Format.Format_RGB32)
    page.fill(Qt.GlobalColor.white)
    painter = QPainter(page)
    try:
        font = QFont()
        font.setPointSize(11)
        painter.setFont(font)
        name = draft.meta.title or "no title"
        painter.drawText(QPointF(GAP, LABEL - 8), f"{path.name}  ({name})")
        if notes:
            painter.drawText(QPointF(GAP, 2 * LABEL - 8), "Notes: " + " ".join(notes))
        x = GAP
        for title, img in images:
            painter.drawText(QPointF(x, header - 8), title)
            painter.drawImage(QPointF(x, header), img)
            x += img.width() + GAP
    finally:
        painter.end()
    out = out_dir / f"{path.stem}.png"
    page.save(str(out))
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    out_dir = Path(argv[0]).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    ensure_app()
    for name in argv[1:] or DEFAULT:
        print(compare(CORPUS / name, out_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
