"""Open the person's email program with a message filled in (DECISIONS 2026-12-18).

Not with QDesktopServices: on desktops with a portal, Qt (6.12) hands the message over
only half decoded, so question marks and line breaks arrive as %3F and %0A. xdg-open
passes the whole link on, and the email program decodes it.
"""

from __future__ import annotations

import logging
import shutil
import subprocess

log = logging.getLogger(__name__)

WAIT_SECONDS = 2.0
"""How long xdg-open may take to say it failed. It can also stay open as long as the email
program does, so still running counts as opened."""


def open_mail(link: str) -> bool:
    """Open a ``mailto:`` link. False if there is no program to open it with."""
    opener = shutil.which("xdg-open")
    if opener is None:
        log.warning("cannot open an email: xdg-open is not installed")
        return False
    try:
        process = subprocess.Popen(
            [opener, link],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,  # closing Thrums leaves the email open
        )
    except OSError as exc:
        log.warning("cannot open an email: %s", exc)
        return False
    try:
        code = process.wait(WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        return True
    if code:
        log.warning("cannot open an email: xdg-open ended with code %d", code)
    return code == 0
