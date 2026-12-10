"""The interface every draft file format implements (SPEC section 9).

Implementations: the native ``.thrums`` format (``io/native.py``) and WIF 1.1
(``io/wif.py``, stage 12).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from thrums.core.model import Draft


class DraftFormatError(ValueError):
    """A draft file could not be read. The message is meant for the user."""


class NewerVersionError(DraftFormatError):
    """The file was written by a newer version of Thrums than this one."""

    def __init__(self, message: str, version: int) -> None:
        super().__init__(message)
        self.version = version


class SaveRefusedError(Exception):
    """Saving was refused to protect an existing file. The message is meant for the user."""


@runtime_checkable
class DraftFormat(Protocol):
    """Reads and writes drafts in one file format."""

    @property
    def name(self) -> str:
        """Short name shown to the user, for example "Thrums draft"."""
        ...

    @property
    def extensions(self) -> tuple[str, ...]:
        """File extensions with the leading dot, lowercase, for example (".thrums",)."""
        ...

    def load(self, path: Path) -> Draft:
        """Read ``path``. Raises ``DraftFormatError`` with a message naming the file."""
        ...

    def save(self, draft: Draft, path: Path) -> None:
        """Write ``draft`` to ``path`` without risking the existing file."""
        ...
