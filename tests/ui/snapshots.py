"""Snapshot comparison for rendered images (SPEC 14.1).

References live in ``tests/ui/snapshots/NAME.png``. They change only when
pytest runs with ``--update-snapshots``; a mismatch never rewrites them. On a
mismatch the actual image and a difference mask are written to
``tests/ui/snapshots/_failed/`` (ignored by git) for inspection.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray
from PySide6.QtGui import QImage

SNAPSHOT_DIR = Path(__file__).parent / "snapshots"
FAILURE_DIR = SNAPSHOT_DIR / "_failed"

CHANNEL_TOLERANCE = 24  # per-channel difference (0..255) still counted as equal
MAX_DIFF_FRACTION = 0.002  # fraction of pixels allowed to differ beyond that


def pixels(image: QImage) -> NDArray[np.uint8]:
    """``(height, width, 4)`` uint8 array in B, G, R, A order (native ARGB32 on little endian)."""
    img = image.convertToFormat(QImage.Format.Format_ARGB32)
    h, w = img.height(), img.width()
    buf = np.frombuffer(img.constBits(), dtype=np.uint8, count=img.sizeInBytes())
    return buf.reshape(h, img.bytesPerLine())[:, : w * 4].reshape(h, w, 4).copy()


def assert_snapshot(image: QImage, name: str, request: pytest.FixtureRequest) -> None:
    ref_path = SNAPSHOT_DIR / f"{name}.png"
    if request.config.getoption("--update-snapshots"):
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        plain = QImage(image)
        plain.setDevicePixelRatio(1.0)
        assert plain.save(str(ref_path))
        return
    if not ref_path.exists():
        pytest.fail(f"no reference image {ref_path.name}; run pytest --update-snapshots")
    ref = QImage(str(ref_path))
    actual, expected = pixels(image), pixels(ref)
    if actual.shape != expected.shape:
        _keep_failure(image, name, None)
        pytest.fail(
            f"{name}: size {actual.shape[1]}x{actual.shape[0]}, "
            f"reference {expected.shape[1]}x{expected.shape[0]}"
        )
    diff = np.abs(actual.astype(np.int16) - expected.astype(np.int16)).max(axis=2)
    bad = diff > CHANNEL_TOLERANCE
    fraction = float(bad.mean()) if bad.size else 0.0
    if fraction > MAX_DIFF_FRACTION:
        _keep_failure(image, name, bad)
        pytest.fail(
            f"{name}: {fraction:.2%} of pixels differ (allowed {MAX_DIFF_FRACTION:.2%}); "
            f"see {FAILURE_DIR}"
        )


def _keep_failure(image: QImage, name: str, bad: NDArray[np.bool_] | None) -> None:
    FAILURE_DIR.mkdir(parents=True, exist_ok=True)
    plain = QImage(image)
    plain.setDevicePixelRatio(1.0)
    plain.save(str(FAILURE_DIR / f"{name}.actual.png"))
    if bad is not None:
        mask = np.ascontiguousarray(np.where(bad, 255, 0).astype(np.uint8))
        h, w = mask.shape
        QImage(mask.data, w, h, w, QImage.Format.Format_Grayscale8).save(
            str(FAILURE_DIR / f"{name}.diff.png")
        )
