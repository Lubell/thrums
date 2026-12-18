"""scripts/phone-preview.sh with a made-up adb, npm and npx (DECISIONS 2026-12-16).

The script's own PATH holds only the plain tools it uses and these fakes, so each test
decides whether adb is installed and which phones it reports. The fakes write each call
to a log; nothing reaches a real phone, and nothing is built or served.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "phone-preview.sh"

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux only")

TOOLS = [
    "bash", "awk", "grep", "sed", "tail", "head", "tr", "mktemp", "rm", "dirname",
    "basename", "cat", "env",
]  # fmt: skip

FAKE = """#!/usr/bin/env bash
printf '%s %s\\n' "$(basename "$0")" "$*" >> "$FAKE_LOG"
case "$(basename "$0") $1" in
  "adb devices") printf 'List of devices attached\\n%b' "$FAKE_DEVICES" ;;
  "adb shell") echo "Pixel 6a" ;;
  "adb push") [ -s "$2" ] || exit 1 ;;
  "npx vite") echo "serving" ;;
esac
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def run(
    tmp_path: Path, *args: str, devices: str = "", adb: bool = True, serial: str = ""
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for tool in TOOLS:
        found = shutil.which(tool)
        assert found, tool
        link = bin_dir / tool
        if not link.exists():
            link.symlink_to(found)
    for fake in ["adb", "npm", "npx"] if adb else ["npm", "npx"]:
        path = bin_dir / fake
        path.write_text(FAKE)
        path.chmod(0o755)
    log = tmp_path / "log"
    log.touch()
    env = {
        "PATH": str(bin_dir),
        "HOME": str(tmp_path),
        "FAKE_LOG": str(log),
        "FAKE_DEVICES": devices,
        "THRUMS_PHONE_PORT": str(_free_port()),
    }
    if serial:
        env["ANDROID_SERIAL"] = serial
    result = subprocess.run(
        [shutil.which("bash") or "bash", str(SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return result, log.read_text().splitlines()


def test_without_adb_it_says_how_to_install_it(tmp_path: Path) -> None:
    result, _ = run(tmp_path, adb=False)
    assert result.returncode == 1
    assert "adb is not installed" in result.stderr
    assert "sudo apt install adb" in result.stderr


def test_without_a_phone_it_says_how_to_connect_one(tmp_path: Path) -> None:
    result, calls = run(tmp_path)
    assert result.returncode == 1
    assert "No phone found" in result.stderr
    assert "USB debugging" in result.stderr
    assert "Build number 7 times" in result.stderr
    assert not any(c.startswith("npm") for c in calls), "nothing is built"


def test_a_phone_that_has_not_allowed_the_computer(tmp_path: Path) -> None:
    result, _ = run(tmp_path, devices="ABC123\\tunauthorized\\n")
    assert result.returncode == 1
    assert "tap Allow" in result.stderr


def test_a_phone_that_is_not_answering(tmp_path: Path) -> None:
    result, _ = run(tmp_path, devices="ABC123\\toffline\\n")
    assert result.returncode == 1
    assert "plug it in again" in result.stderr


def test_two_phones_need_a_choice(tmp_path: Path) -> None:
    devices = "ABC123\\tdevice\\nXYZ789\\tdevice\\n"
    result, _ = run(tmp_path, devices=devices)
    assert result.returncode == 1
    assert "More than one phone" in result.stderr
    assert "ANDROID_SERIAL=ABC123" in result.stderr
    chosen, _ = run(tmp_path, "--check", devices=devices, serial="XYZ789")
    assert chosen.returncode == 0, chosen.stderr
    assert "(XYZ789)" in chosen.stdout


def test_check_only_finds_the_phone(tmp_path: Path) -> None:
    result, calls = run(tmp_path, "--check", devices="ABC123\\tdevice\\n")
    assert result.returncode == 0, result.stderr
    assert "Phone found: Pixel 6a (ABC123)." in result.stdout
    assert calls == ["adb devices", "adb shell getprop ro.product.model"]


def test_a_full_run(tmp_path: Path) -> None:
    if not (ROOT / ".venv" / "bin" / "python").exists():
        pytest.skip("needs the project's environment (uv sync) for the sample drafts")
    result, calls = run(tmp_path, devices="ABC123\\tdevice\\n")
    assert result.returncode == 0, result.stderr
    port = next(c.split()[-1] for c in calls if c.startswith("adb reverse tcp:"))
    # Built, two samples copied to the Download folder, the port reversed, the address
    # printed, the preview served, and the reverse removed at the end.
    assert "npm run build" in calls
    pushes = [c for c in calls if c.startswith("adb push")]
    assert len(pushes) == 2
    assert pushes[0].endswith(" /sdcard/Download/Point twill.thrums")
    assert pushes[1].endswith(" /sdcard/Download/handwritten_liftplan.wif")
    assert f"adb reverse {port} {port}" in calls
    assert f"  http://localhost:{port.removeprefix('tcp:')}" in result.stdout.splitlines()
    assert any(c.startswith("npx vite preview") for c in calls)
    assert calls[-1] == f"adb reverse --remove {port}"
    assert "Point twill.thrums" in result.stdout


def test_the_script_is_executable() -> None:
    assert os.access(SCRIPT, os.X_OK)
