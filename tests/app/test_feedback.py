"""Help > Send Feedback: the link it opens (no network: Thrums sends nothing)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from thrums.app.feedback import FEEDBACK_TO, feedback_link, feedback_text, system_name


def test_the_message_asks_three_questions_and_gives_the_details() -> None:
    text = feedback_text("0.9.1", "Ubuntu 24.04.1 LTS")
    assert text.splitlines() == [
        "What were you trying to do?",
        "",
        "",
        "What happened?",
        "",
        "",
        "What did you expect?",
        "",
        "",
        "---",
        "Thrums 0.9.1",
        "System: Ubuntu 24.04.1 LTS",
    ]


def test_feedback_opens_a_new_github_issue_filled_in() -> None:
    assert FEEDBACK_TO == "https://github.com/Lubell/thrums/issues/new"
    link = urlsplit(feedback_link("0.9.1", "Fedora Linux 41 (Workstation Edition)"))
    assert (link.scheme, link.netloc, link.path) == (
        "https",
        "github.com",
        "/Lubell/thrums/issues/new",
    )
    query = parse_qs(link.query)
    assert query["title"] == ["Feedback on Thrums 0.9.1"]
    assert query["body"] == [feedback_text("0.9.1", "Fedora Linux 41 (Workstation Edition)")]


def test_an_email_address_can_take_its_place() -> None:
    link = feedback_link("0.9.1", "Debian GNU/Linux 12 (bookworm)", to="mailto:test@example.com")
    assert link.startswith("mailto:test@example.com?subject=Feedback%20on%20Thrums%200.9.1&body=")
    assert "+" not in link  # spaces as %20, which every mail program reads
    body = parse_qs(urlsplit(link).query)["body"][0]
    assert body == feedback_text("0.9.1", "Debian GNU/Linux 12 (bookworm)")


def test_the_system_is_named_from_os_release(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "platform.freedesktop_os_release",
        lambda: {"NAME": "Arch Linux", "PRETTY_NAME": "Arch Linux"},
    )
    assert system_name() == "Arch Linux"

    def missing() -> dict[str, str]:
        raise OSError("no os-release")

    monkeypatch.setattr("platform.freedesktop_os_release", missing)
    monkeypatch.setattr("platform.platform", lambda terse=False: "Linux-6.8")
    assert system_name() == "Linux-6.8"
