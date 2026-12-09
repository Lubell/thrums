"""Fixtures for GUI tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtWidgets import QApplication

from thrums.app.settings import Settings
from thrums.ui.application import ThrumsApp


@pytest.fixture
def thrums_app(qapp: QApplication) -> Iterator[ThrumsApp]:
    app = ThrumsApp(qapp, Settings(grain=False))
    yield app
    for w in list(app.windows):
        w.close_without_prompt()
    qapp.processEvents()
