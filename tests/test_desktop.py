"""Desktop integration files (SPEC 14.3): launcher, file type, icon, installer."""

from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tests.helpers import load_fixture
from thrums.io.native import dumps
from thrums.resources import DESKTOP_DIR

ROOT = Path(__file__).resolve().parents[1]
MIME_NS = "{http://www.freedesktop.org/standards/shared-mime-info}"


def test_desktop_entry() -> None:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # type: ignore[assignment,method-assign]
    parser.read(DESKTOP_DIR / "thrums.desktop", encoding="utf-8")
    entry = parser["Desktop Entry"]
    assert entry["Type"] == "Application"
    assert entry["Name"] == "Thrums"
    assert entry["Exec"] == "thrums gui %F"
    assert entry["Icon"] == "thrums"
    assert "application/x-thrums;" in entry["MimeType"]
    assert "—" not in (DESKTOP_DIR / "thrums.desktop").read_text(encoding="utf-8")


def test_mime_type_matches_thrums_files() -> None:
    root = ET.parse(DESKTOP_DIR / "thrums.xml").getroot()
    (mime,) = root.findall(f"{MIME_NS}mime-type")
    assert mime.get("type") == "application/x-thrums"
    assert [g.get("pattern") for g in mime.findall(f"{MIME_NS}glob")] == ["*.thrums"]
    (match,) = mime.iter(f"{MIME_NS}match")
    head = dumps(load_fixture("twill_2_2").draft)[:64]
    value = match.get("value")
    assert value is not None
    assert value in head  # the magic matches what Thrums writes


def test_icon_is_a_valid_svg(qapp: object) -> None:
    from PySide6.QtSvg import QSvgRenderer

    assert QSvgRenderer(str(DESKTOP_DIR / "thrums.svg")).isValid()


@pytest.mark.skipif(shutil.which("install") is None, reason="needs coreutils install")
def test_install_script(tmp_path: Path) -> None:
    env = {**os.environ, "XDG_DATA_HOME": str(tmp_path), "PATH": os.environ["PATH"]}
    script = ROOT / "scripts" / "install-desktop.sh"
    subprocess.run([str(script)], check=True, env=env, capture_output=True)
    assert (tmp_path / "applications" / "thrums.desktop").is_file()
    assert (tmp_path / "mime" / "packages" / "thrums.xml").is_file()
    assert (tmp_path / "icons" / "hicolor" / "scalable" / "apps" / "thrums.svg").is_file()
    subprocess.run([str(script), "--uninstall"], check=True, env=env, capture_output=True)
    assert not (tmp_path / "applications" / "thrums.desktop").exists()
