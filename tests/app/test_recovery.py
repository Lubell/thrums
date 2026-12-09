"""Recovery copies (SPEC 14.2)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.helpers import load_fixture
from thrums.app import recovery
from thrums.io.base import DraftFormatError


def _orphan(entry_id: str = "e1") -> recovery.RecoveryEntry:
    """A recovery copy left by a process that is no longer running."""
    recovery.write(entry_id, load_fixture("twill_2_2").draft, Path("/drafts/twill.thrums"))
    meta = recovery.recovery_dir() / f"{entry_id}.json"
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["pid"] = 0
    meta.write_text(json.dumps(data), encoding="utf-8")
    return next(e for e in recovery.pending() if e.id == entry_id)


def test_write_and_offer_back() -> None:
    entry = _orphan()
    assert entry.original == Path("/drafts/twill.thrums")
    assert entry.display_name == "twill.thrums"
    assert recovery.load(entry) == load_fixture("twill_2_2").draft


def test_running_sessions_are_not_offered() -> None:
    recovery.write("mine", load_fixture("twill_2_2").draft, None)
    assert recovery.pending() == []
    (entry,) = recovery.pending(include_running=True)
    assert entry.pid == os.getpid()
    assert entry.display_name == "2/2 twill"


def test_remove() -> None:
    entry = _orphan()
    recovery.remove(entry.id)
    assert recovery.pending() == []
    recovery.remove(entry.id)  # already gone: fine


def test_claim_takes_ownership() -> None:
    entry = _orphan()
    recovery.claim(entry)
    assert recovery.pending() == []


def test_damaged_metadata_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    _orphan("good")
    recovery.write("bad", load_fixture("twill_2_2").draft, None)
    (recovery.recovery_dir() / "bad.json").write_text("{nope", encoding="utf-8")
    assert [e.id for e in recovery.pending()] == ["good"]
    assert "bad.json" in caplog.text


def test_missing_metadata_still_offers_the_draft() -> None:
    recovery.write("lonely", load_fixture("twill_2_2").draft, None)
    (recovery.recovery_dir() / "lonely.json").unlink()
    (entry,) = recovery.pending()
    assert entry.original is None


def test_damaged_copy_raises_a_clear_error() -> None:
    entry = _orphan()
    entry.draft_path.write_text("{", encoding="utf-8")
    with pytest.raises(DraftFormatError):
        recovery.load(entry)


def test_newest_first() -> None:
    a = _orphan("a")
    b = _orphan("b")
    meta = recovery.recovery_dir() / "a.json"
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["saved_at"] = b.saved_at + 100
    meta.write_text(json.dumps(data), encoding="utf-8")
    assert [e.id for e in recovery.pending()] == [a.id, b.id]
