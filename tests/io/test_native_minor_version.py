"""Minor format versions (DECISIONS 2026-12-18, file formats): additive changes must not
lock older versions out. A draft with a newer minor version opens, without what this
version does not know, and says so; only a newer major version is refused."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from thrums.bridge import close, open_bytes
from thrums.cli import main
from thrums.core.schema import known_only
from thrums.io.native import (
    CURRENT_MINOR_VERSION,
    CURRENT_VERSION,
    NEWER_MINOR_NOTE,
    DraftFormatError,
    NewerVersionError,
    draft_and_notes_from_dict,
    draft_from_dict,
    draft_to_dict,
    load,
    load_with_notes,
    save,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "formats" / "draft-v5.thrums"


def _current() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["version"] == CURRENT_VERSION
    return data


def _from_the_future(data: dict[str, Any]) -> dict[str, Any]:
    """``data`` as a later minor version might write it: new optional fields at every
    level, including inside a yarn, whose schema allows no others."""
    out = copy.deepcopy(data)
    out["minor_version"] = CURRENT_MINOR_VERSION + 1
    out["future_field"] = {"anything": [1, 2, 3]}
    out["meta"]["future_field"] = "x"
    out["loom"]["future_field"] = 4
    out["palette"][0]["future_field"] = True
    yarn = next(iter(out["yarns"].values()))
    yarn["future_field"] = "a new fact about the yarn"
    yarn["put_up"]["future_field"] = 1
    if yarn.get("colors"):
        yarn["colors"][0]["future_field"] = "x"
    return out


def test_this_version_writes_no_minor_version_while_it_is_0() -> None:
    assert CURRENT_MINOR_VERSION == 0
    data = draft_to_dict(draft_from_dict(_current()))
    assert data["version"] == CURRENT_VERSION
    assert "minor_version" not in data  # format 5 files are unchanged


def test_a_newer_minor_version_opens_without_what_is_new_and_says_so() -> None:
    plain = draft_from_dict(_current())
    draft, notes = draft_and_notes_from_dict(_from_the_future(_current()))
    assert draft == plain
    assert notes == [NEWER_MINOR_NOTE]
    assert NEWER_MINOR_NOTE == (
        "This draft was saved by a newer version of Thrums. It opened, but some details "
        "this version does not know about were left out. If you save over the file, they "
        "are lost. Update Thrums to keep them."
    )


def test_the_same_minor_version_has_no_note_and_stays_strict() -> None:
    assert draft_and_notes_from_dict(_current())[1] == []
    data = _current()
    data["minor_version"] = CURRENT_MINOR_VERSION
    assert draft_and_notes_from_dict(data)[1] == []
    # A yarn field this version should know, but does not, is still an error.
    next(iter(data["yarns"].values()))["future_field"] = 1
    with pytest.raises(DraftFormatError, match="future_field"):
        draft_from_dict(data)


def test_a_newer_minor_version_still_checks_what_it_knows() -> None:
    data = _from_the_future(_current())
    data["num_ends"] = -1
    with pytest.raises(DraftFormatError, match="cannot be negative"):
        draft_from_dict(data)
    data = _from_the_future(_current())
    next(iter(data["yarns"].values()))["put_up"]["grams"] = -5
    with pytest.raises(DraftFormatError, match="put_up"):
        draft_from_dict(data)


@pytest.mark.parametrize(("value", "message"), [(-1, "0 or more"), ("1", "minor version")])
def test_a_bad_minor_version_is_refused(value: object, message: str) -> None:
    data = _current()
    data["minor_version"] = value
    with pytest.raises(DraftFormatError, match=message):
        draft_from_dict(data)


def test_a_newer_major_version_is_refused_in_plain_words(tmp_path: Path) -> None:
    data = _current()
    data["version"] = CURRENT_VERSION + 1
    path = tmp_path / "Towel.thrums"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(NewerVersionError) as exc:
        load(path)
    assert exc.value.version == CURRENT_VERSION + 1
    assert str(exc.value) == (
        f"{path}: this draft was written by a newer version of Thrums, and this version "
        "cannot open it. Update Thrums to open it."
    )


def test_saving_drops_what_was_left_out(tmp_path: Path) -> None:
    path = tmp_path / "Towel.thrums"
    path.write_text(json.dumps(_from_the_future(_current())), encoding="utf-8")
    draft, notes = load_with_notes(path)
    assert notes == [NEWER_MINOR_NOTE]
    save(draft, path)  # allowed: same major version, and the note warned
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "minor_version" not in saved
    assert "future_field" not in json.dumps(saved)
    assert load_with_notes(path) == (draft, [])


def test_the_cli_and_the_web_app_pass_the_note_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "Towel.thrums"
    text = json.dumps(_from_the_future(_current()))
    path.write_text(text, encoding="utf-8")
    assert main(["show", str(path)]) == 0
    assert f"note: {NEWER_MINOR_NOTE}" in capsys.readouterr().err
    opened = open_bytes(text.encode(), "Towel.thrums")
    assert opened["ok"]
    assert opened["summary"]["notes"] == [NEWER_MINOR_NOTE]
    close(opened["doc_id"])


def test_known_only_leaves_out_unknown_properties_where_the_schema_allows_none() -> None:
    yarn = {
        "id": "test/x",
        "name": "X",
        "fiber": "COTTON",
        "new": 1,
        "count": {"system": "COTTON", "singles": 8, "ply": 2, "new": 2},
        "colors": [{"r": 1, "g": 2, "b": 3, "new": 3}],
        "put_up": {"grams": 50, "length": 100, "new": 4},
    }
    kept, dropped = known_only(yarn, "yarn", "yarn")
    assert dropped == ["new", "count.new", "colors.1.new", "put_up.new"]
    assert kept == {
        "id": "test/x",
        "name": "X",
        "fiber": "COTTON",
        "count": {"system": "COTTON", "singles": 8, "ply": 2},
        "colors": [{"r": 1, "g": 2, "b": 3}],
        "put_up": {"grams": 50, "length": 100},
    }
    # Values it cannot judge are kept, for the schema check to refuse.
    assert known_only({"id": 5, "count": "8/2"}, "yarn", "yarn") == (
        {"id": 5, "count": "8/2"},
        [],
    )
