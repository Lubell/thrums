"""The Ravelry groundwork in the window, without going online (DECISIONS 2026-12-18): the
yarn editor's Ravelry link and "Look up on Ravelry", the put-up and weight name, and
finding a yarn through a YarnSource (a fake one: no real source exists yet)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QUrl, QUrlQuery
from PySide6.QtWidgets import QDialog, QLabel
from pytestqt.qtbot import QtBot

from tests.fake_yarn_source import FakeYarnSource
from tests.ui.gui import open_window
from thrums.app import yarn_sources
from thrums.core.yarn import Fiber, YarnPutUp, load_yarn_file
from thrums.ui.application import ThrumsApp
from thrums.ui.dialogs.yarn_browser import YarnBrowser
from thrums.ui.dialogs.yarn_editor import YarnEditor
from thrums.ui.dialogs.yarn_lookup import YarnLookup
from thrums.ui.main_window import MainWindow


def _answer(dialog_type: type[QDialog], fill: Callable[[Any], bool]) -> Callable[[QDialog], bool]:
    def run(dialog: QDialog) -> bool:
        assert isinstance(dialog, dialog_type)
        return fill(dialog)

    return run


def _editor(thrums_app: ThrumsApp, qtbot: QtBot) -> YarnEditor:
    editor = YarnEditor(None, thrums_app.theme, yarns_dir=thrums_app.yarns_dir)
    qtbot.addWidget(editor)
    return editor


def test_look_up_on_ravelry_opens_its_search_in_the_browser(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    editor = _editor(thrums_app, qtbot)
    opened: list[QUrl] = []

    def record(url: QUrl) -> bool:
        opened.append(url)
        return True

    editor.open_url = record  # type: ignore[method-assign]
    editor.brand.setText("Test Mill")
    editor.name.setText("Cotton 8/2 & more")
    assert editor.look_up_on_ravelry()
    (url,) = opened
    assert (url.scheme(), url.host(), url.path()) == ("https", "www.ravelry.com", "/yarns/search")
    assert QUrlQuery(url.fragment()).queryItemValue(
        "query", QUrl.ComponentFormattingOption.FullyDecoded
    ) == ("Test Mill Cotton 8/2 & more")


def test_the_ravelry_link_put_up_and_weight_name_are_saved(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    editor = _editor(thrums_app, qtbot)
    editor.name.setText("Test DK")
    editor.fiber.setCurrentIndex(editor.fiber.findData(Fiber.WOOL))
    assert editor.grist.text() == "Give a count to see the grist."
    editor.put_up_grams.setValue(50)
    assert not editor.ok.isEnabled()
    assert "both the weight and the length" in editor.problem.text()
    editor.put_up_length.setValue(120)
    editor.put_up_unit.setCurrentIndex(editor.put_up_unit.findData("m"))
    # No count: the grist comes from the ball, exactly.
    assert editor.grist.text() == "2,400 m/kg, 1,191 yd/lb, from the put-up"
    editor.weight_class.setText("DK")
    editor.link.setText("ravelry dk")
    assert not editor.ok.isEnabled()
    assert "web address" in editor.problem.text()
    editor.link.setText("https://example.com/yarns/test-dk")
    assert editor.ok.isEnabled()
    path = editor.save_to_my_yarns()
    assert path is not None
    (yarn,) = load_yarn_file(path)
    assert yarn.put_up == YarnPutUp(50, 120, "m")
    assert (yarn.weight_class, yarn.link) == ("DK", "https://example.com/yarns/test-dk")
    # Opened again, the editor shows them.
    again = YarnEditor(yarn, thrums_app.theme)
    qtbot.addWidget(again)
    assert (again.put_up_grams.value(), again.put_up_length.value()) == (50, 120)
    assert again.put_up_unit.currentData() == "m"
    assert (again.weight_class.text(), again.link.text()) == ("DK", yarn.link)
    assert again.yarn() == yarn


def test_no_online_source_is_offered_until_one_exists(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    assert yarn_sources.SOURCES == []
    w = open_window(thrums_app, qtbot)

    def look(dialog: YarnBrowser) -> bool:
        assert dialog.source_buttons == []
        return False

    w.run_dialog = _answer(YarnBrowser, look)  # type: ignore[method-assign, assignment]
    w.ask_yarn_library()


def test_searching_shows_text_only_and_reports_problems(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    source = FakeYarnSource()
    lookup = YarnLookup(source, yarns_dir=thrums_app.yarns_dir)
    qtbot.addWidget(lookup)
    assert not lookup.add_button.isEnabled()
    assert not lookup.run_search()  # nothing typed: nothing sent
    assert source.searches == []
    lookup.search.setText("test mill")
    assert lookup.run_search()
    assert [f.name for f in lookup.results()] == ["Test Cotton 8/2", "Test Blend"]
    assert lookup.status.text() == "2 yarns found. Choose one to add."
    assert lookup.details.text().splitlines() == [
        "Test Cotton 8/2",
        "Company: Test Mill",
        "Weight: Test weight class",
        "Ball or skein: 227 g, 840 yd",
        "WPI: 28",
        "Fiber: 100% Cotton",
        "https://example.com/yarns/test-cotton",
    ]
    # Text only: no picture anywhere in the dialog.
    assert all(label.pixmap().isNull() for label in lookup.findChildren(QLabel))
    lookup.search.setText("nothing like it")
    assert lookup.run_search()
    assert lookup.status.text() == "No yarns found. Try fewer or other words."
    assert not lookup.add_button.isEnabled()
    source.fail_with = "no connection"
    assert not lookup.run_search()
    assert lookup.status.text() == "Could not search Ravelry: no connection"


def test_finding_a_yarn_adds_it_to_my_yarns_marked_from_ravelry(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w: MainWindow = open_window(thrums_app, qtbot)
    source = FakeYarnSource()
    picked: list[str] = []

    def in_lookup(lookup: YarnLookup) -> bool:
        # What was typed in the browser is searched straight away.
        assert source.searches == ["blend"]
        assert lookup.chosen() is not None
        return lookup.add_chosen()

    def in_browser(browser: YarnBrowser) -> bool:
        (button,) = browser.source_buttons
        assert button.text() == "Find on Ravelry..."
        browser.search.setText("blend")
        w.run_dialog = _answer(YarnLookup, in_lookup)  # type: ignore[method-assign, assignment]
        button.click()
        chosen = browser.chosen()
        assert chosen is not None
        picked.append(chosen.id)
        return False

    w.run_dialog = _answer(YarnBrowser, in_browser)  # type: ignore[method-assign, assignment]
    dialog = YarnBrowser(thrums_app.yarns, w, sources=[source], find_online=w.find_yarn_online)
    qtbot.addWidget(dialog)
    in_browser(dialog)
    assert picked == ["ravelry/other-test-mill-test-blend"]
    yarn = thrums_app.yarns.get("ravelry/other-test-mill-test-blend")
    assert yarn is not None
    assert (yarn.source, yarn.fiber, yarn.put_up) == (
        "Ravelry",
        Fiber.BLEND,
        YarnPutUp(50, 150, "m"),
    )
    assert load_yarn_file(thrums_app.yarns_dir / "ravelry--other-test-mill-test-blend.json") == [
        yarn
    ]
    assert "from Ravelry" in w.statusBar().currentMessage()
