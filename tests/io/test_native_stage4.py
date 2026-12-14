"""Stage 4: round trips, .bak copies, newer-version protection, migration, corrupt files."""

from __future__ import annotations

import copy
import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture
from tests.strategies import drafts
from thrums.cli import main
from thrums.core.model import Draft
from thrums.io import FORMATS, format_for_path, native
from thrums.io.base import DraftFormat, DraftFormatError, NewerVersionError, SaveRefusedError
from thrums.io.native import (
    CURRENT_VERSION,
    MIGRATIONS,
    NativeFormat,
    backup_path,
    draft_from_dict,
    dumps,
    file_version,
    load,
    migrate,
    save,
)


def _plain() -> Draft:
    return load_fixture("plain_weave").draft


def _twill() -> Draft:
    return load_fixture("twill_2_2").draft


def _newer_file(path: Path) -> str:
    data = json.loads(dumps(_twill()))
    data["version"] = CURRENT_VERSION + 1
    data["cloth"] = {"sett_epcm": 8.0}  # something this version does not know
    text = json.dumps(data)
    path.write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------- round trips


@given(drafts())
def test_any_draft_survives_save_and_load(draft: Draft) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "d.thrums"
        save(draft, path)
        assert load(path) == draft


@given(drafts())
def test_output_is_stable(draft: Draft) -> None:
    """Saving what was loaded writes the same bytes, so files diff cleanly."""
    text = dumps(draft)
    assert dumps(draft_from_dict(json.loads(text))) == text


def test_native_format_implements_the_interface(tmp_path: Path) -> None:
    fmt = NativeFormat()
    assert isinstance(fmt, DraftFormat)
    path = tmp_path / "d.thrums"
    fmt.save(_twill(), path)
    assert fmt.load(path) == _twill()


@pytest.mark.parametrize("name", ["a.thrums", "A.THRUMS", "dir.x/b.Thrums"])
def test_format_for_path_by_extension(name: str) -> None:
    assert isinstance(format_for_path(Path(name)), NativeFormat)
    assert format_for_path(Path(name)) in FORMATS


def test_format_for_unknown_extension() -> None:
    # Was "old.wif" until stage 12 made .wif a known format.
    with pytest.raises(
        DraftFormatError, match=r"unknown file type \.dtx; Thrums opens \.thrums, \.wif"
    ):
        format_for_path(Path("old.dtx"))


# ---------------------------------------------------------------- .bak copies


def test_first_save_makes_no_backup(tmp_path: Path) -> None:
    path = tmp_path / "d.thrums"
    save(_plain(), path)
    assert not backup_path(path).exists()
    assert backup_path(path).name == "d.thrums.bak"


def test_backup_holds_the_previous_version(tmp_path: Path) -> None:
    path = tmp_path / "d.thrums"
    save(_plain(), path)
    first = path.read_bytes()
    save(_twill(), path)
    assert backup_path(path).read_bytes() == first
    second = path.read_bytes()
    save(_plain(), path)
    assert backup_path(path).read_bytes() == second
    assert load(path) == _plain()


def test_backup_can_be_turned_off(tmp_path: Path) -> None:
    path = tmp_path / "d.thrums"
    save(_plain(), path)
    save(_twill(), path, backup=False)
    assert not backup_path(path).exists()


def test_overwriting_a_foreign_file_backs_it_up(tmp_path: Path) -> None:
    path = tmp_path / "notes.thrums"
    path.write_bytes(b"\x00 not a draft")
    save(_plain(), path)
    assert backup_path(path).read_bytes() == b"\x00 not a draft"


def test_failed_backup_leaves_everything_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "d.thrums"
    save(_plain(), path)
    before = path.read_bytes()

    def boom(fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", boom)
    with pytest.raises(OSError, match="disk full"):
        save(_twill(), path)
    assert path.read_bytes() == before
    assert os.listdir(tmp_path) == ["d.thrums"]


@pytest.mark.skipif(not hasattr(os, "fchmod"), reason="POSIX permissions")
def test_save_keeps_file_permissions(tmp_path: Path) -> None:
    path = tmp_path / "d.thrums"
    save(_plain(), path)
    path.chmod(0o640)
    save(_twill(), path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert stat.S_IMODE(backup_path(path).stat().st_mode) == 0o640


@pytest.mark.skipif(not hasattr(os, "fchmod"), reason="POSIX permissions")
def test_new_file_gets_normal_permissions(tmp_path: Path) -> None:
    """mkstemp creates 0600 files; a saved draft should look like any other new file."""
    old = os.umask(0o022)
    try:
        save(_plain(), tmp_path / "d.thrums")
    finally:
        os.umask(old)
    assert stat.S_IMODE((tmp_path / "d.thrums").stat().st_mode) == 0o644


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_save_through_a_symlink_updates_the_target(tmp_path: Path) -> None:
    real = tmp_path / "real.thrums"
    link = tmp_path / "link.thrums"
    save(_plain(), real)
    link.symlink_to(real)
    save(_twill(), link)
    assert link.is_symlink()
    assert load(real) == _twill()
    assert load(backup_path(real)) == _plain()


# ---------------------------------------------------------------- newer versions


def test_loading_a_newer_file_says_so(tmp_path: Path) -> None:
    path = tmp_path / "new.thrums"
    _newer_file(path)
    with pytest.raises(NewerVersionError) as exc:
        load(path)
    assert exc.value.version == CURRENT_VERSION + 1
    message = str(exc.value)
    assert message.startswith(f"{path}: ")
    assert "written by a newer version of Thrums" in message
    assert "Update Thrums to open it." in message


def test_saving_over_a_newer_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "new.thrums"
    original = _newer_file(path)
    with pytest.raises(SaveRefusedError, match="Save to a new file instead"):
        save(_plain(), path)
    assert path.read_text(encoding="utf-8") == original
    assert os.listdir(tmp_path) == ["new.thrums"]


def test_refusal_holds_even_without_backup(tmp_path: Path) -> None:
    path = tmp_path / "new.thrums"
    original = _newer_file(path)
    with pytest.raises(SaveRefusedError):
        save(_plain(), path, backup=False)
    assert path.read_text(encoding="utf-8") == original


def test_cli_will_not_convert_over_a_newer_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "twill.thrums"
    save(_twill(), src)
    out = tmp_path / "new.thrums"
    original = _newer_file(out)
    code = main(["convert", str(src), "--to", "liftplan", "-o", str(out), "--force"])
    assert code == 2
    assert "newer version of Thrums" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('{"format": "thrums", "version": 1}', 1),
        ('{"format": "thrums", "version": 7}', 7),
        ('{"format": "thrums", "version": "7"}', None),
        ('{"format": "thrums", "version": true}', None),
        ('{"format": "other", "version": 7}', None),
        ("[1, 2]", None),
        ("{not json", None),
    ],
)
def test_file_version(tmp_path: Path, content: str, expected: int | None) -> None:
    path = tmp_path / "f.thrums"
    path.write_text(content, encoding="utf-8")
    assert file_version(path) == expected


def test_file_version_of_missing_file(tmp_path: Path) -> None:
    assert file_version(tmp_path / "nope.thrums") is None


# ---------------------------------------------------------------- migration


def test_every_older_version_has_a_migration() -> None:
    assert sorted(MIGRATIONS) == list(range(1, CURRENT_VERSION))


def test_current_version_needs_no_migration() -> None:
    data = json.loads(dumps(_twill()))
    assert migrate(data) == data
    assert migrate(data) is not data


def _version_1_document() -> dict[str, Any]:
    """A real version 1 file (the stage 4 fixtures are version 1)."""
    data: dict[str, Any] = copy.deepcopy(load_fixture("twill_2_2").data)
    return data


def test_migrations_run_in_order_without_touching_the_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Scaffolding check with made-up versions 2 and 3."""
    calls: list[int] = []

    def one_to_two(d: dict[str, Any]) -> dict[str, Any]:
        calls.append(1)
        d["note2"] = True
        d["version"] = 2
        return d

    def two_to_three(d: dict[str, Any]) -> dict[str, Any]:
        calls.append(2)
        assert d["note2"]
        d["version"] = 3
        return d

    original = _version_1_document()
    assert original["version"] == 1
    monkeypatch.setattr(native, "CURRENT_VERSION", 3)
    monkeypatch.setattr(native, "MIGRATIONS", {1: one_to_two, 2: two_to_three})
    data = copy.deepcopy(original)
    out = migrate(data)
    assert calls == [1, 2]
    assert out["version"] == 3
    assert out["note2"] is True
    assert data == original
    calls.clear()
    assert migrate({**original, "version": 2, "note2": True})["version"] == 3
    assert calls == [2]


def test_missing_migration_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _version_1_document()
    monkeypatch.setattr(native, "CURRENT_VERSION", 2)
    monkeypatch.setattr(native, "MIGRATIONS", {})
    with pytest.raises(DraftFormatError, match="cannot open drafts saved in file version 1"):
        migrate(data)


def test_migration_must_set_the_version(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _version_1_document()
    monkeypatch.setattr(native, "CURRENT_VERSION", 2)
    monkeypatch.setattr(native, "MIGRATIONS", {1: lambda d: d})
    with pytest.raises(DraftFormatError, match="upgrading to version 2 failed"):
        migrate(data)


@pytest.mark.parametrize(
    ("version", "message"),
    [
        (0, "unsupported file version 0; versions start at 1"),
        (-3, "unsupported file version -3; versions start at 1"),
        ("1", "the file version must be a whole number, got '1'"),
        (True, "the file version must be a whole number, got True"),
        (1.0, "the file version must be a whole number, got 1.0"),
        (None, "the file version must be a whole number, got None"),
    ],
)
def test_bad_versions(version: Any, message: str) -> None:
    data = json.loads(dumps(_twill()))
    data["version"] = version
    with pytest.raises(DraftFormatError) as exc:
        draft_from_dict(data)
    assert str(exc.value) == message


def test_missing_version() -> None:
    data = json.loads(dumps(_twill()))
    del data["version"]
    with pytest.raises(DraftFormatError, match="the file has no 'version' field"):
        draft_from_dict(data)


# ---------------------------------------------------------------- corrupt files


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "the file is empty"),
        (b"  \n\t", "the file is empty"),
        (b"\xff\xfe\x00garbage", "not a text file"),
        (b"[" * 100_000 + b"]" * 100_000, "the file is damaged and cannot be read"),
        (b'{"format": "thrums", "version": 1', "damaged and cannot be read (line 1, column 34"),
        (b"null", "the file is not a Thrums draft"),
    ],
)
def test_corrupt_files_give_clear_errors(tmp_path: Path, content: bytes, message: str) -> None:
    path = tmp_path / "bad.thrums"
    path.write_bytes(content)
    with pytest.raises(DraftFormatError) as exc:
        load(path)
    assert str(exc.value).startswith(f"{path}: ")
    assert message in str(exc.value)


def test_folder_instead_of_file(tmp_path: Path) -> None:
    with pytest.raises(DraftFormatError, match="cannot read file"):
        load(tmp_path)


def test_truncated_file(tmp_path: Path) -> None:
    path = tmp_path / "cut.thrums"
    save(_twill(), path)
    text = path.read_text(encoding="utf-8")
    path.write_text(text[: len(text) // 2], encoding="utf-8")
    with pytest.raises(DraftFormatError, match="the file is damaged and cannot be read"):
        load(path)


_json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(-5, 70)
    | st.floats(allow_nan=False)
    | st.text(max_size=4),
    lambda inner: (
        st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=4), inner, max_size=3)
    ),
    max_leaves=8,
)


def _paths(value: Any, prefix: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    out = [prefix] if prefix else []
    if isinstance(value, dict):
        for key, item in value.items():
            out += _paths(item, (*prefix, key))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            out += _paths(item, (*prefix, i))
    return out


@given(st.data())
def test_any_damage_gives_a_draft_or_a_clear_error(data: st.DataObject) -> None:
    """Replace or delete parts of a valid file: never a traceback, only DraftFormatError."""
    doc = json.loads(
        dumps(load_fixture(data.draw(st.sampled_from(["twill_2_2", "twill_2_2_liftplan"]))).draft)
    )
    for _ in range(data.draw(st.integers(1, 3))):
        paths = _paths(doc)
        path = data.draw(st.sampled_from(paths))
        parent = doc
        for key in path[:-1]:
            parent = parent[key]
        if data.draw(st.booleans()):
            parent[path[-1]] = data.draw(_json_values)
        elif isinstance(parent, dict):
            del parent[path[-1]]
        else:
            parent.pop(path[-1])
        if not isinstance(doc, dict):
            break
    message = ""
    try:
        result = draft_from_dict(doc)
    except DraftFormatError as exc:
        message = str(exc)
        assert message
    else:
        assert isinstance(result, Draft)
        result.check_shapes()
        assert draft_from_dict(json.loads(dumps(result))) == result


@pytest.mark.parametrize(
    ("where", "value", "message"),
    [
        (("meta", "title"), ["a"], "meta title must be text, got ['a']"),
        (("loom", "name"), 5, "loom name must be text, got 5"),
        (("loom", "preset_id"), 5, "loom preset_id must be text, got 5"),
        (("loom", "weaving_width_cm"), "90", "loom weaving_width_cm must be a number, got '90'"),
        (("loom", "weaving_width_cm"), True, "loom weaving_width_cm must be a number, got True"),
        (("loom", "heddles_per_shaft"), [1, 2, 3, 2.5], "entry must be a whole number, got 2.5"),
        (("loom", "heddles_per_shaft"), "many", "heddles_per_shaft must be a list"),
        (("palette", 0, "color", "name"), 7, "palette color 0: name must be text, got 7"),
        (("palette", 0, "yarn_id"), {}, "palette color 0: yarn_id must be text, got {}"),
    ],
)
def test_wrong_types_are_reported_not_converted(
    where: tuple[Any, ...], value: Any, message: str
) -> None:
    data = json.loads(dumps(_twill()))
    parent = data
    for key in where[:-1]:
        parent = parent[key]
    parent[where[-1]] = value
    with pytest.raises(DraftFormatError) as exc:
        draft_from_dict(data)
    assert message in str(exc.value)


def test_optional_text_may_be_null() -> None:
    data = json.loads(dumps(_twill()))
    data["palette"][0]["color"]["name"] = None
    data["loom"]["preset_id"] = None
    assert draft_from_dict(data).palette[0].color.name is None
