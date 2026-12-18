"""Help > Send Feedback: a message to the maintainer, started with the details that help
(Thrums version, Linux distribution) and three questions. Nothing is sent by Thrums: the
link opens in the browser or mail program with the text filled in, for the weaver to read,
change and send.
"""

from __future__ import annotations

import platform
from urllib.parse import quote, urlencode

# Where feedback goes: an email to the maintainer, as most testers have no GitHub account
# (the user's choice, DECISIONS 2026-12-18). A web form's address can replace it here.
FEEDBACK_TO = "mailto:jlubell@posteo.net"

QUESTIONS = (
    "What were you trying to do?",
    "What happened?",
    "What did you expect?",
)


def system_name() -> str:
    """The Linux distribution as it names itself ("Ubuntu 24.04.1 LTS"), or what Python
    knows about the system when there is no os-release file."""
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        return platform.platform(terse=True)
    return info.get("PRETTY_NAME") or info.get("NAME") or platform.platform(terse=True)


def feedback_text(version: str, system: str) -> str:
    """The message to start from: the three questions with room for answers, then the
    details."""
    parts = [f"{q}\n\n\n" for q in QUESTIONS]
    return "".join(parts) + f"---\nThrums {version}\nSystem: {system}\n"


def feedback_link(version: str, system: str, to: str = FEEDBACK_TO) -> str:
    """The link that starts a feedback message to ``to`` (a web form or "mailto:")."""
    text = feedback_text(version, system)
    subject = f"Feedback on Thrums {version}"
    if to.startswith("mailto:"):
        # Mail programs want spaces as %20, not +.
        return f"{to}?{urlencode({'subject': subject, 'body': text}, quote_via=quote)}"
    return f"{to}?{urlencode({'title': subject, 'body': text})}"
