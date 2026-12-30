from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent, QHelpEvent
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLineEdit, QMessageBox, QToolTip
from pytestqt.qtbot import QtBot

from rizzscript import __main__, naming, transcription
from rizzscript.config import Settings, load_settings
from rizzscript.errors import UserFacingError
from rizzscript.naming import Suggestion
from rizzscript.transcript import Turn
from rizzscript.transcription import Stage
from rizzscript.ui import theme
from rizzscript.ui.main_window import MainWindow
from rizzscript.ui.settings_dialog import SettingsDialog
from rizzscript.ui.tasks import Task

Choice = QMessageBox.StandardButton


def contrast(one: str, two: str) -> float:
    def luminance(color: str) -> float:
        parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((luminance(one), luminance(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("t", [theme.LIGHT, theme.DARK], ids=["light", "dark"])
def test_colours_meet_wcag_aa(t: theme.Theme) -> None:
    for surface in (t.page, t.panel):
        assert contrast(t.ink, surface) >= 4.5
        assert contrast(t.muted, surface) >= 4.5
        assert contrast(t.control, surface) >= 3
    assert contrast(t.problem, t.page) >= 4.5
    assert contrast(t.ink, t.selection) >= 4.5


def test_ninth_voice_is_neutral_not_a_repeat() -> None:
    colours = [theme.voice_color(i).name() for i in range(9)]
    assert len(set(colours)) == 9


# Tasks


def test_unexpected_errors_reach_the_user(qtbot: QtBot) -> None:
    def work(_cancelled: threading.Event, _report: Any) -> None:
        raise ZeroDivisionError("oops")

    task = Task(work)
    with qtbot.waitSignal(task.failed) as signal:
        task.start()
    assert "oops" in str(signal.args[0])


def test_a_cancelled_task_stays_silent(qtbot: QtBot) -> None:
    release = threading.Event()
    task = Task(lambda _cancelled, _report: release.wait(5))
    with qtbot.assertNotEmitted(task.succeeded, wait=100):
        task.start()
        task.cancel()
        release.set()


# Transcribing


def test_first_run_asks_for_a_key(qtbot: QtBot, tmp_path: Path) -> None:
    window = MainWindow(tmp_path / "none.json")
    qtbot.addWidget(window)
    window.show()
    assert window.start_page.action.text() == "Add API key…"
    window.transcribe(tmp_path / "call.mp3")
    assert window.banner.isVisible()
    assert window.pages.currentWidget() is window.start_page


def test_transcribe_from_file_to_editor(
    window: MainWindow,
    qtbot: QtBot,
    turns: list[Turn],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proceed = threading.Event()

    def fake(path: Path, key: str, *, on_stage: Any, cancelled: threading.Event) -> list[Turn]:
        assert key == "aai-key"
        on_stage(Stage.TRANSCRIBING)
        proceed.wait(5)
        return turns

    monkeypatch.setattr(transcription, "transcribe", fake)
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *_a: (str(tmp_path / "call.mp3"), "")
    )
    qtbot.mouseClick(window.start_page.action, Qt.MouseButton.LeftButton)
    assert window.pages.currentWidget() is window.working_page
    assert not window.open_action.isEnabled()
    qtbot.waitUntil(lambda: window.working_page._stage.text() == "Transcribing")
    proceed.set()
    qtbot.waitUntil(lambda: window.pages.currentWidget() is window.transcript_page)
    assert window.view.turns() == turns
    assert window.isWindowModified()
    assert window.windowTitle().startswith("call.mp3")


def test_failure_keeps_the_open_transcript_and_can_retry(
    opened: MainWindow,
    qtbot: QtBot,
    turns: list[Turn],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[Path] = []

    def fail(path: Path, *_args: Any, **_kwargs: Any) -> list[Turn]:
        calls.append(path)
        raise UserFacingError("Offline.")

    monkeypatch.setattr(transcription, "transcribe", fail)
    opened._unsaved = False
    opened.transcribe(Path("next.mp3"))
    qtbot.waitUntil(opened.banner.isVisible)
    assert opened.pages.currentWidget() is opened.transcript_page
    assert opened.view.turns() == turns
    opened._unsaved = False
    opened.banner._act()
    qtbot.waitUntil(lambda: len(calls) == 2)
    qtbot.waitUntil(opened.banner.isVisible)


def test_cancelling_returns_to_the_start(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[threading.Event] = []

    def wait(*_args: Any, cancelled: threading.Event, **_kwargs: Any) -> list[Turn]:
        cancelled.wait(5)
        return []

    monkeypatch.setattr(transcription, "transcribe", wait)
    window.transcribe(Path("call.mp3"))
    assert window._transcription is not None
    seen.append(window._transcription._cancelled)
    window.working_page.cancel_requested.emit()
    assert seen[0].is_set()
    assert window.pages.currentWidget() is window.start_page


def test_dropping_files(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[Path] = []
    monkeypatch.setattr(window, "transcribe", opened.append)
    buttons, keys = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    action = Qt.DropAction.CopyAction
    data = {}
    for name in ("talk.MP3", "notes.pdf"):
        data[name] = QMimeData()
        data[name].setUrls([QUrl.fromLocalFile(f"/recordings/{name}")])

    good = QDragEnterEvent(QPointF(5, 5), action, data["talk.MP3"], buttons, keys)
    window.dragEnterEvent(good)
    assert good.isAccepted()
    window.dragLeaveEvent(QDragLeaveEvent())
    bad = QDragEnterEvent(QPointF(5, 5), action, data["notes.pdf"], buttons, keys)
    bad.ignore()
    window.dragEnterEvent(bad)
    assert not bad.isAccepted()
    for name in data:
        window.dropEvent(QDropEvent(QPointF(5, 5), action, data[name], buttons, keys))
    assert [p.name for p in opened] == ["talk.MP3"]


# Naming


def test_typing_a_name_updates_the_saved_text(opened: MainWindow, tmp_path: Path) -> None:
    opened.panel._rows["A"].name.setText("Dana")
    assert opened._write(tmp_path / "out.txt")
    saved = (tmp_path / "out.txt").read_text(encoding="utf-8")
    assert saved.startswith("[00:00:01] Dana: Morning, Lewis.\n")
    # Version 2 replaced the label everywhere, including inside what people said.
    assert "Speaker A is an odd thing to say." in saved


def test_suggestions_never_overwrite_typed_names(
    opened: MainWindow, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(_turns: list[Turn], people: list[str], **kwargs: Any) -> dict[str, Suggestion]:
        assert people == ["Dana", "Lewis"]
        assert kwargs["api_key"] == "openai-key"
        return {"A": Suggestion("Danny", "Sounds like it."), "B": Suggestion("Lewis", "Greeted.")}

    monkeypatch.setattr(naming, "suggest_names", fake)
    opened.panel._rows["A"].name.setText("Dana")
    opened.panel.candidates.setText("Dana, Lewis")
    opened.panel.suggest.click()
    assert opened.panel.cancel.isVisible()
    qtbot.waitUntil(lambda: opened._naming is None)
    assert opened.panel.names() == {"A": "Dana", "B": "Lewis"}
    assert opened.panel._rows["A"].note.text() == "Suggested Danny: Sounds like it."
    assert opened.panel.status.text().startswith("Filled in 1 name.")
    opened.panel.apply_suggestions({"A": Suggestion(None, "Unclear.")})
    assert opened.panel.status.text().startswith("No new names")


def test_naming_failure_and_cancel(
    opened: MainWindow, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise UserFacingError("Bad key.", needs_settings=True)

    monkeypatch.setattr(naming, "suggest_names", fail)
    opened.suggest_names([])
    qtbot.waitUntil(opened.banner.isVisible)
    assert opened.banner._action.text() == "Open settings"
    assert opened.panel.suggest.isVisible()

    release = threading.Event()
    monkeypatch.setattr(naming, "suggest_names", lambda *_a, **_k: release.wait(5))
    opened.suggest_names([])
    opened.panel.cancel.click()
    release.set()
    assert opened._naming is None
    assert opened.panel.suggest.isVisible()


def test_naming_without_a_key(opened: MainWindow) -> None:
    opened._settings = Settings("aai-key")
    opened.panel.suggest.click()
    assert opened.banner.isVisible()
    assert opened._naming is None


# Saving


def test_save_asks_once_then_reuses_the_file(
    opened: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def choose(_parent: Any, _title: str, suggestion: str, _filter: str) -> tuple[str, str]:
        asked.append(suggestion)
        return str(tmp_path / "minutes"), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose)
    opened.view.textCursor().insertText("Žižek ☕ ")
    assert opened.save()
    assert not opened.isWindowModified()
    opened.timestamps_box.setChecked(False)
    assert opened.isWindowModified()
    assert opened.save()
    assert asked == [str(tmp_path / "call.txt")]
    saved = (tmp_path / "minutes.txt").read_text(encoding="utf-8")
    assert saved.startswith("Speaker A: Žižek ☕ Morning")


def test_failed_save_is_reported(
    opened: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not opened._write(tmp_path / "missing" / "out.txt")
    assert opened.banner.isVisible()
    assert opened._unsaved
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: ("", ""))
    assert not opened.save()


@pytest.mark.parametrize(
    ("choice", "closes"), [(Choice.Cancel, False), (Choice.Discard, True), (Choice.Save, True)]
)
def test_closing_with_unsaved_work(
    opened: MainWindow,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    choice: QMessageBox.StandardButton,
    closes: bool,
) -> None:
    monkeypatch.setattr(opened, "_ask_to_save", lambda: choice)
    opened._saved_to = tmp_path / "out.txt"
    assert opened.close() is closes
    assert (tmp_path / "out.txt").exists() is (choice == Choice.Save)


def test_opening_another_recording_can_be_called_off(
    opened: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(opened, "_ask_to_save", lambda: Choice.Cancel)
    opened.transcribe(Path("next.mp3"))
    assert opened._transcription is None


# Find and replace


def test_find_steps_and_wraps(opened: MainWindow, qtbot: QtBot) -> None:
    bar = opened.find_bar
    bar.open()
    bar.find_edit.setText("morning")
    assert bar.status.text() == "2 matches"
    for expected in ("1 of 2", "2 of 2", "1 of 2"):
        qtbot.keyClick(bar.find_edit, Qt.Key.Key_Return)
        assert bar.status.text() == expected
    bar.step(backward=True)
    assert bar.status.text() == "2 of 2"
    bar.match_case.setChecked(True)
    assert bar.status.text() == "No matches"
    assert not bar._replace_all.isEnabled()
    qtbot.keyClick(bar.find_edit, Qt.Key.Key_Escape)
    assert not bar.isVisible()


def test_replace_one_then_all(opened: MainWindow) -> None:
    bar = opened.find_bar
    bar.match_case.setChecked(True)
    bar.find_edit.setText("Morning")
    bar.replace_edit.setText("Evening")
    bar.replace_one()  # finds the first match
    assert opened.view.turns()[0].text == "Morning, Lewis."
    bar.replace_one()
    assert opened.view.turns()[0].text == "Evening, Lewis."
    bar.replace_all()
    assert opened.view.turns()[1].text.startswith("Evening, Dana.")
    assert bar.status.text() == "Replaced 1"


def test_find_starts_from_the_selection(opened: MainWindow) -> None:
    opened.view.moveCursor(
        opened.view.textCursor().MoveOperation.EndOfWord,
        opened.view.textCursor().MoveMode.KeepAnchor,
    )
    opened.find_bar.open(replace=True)
    assert opened.find_bar.find_edit.text() == "Morning"
    assert opened.find_bar.status.text() == "1 of 2"


# Timeline


def test_strip_click_moves_the_transcript(opened: MainWindow, qtbot: QtBot) -> None:
    strip = opened.strip
    centre = strip.mark_rect(2).center()
    qtbot.mouseMove(strip, centre.toPoint())
    qtbot.mouseClick(strip, Qt.MouseButton.LeftButton, pos=centre.toPoint())
    assert opened.view.textCursor().block().text() == "It is."
    assert strip._current == 2
    assert strip.turn_at(QPointF(600, centre.y())) is None


def test_strip_tooltip(opened: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(QToolTip, "showText", lambda _pos, text, _widget: shown.append(text))
    opened.panel._rows["A"].name.setText("Dana")
    for point in (opened.strip.mark_rect(2).center().toPoint(), QPoint(600, 5)):
        opened.strip.event(QHelpEvent(QEvent.Type.ToolTip, point, point))
    assert shown == ["Dana, 1:01:01 to 1:01:05"]


def test_reassigning_a_turn_updates_the_counts(opened: MainWindow, qtbot: QtBot) -> None:
    opened.view.go_to_turn(1)
    opened.view.assign_speaker("A")
    assert opened.panel._rows["B"].stats.text() == "0 turns, 0:00"
    opened.view.undo()
    qtbot.waitUntil(lambda: opened.panel._rows["B"].stats.text() == "1 turn, 0:04")


# View, settings, start-up


def test_view_options(opened: MainWindow) -> None:
    opened.panel_action.trigger()
    assert not opened.panel.isVisible()
    opened.wrap_action.trigger()
    assert opened.view.lineWrapMode() == opened.view.LineWrapMode.NoWrap
    size = opened.view.font().pointSize()
    opened._zoom(1)
    assert opened.view.font().pointSize() == size + 1
    opened._zoom(100)
    assert opened.view.font().pointSize() == 28
    opened.grab()


def test_settings_dialog(qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "from-env")
    dialog = SettingsDialog(Settings("a", "b"), tmp_path / "config.json")
    qtbot.addWidget(dialog)
    assert dialog.assemblyai.echoMode() == QLineEdit.EchoMode.Password
    dialog._show_keys(True)
    assert dialog.assemblyai.echoMode() == QLineEdit.EchoMode.Normal
    dialog.assemblyai.setText(" new ")
    dialog.model.clear()
    assert dialog.settings() == Settings("new", "b")


def test_saving_settings(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SettingsDialog, "exec", lambda _self: QDialog.DialogCode.Rejected)
    window.open_settings()
    monkeypatch.setattr(SettingsDialog, "exec", lambda _self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(SettingsDialog, "settings", lambda _self: Settings(""))
    window.open_settings()
    assert load_settings(window._config_path) == Settings("")
    assert window.start_page.action.text() == "Add API key…"
    window._config_path = window._config_path / "not-a-folder" / "config.json"
    window.open_settings()
    assert window.banner.isVisible()


def test_about(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(QMessageBox, "about", lambda _parent, _title, text: shown.append(text))
    window._about()
    assert re.search(r"RizzScript \d", shown[0])


def test_main_starts_the_app(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(__main__, "QApplication", lambda _argv: qapp)
    monkeypatch.setattr(__main__, "default_config_path", lambda: tmp_path / "config.json")
    monkeypatch.setattr(QApplication, "exec", lambda *_a: 0)
    monkeypatch.chdir(tmp_path)
    assert __main__.main() == 0
    quits: list[object] = []
    monkeypatch.setattr(__main__.QTimer, "singleShot", lambda _ms, slot: quits.append(slot))
    monkeypatch.setattr("sys.argv", ["rizzscript", "--check"])
    assert __main__.main() == 0
    assert quits == [qapp.quit]
    assert theme.script_font().family() == "Courier Prime"
    theme.use(qapp, theme.DARK)
    assert theme.current() is theme.DARK
    theme.use(qapp, theme.LIGHT)
