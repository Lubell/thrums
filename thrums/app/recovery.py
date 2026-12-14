"""Autosave copies for crash recovery (SPEC 14.2).

Each open document with unsaved changes is copied every 60 seconds to
``$XDG_STATE_HOME/thrums/recovery/ID.thrums``, with ``ID.json`` beside it
recording where the draft came from. A clean close deletes both. At startup,
copies left behind by a session that is no longer running are offered back.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from thrums.core.model import Draft
from thrums.io import native
from thrums.paths import state_dir

log = logging.getLogger(__name__)

AUTOSAVE_INTERVAL_S = 60


def recovery_dir() -> Path:
    return state_dir() / "recovery"


@dataclass(frozen=True)
class RecoveryEntry:
    id: str
    draft_path: Path  # the recovery copy
    original: Path | None  # the file the draft was opened from or saved to, if any
    title: str
    saved_at: float  # seconds since the epoch
    pid: int

    @property
    def display_name(self) -> str:
        if self.original is not None:
            return self.original.name
        return self.title or "Untitled draft"


def new_id() -> str:
    return uuid.uuid4().hex


def _meta_path(folder: Path, entry_id: str) -> Path:
    return folder / f"{entry_id}.json"


def _draft_path(folder: Path, entry_id: str) -> Path:
    return folder / f"{entry_id}{native.EXTENSION}"


def write(entry_id: str, draft: Draft, original: Path | None, folder: Path | None = None) -> Path:
    """Write (or overwrite) the recovery copy for ``entry_id``. Returns its path."""
    folder = folder or recovery_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = _draft_path(folder, entry_id)
    native.atomic_write_text(path, native.dumps(draft))
    meta = {
        "original": str(original) if original is not None else None,
        "title": draft.meta.title,
        "saved_at": time.time(),
        "pid": os.getpid(),
    }
    native.atomic_write_text(_meta_path(folder, entry_id), json.dumps(meta, indent=2) + "\n")
    return path


def remove(entry_id: str, folder: Path | None = None) -> None:
    folder = folder or recovery_dir()
    for path in (_draft_path(folder, entry_id), _meta_path(folder, entry_id)):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            log.warning("could not remove recovery file %s: %s", path, exc)


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by someone else
    except OSError:
        return False
    return True


def pending(folder: Path | None = None, *, include_running: bool = False) -> list[RecoveryEntry]:
    """Recovery copies left by sessions that are no longer running, newest first.

    Copies belonging to a running Thrums (this one or another) are skipped
    unless ``include_running`` is set. A copy whose metadata is missing or damaged is
    still offered, as an untitled draft from an unknown file, so the work is never
    hidden (DECISIONS 2026-12-14); damaged metadata is logged.
    """
    folder = folder or recovery_dir()
    if not folder.is_dir():
        return []
    entries: list[RecoveryEntry] = []
    for draft_path in sorted(folder.glob(f"*{native.EXTENSION}")):
        entry_id = draft_path.stem
        meta_path = _meta_path(folder, entry_id)
        entry: RecoveryEntry | None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            original = meta.get("original")
            entry = RecoveryEntry(
                id=entry_id,
                draft_path=draft_path,
                original=Path(original) if isinstance(original, str) else None,
                title=str(meta.get("title") or ""),
                saved_at=float(meta.get("saved_at") or draft_path.stat().st_mtime),
                pid=int(meta.get("pid") or 0),
            )
        except FileNotFoundError:
            entry = _without_meta(entry_id, draft_path)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            log.warning("damaged recovery file %s, offering its draft anyway: %s", meta_path, exc)
            entry = _without_meta(entry_id, draft_path)
        if entry is None:
            continue  # the copy itself vanished meanwhile
        if not include_running and _alive(entry.pid):
            continue
        entries.append(entry)
    entries.sort(key=lambda e: e.saved_at, reverse=True)
    return entries


def _without_meta(entry_id: str, draft_path: Path) -> RecoveryEntry | None:
    """An entry for a copy whose metadata cannot be used; None if the copy is gone."""
    try:
        saved_at = draft_path.stat().st_mtime
    except OSError:
        return None
    return RecoveryEntry(entry_id, draft_path, None, "", saved_at, pid=0)


def load(entry: RecoveryEntry) -> Draft:
    """The recovered draft. Raises ``DraftFormatError`` if the copy is damaged."""
    return native.load(entry.draft_path)


def claim(entry: RecoveryEntry, folder: Path | None = None) -> None:
    """Mark ``entry`` as belonging to this process (so another Thrums will not offer it)."""
    folder = folder or recovery_dir()
    meta_path = _meta_path(folder, entry.id)
    meta = {
        "original": str(entry.original) if entry.original else None,
        "title": entry.title,
        "saved_at": entry.saved_at,
        "pid": os.getpid(),
    }
    try:
        native.atomic_write_text(meta_path, json.dumps(meta, indent=2) + "\n")
    except OSError as exc:
        log.warning("could not update recovery file %s: %s", meta_path, exc)
