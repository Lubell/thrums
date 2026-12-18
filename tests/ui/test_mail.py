"""Opening an email (DECISIONS 2026-12-18): what the email program really receives. A
stand-in xdg-open writes down its argument; no real program opens."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

import pytest
from PySide6.QtGui import QDesktopServices
from pytestqt.qtbot import QtBot

from tests.ui.gui import open_window
from thrums import __version__
from thrums.app.feedback import feedback_text, system_name
from thrums.ui import mail
from thrums.ui.application import ThrumsApp


def _stand_in(folder: Path, monkeypatch: pytest.MonkeyPatch, script: str) -> Path:
    """Puts an xdg-open that runs ``script`` first on PATH; returns the file for its notes."""
    program = folder / "xdg-open"
    program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    return folder / "got"


def test_send_feedback_reaches_the_email_program_readable(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    got = _stand_in(tmp_path, monkeypatch, f'printf "%s" "$1" > "{tmp_path}/got"')
    # Qt's own way hands the text over half decoded, so it must not be used for email.
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: pytest.fail("used Qt"))
    w = open_window(thrums_app, qtbot)
    assert w.send_feedback()
    link = got.read_text(encoding="utf-8")
    address, _, query = link.partition("?")
    fields = dict(part.split("=", 1) for part in query.split("&"))
    assert address.startswith("mailto:")
    # As an email program reads it: decoded once, with real question marks and lines.
    assert unquote(fields["subject"]) == f"Feedback on Thrums {__version__}"
    body = unquote(fields["body"])
    assert body == feedback_text(__version__, system_name())
    assert body.startswith("What were you trying to do?\n\n\nWhat happened?\n")
    assert " " not in link
    assert "\n" not in link


def test_no_email_program_shows_the_address(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stand_in(tmp_path, monkeypatch, "exit 3")  # xdg-open: no program for this
    w = open_window(thrums_app, qtbot)
    errors: list[str] = []
    w.show_error = lambda title, text: errors.append(text)  # type: ignore[method-assign]
    assert not w.send_feedback()
    assert len(errors) == 1
    assert "You can email your feedback to" in errors[0]


def test_a_slow_email_program_counts_as_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stand_in(tmp_path, monkeypatch, "exec sleep 3")
    monkeypatch.setattr(mail, "WAIT_SECONDS", 0.1)
    assert mail.open_mail("mailto:test@example.com")


def test_without_xdg_open_nothing_opens(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert not mail.open_mail("mailto:test@example.com")
