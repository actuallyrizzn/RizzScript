from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QTextDocument
from pytestqt.qtbot import QtBot

from rizzscript.transcript import Turn
from rizzscript.ui.transcript_view import TranscriptView

NO_FLAGS = QTextDocument.FindFlag(0)


@pytest.fixture
def view(qtbot: QtBot, turns: list[Turn]) -> TranscriptView:
    result = TranscriptView()
    qtbot.addWidget(result)
    result.resize(900, 500)
    result.show()
    result.set_transcript(turns)
    return result


def select(view: TranscriptView, start: int, end: int) -> None:
    cursor = view.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    view.setTextCursor(cursor)


def test_unedited_text_comes_back_unchanged(view: TranscriptView, turns: list[Turn]) -> None:
    assert view.turns() == turns
    assert "Speaker B" not in view.toPlainText()


def test_edits_survive_renames_and_timestamp_toggles(view: TranscriptView) -> None:
    view.textCursor().insertText("Good ")
    view.set_names({"A": "Dana"})
    view.set_timestamps_visible(False)
    view.set_timestamps_visible(True)
    assert view.turns()[0].text == "Good Morning, Lewis."


def test_splitting_a_turn_keeps_it_one_turn(view: TranscriptView, qtbot: QtBot) -> None:
    select(view, 8, 8)
    qtbot.keyClick(view, Qt.Key.Key_Return)
    result = view.turns()
    assert len(result) == 3
    assert result[0].text == "Morning,\nLewis."
    view.grab()


def test_merging_and_undo_restore_the_speaker(
    view: TranscriptView, turns: list[Turn], qtbot: QtBot
) -> None:
    view.go_to_turn(1)
    qtbot.keyClick(view, Qt.Key.Key_Backspace)
    assert [t.speaker for t in view.turns()] == ["A", "A"]
    view.undo()
    assert view.turns() == turns


def test_deleted_turns_are_left_out(view: TranscriptView) -> None:
    view.selectAll()
    view.textCursor().removeSelectedText()
    assert view.turns() == []


def test_reassigning_a_turn_covers_all_its_paragraphs(view: TranscriptView, qtbot: QtBot) -> None:
    select(view, 8, 8)
    qtbot.keyClick(view, Qt.Key.Key_Return)
    with qtbot.waitSignal(view.speakers_changed):
        view.assign_speaker("B")
    assert [t.speaker for t in view.turns()] == ["B", "B", "A"]
    assert view.current_speakers() == {0: "B", 1: "B", 2: "A"}
    view.undo()
    assert [t.speaker for t in view.turns()] == ["A", "B", "A"]


def test_copying_several_turns_includes_names(view: TranscriptView) -> None:
    view.set_names({"A": "Dana"})
    select(view, 9, 23)
    assert view.createMimeDataFromSelection().text() == "Dana: Lewis.\nSpeaker B: Morning\n"


def test_copying_inside_one_turn_is_plain(view: TranscriptView) -> None:
    select(view, 0, 7)
    assert view.createMimeDataFromSelection().text() == "Morning"


def test_replace_all_is_one_undo_step(view: TranscriptView, turns: list[Turn]) -> None:
    assert view.replace_all("morning", "Good morning", NO_FLAGS) == 2
    assert view.turns()[1].text.startswith("Good morning, Dana.")
    view.undo()
    assert view.turns() == turns


def test_moving_the_cursor_reports_the_turn(view: TranscriptView, qtbot: QtBot) -> None:
    with qtbot.waitSignal(view.current_turn_changed) as signal:
        view.go_to_turn(2)
    assert signal.args == [2]


def test_context_menu_offers_the_speakers(view: TranscriptView) -> None:
    view.set_names({"B": "Lewis"})
    speakers = view.build_menu().actions()[-1].menu()
    assert [action.text() for action in speakers.actions()] == ["Speaker A", "Lewis"]
    speakers.actions()[1].trigger()
    assert view.turns()[0].speaker == "B"


def test_margin_paints_long_names(view: TranscriptView) -> None:
    before = view.grab().toImage()
    view.set_names({"A": "A name far too long to fit", "B": "Another name that is far too long"})
    assert view.grab().toImage() != before
