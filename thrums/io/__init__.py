"""Draft file formats: native JSON and WIF 1.1 (stage 12)."""

from __future__ import annotations

from pathlib import Path

from thrums.io.base import DraftFormat, DraftFormatError
from thrums.io.native import NativeFormat
from thrums.io.wif import WifFormat

FORMATS: tuple[DraftFormat, ...] = (NativeFormat(), WifFormat())


def format_for_path(path: Path) -> DraftFormat:
    """The format that handles ``path``, chosen by its extension."""
    suffix = Path(path).suffix.lower()
    for fmt in FORMATS:
        if suffix in fmt.extensions:
            return fmt
    known = ", ".join(ext for fmt in FORMATS for ext in fmt.extensions)
    raise DraftFormatError(f"{path}: unknown file type {suffix or '(none)'}; Thrums opens {known}")
