from __future__ import annotations

import os

# Set before Qt loads, and overriding any desktop value, so tests never open windows.
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from pytestqt.qtbot import QtBot

from rizzscript.config import Settings, save_settings
from rizzscript.transcript import Turn
from rizzscript.ui import theme
from rizzscript.ui.main_window import MainWindow

Choice = QMessageBox.StandardButton


@pytest.fixture(autouse=True)
def no_keys_in_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASSEMBLYAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


@pytest.fixture(scope="session", autouse=True)
def app_theme(qapp: QApplication) -> None:
    """Load the bundled font: offscreen Qt has no system fonts on Windows."""
    theme.install(qapp)


@pytest.fixture
def turns() -> list[Turn]:
    return [
        Turn("A", 1_000, 4_000, "Morning, Lewis."),
        Turn("B", 4_500, 9_000, "Morning, Dana. Speaker A is an odd thing to say."),
        Turn("A", 3_661_000, 3_665_000, "It is."),
    ]


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MainWindow:
    # A real dialog would wait for an answer for ever.
    monkeypatch.setattr(MainWindow, "_ask_to_save", lambda _self: Choice.Discard)
    config = tmp_path / "settings" / "config.json"
    save_settings(Settings("aai-key", "openai-key"), config)
    result = MainWindow(config)
    qtbot.addWidget(result)
    result.show()
    return result


@pytest.fixture
def opened(window: MainWindow, turns: list[Turn], tmp_path: Path) -> MainWindow:
    """A window showing a finished transcript."""
    window._on_transcribed(tmp_path / "call.mp3", turns)
    return window
