"""Generate thrums/resources/textures/paper-grain.png (run once; the PNG is committed).

A seamless 256 x 256 grayscale tile centered on mid-gray: fine noise plus a few
soft horizontal and vertical fibers, like unbleached linen paper. The renderer
draws it with a soft-light blend at a few percent opacity, so on average it
neither lightens nor darkens the paper.

    uv run python scripts/make_paper_texture.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtGui import QImage

SIZE = 256
SEED = 20261208
OUT = Path(__file__).resolve().parent.parent / "thrums/resources/textures/paper-grain.png"


def _blur_wrap(a: np.ndarray, radius: int, axis: int) -> np.ndarray:
    """Box blur along one axis, wrapping at the edges (keeps the tile seamless)."""
    out = np.zeros_like(a)
    for k in range(-radius, radius + 1):
        out += np.roll(a, k, axis=axis)
    return out / (2 * radius + 1)


def make() -> np.ndarray:
    rng = np.random.default_rng(SEED)
    fine = rng.normal(0, 1, (SIZE, SIZE))
    fine = _blur_wrap(_blur_wrap(fine, 1, 0), 1, 1)
    fibers_h = _blur_wrap(rng.normal(0, 1, (SIZE, SIZE)), 9, 1)
    fibers_v = _blur_wrap(rng.normal(0, 1, (SIZE, SIZE)), 9, 0)
    blotch = _blur_wrap(_blur_wrap(rng.normal(0, 1, (SIZE, SIZE)), 12, 0), 12, 1)
    tex = 1.0 * fine + 0.8 * fibers_h + 0.6 * fibers_v + 3.0 * blotch
    tex = (tex - tex.mean()) / tex.std()
    return np.clip(128 + 40 * tex, 0, 255).astype(np.uint8)


def main() -> None:
    data = np.ascontiguousarray(make())
    image = QImage(data.data, SIZE, SIZE, SIZE, QImage.Format.Format_Grayscale8).copy()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(OUT), b"PNG"):
        raise SystemExit(f"could not write {OUT}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
