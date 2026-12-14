"""Recovery copies (SPEC 14.2)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.helpers import load_fixture
from thrums.app import recovery
from thrums.io import native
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


@pytest.mark.parametrize(
    "damage",
    [
        "{nope",  # cut off mid-write
        "[1, 2]",  # JSON, but not an object
        '{"saved_at": "yesterday", "pid": 0}',  # wrong types
        '{"pid": "abc"}',
        "",
    ],
)
def test_damaged_metadata_still_offers_the_draft(
    damage: str, caplog: pytest.LogCaptureFixture
) -> None:
    # The draft is what matters; a damaged note beside it must never hide it.
    _orphan("good")
    recovery.write("bad", load_fixture("twill_2_2").draft, Path("/drafts/x.thrums"))
    (recovery.recovery_dir() / "bad.json").write_text(damage, encoding="utf-8")
    entries = {e.id: e for e in recovery.pending()}
    assert set(entries) == {"good", "bad"}
    bad = entries["bad"]
    assert (bad.original, bad.pid, bad.display_name) == (None, 0, "Untitled draft")
    assert recovery.load(bad) == load_fixture("twill_2_2").draft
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


def test_no_recovery_folder_means_nothing_to_offer(tmp_path: Path) -> None:
    assert recovery.pending(tmp_path / "never-made") == []


def test_a_copy_that_vanishes_while_listing_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    recovery.write("gone", load_fixture("twill_2_2").draft, None)
    (recovery.recovery_dir() / "gone.json").unlink()
    real_stat = Path.stat

    def stat(self: Path, **kwargs: object) -> os.stat_result:
        if self.name == "gone.thrums":
            raise FileNotFoundError(self)
        return real_stat(self, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "stat", stat)
    assert recovery.pending() == []


def test_remove_survives_a_file_it_cannot_delete(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    entry = _orphan()

    def refuse(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(13, "Permission denied", str(self))

    with monkeypatch.context() as m:
        m.setattr(Path, "unlink", refuse)
        recovery.remove(entry.id)  # no crash while closing a window
    assert "could not remove recovery file" in caplog.text
    assert [e.id for e in recovery.pending()] == [entry.id]  # still there to offer


def test_claim_survives_a_write_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    entry = _orphan()

    def fail(path: Path, text: str) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(native, "atomic_write_text", fail)
    recovery.claim(entry)
    assert "could not update recovery file" in caplog.text


@pytest.mark.parametrize(
    ("raised", "alive"),
    [
        (None, True),  # the process answers: still running
        (ProcessLookupError(), False),
        (PermissionError(), True),  # exists, but belongs to another user
        (OSError(), False),
    ],
)
def test_whether_the_session_that_wrote_a_copy_is_running(
    raised: BaseException | None, alive: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    def kill(pid: int, sig: int) -> None:
        assert sig == 0  # only asks; never signals
        if raised is not None:
            raise raised

    entry = _orphan()
    meta = recovery.recovery_dir() / f"{entry.id}.json"
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["pid"] = 999_999_999
    meta.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(os, "kill", kill)
    offered = [e.id for e in recovery.pending()]
    assert offered == ([] if alive else [entry.id])
    assert [e.id for e in recovery.pending(include_running=True)] == [entry.id]
