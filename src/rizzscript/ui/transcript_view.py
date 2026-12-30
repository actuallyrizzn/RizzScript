"""The transcript editor.

The document holds only what was said. Speaker names and timestamps are painted in
the margin from properties stored on each text block. That is what lets a rename or a
timestamp toggle leave the user's edits alone. Block properties also take part in
undo and are copied when a paragraph is split, so margin and text stay in step.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace

from PySide6.QtCore import QMimeData, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFontMetricsF,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextBlock,
    QTextBlockFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)
from PySide6.QtWidgets import QMenu, QTextEdit, QWidget

from ..transcript import Turn, display_name, format_clock, render_text, speakers_in
from . import theme

MARGIN_WIDTH = 184
MAX_COLUMNS = 76
TURN_SPACING = 16

_TURN = int(QTextFormat.Property.UserProperty.value) + 1
_SPEAKER = _TURN + 1


class TranscriptView(QTextEdit):
    current_turn_changed = Signal(int)
    speakers_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._source: tuple[Turn, ...] = ()
        self._names: Mapping[str, str] = {}
        self._order: dict[str, int] = {}
        self._show_timestamps = True
        self._margin = _Margin(self)
        self.setAcceptRichText(False)
        self.setFont(theme.script_font())
        self.setFrameShape(QTextEdit.Shape.NoFrame)
        self.setAccessibleName("Transcript")
        self.setTabChangesFocus(True)
        self.setAcceptDrops(False)  # so a recording dropped here reaches the window
        self.document().setDocumentMargin(20)
        self.verticalScrollBar().valueChanged.connect(self._margin.update)
        self.document().documentLayout().update.connect(self._margin.update)
        self.textChanged.connect(self._margin.update)
        self.cursorPositionChanged.connect(self._on_cursor_moved)

    # Content

    def set_transcript(self, turns: Sequence[Turn]) -> None:
        self._source = tuple(turns)
        self._order = {label: i for i, label in enumerate(speakers_in(turns))}
        self.clear()
        self.document().setUndoRedoEnabled(False)
        cursor = QTextCursor(self.document())
        for index, turn in enumerate(turns):
            block = QTextBlockFormat()
            block.setBottomMargin(TURN_SPACING)
            block.setLineHeight(125, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            block.setProperty(_TURN, index)
            block.setProperty(_SPEAKER, turn.speaker)
            if index == 0:
                cursor.setBlockFormat(block)
            else:
                cursor.insertBlock(block)
            cursor.insertText(" ".join(turn.text.split()))
        self.document().setUndoRedoEnabled(True)
        self.document().setModified(False)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def turns(self) -> list[Turn]:
        """The transcript as edited. Paragraphs split from one turn are joined again."""
        result: list[Turn] = []
        previous = None
        for block in self._blocks():
            index, speaker = _turn_of(block), _speaker_of(block)
            text = block.text().strip()
            if not text or index is None:
                continue
            if index == previous and result[-1].speaker == speaker:
                result[-1] = replace(result[-1], text=f"{result[-1].text}\n{text}")
            else:
                result.append(replace(self._source[index], speaker=speaker, text=text))
            previous = index
        return result

    def current_speakers(self) -> dict[int, str]:
        """Who has each original turn now. Turns that were deleted are missing."""
        return {
            index: _speaker_of(block)
            for block in self._blocks()
            if (index := _turn_of(block)) is not None and block.length() > 1
        }

    def speaker_order(self) -> dict[str, int]:
        """Each label's fixed position, which decides its colour."""
        return self._order

    def set_names(self, names: Mapping[str, str]) -> None:
        self._names = names
        self._margin.update()

    def set_timestamps_visible(self, visible: bool) -> None:
        self._show_timestamps = visible
        self._margin.update()

    def go_to_turn(self, index: int) -> None:
        """Put the cursor on a turn and bring it to the top of the view."""
        for block in self._blocks():
            if _turn_of(block) == index:
                self.setTextCursor(QTextCursor(block))
                top = self.document().documentLayout().blockBoundingRect(block).top()
                self.verticalScrollBar().setValue(int(top) - 12)
                self.setFocus()
                return

    def assign_speaker(self, speaker: str) -> None:
        """Give the selected turns, or the turn at the cursor, to another speaker."""
        cursor = self.textCursor()
        first = self.document().findBlock(cursor.selectionStart())
        last = self.document().findBlock(cursor.selectionEnd())
        while _starts_mid_turn(first):
            first = first.previous()
        while _starts_mid_turn(last.next()):
            last = last.next()
        edit = QTextCursor(first)
        edit.setPosition(last.position(), QTextCursor.MoveMode.KeepAnchor)
        change = QTextBlockFormat()
        change.setProperty(_SPEAKER, speaker)
        edit.mergeBlockFormat(change)
        self._margin.update()
        self.speakers_changed.emit()

    # Find and replace

    def replace_all(self, needle: str, replacement: str, flags: QTextDocument.FindFlag) -> int:
        """Replace every match as a single undo step and return how many there were."""
        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        count = 0
        match = self.document().find(needle, 0, flags)
        while not match.isNull():
            match.insertText(replacement)
            count += 1
            match = self.document().find(needle, match, flags)
        edit.endEditBlock()
        return count

    def match_positions(self, needle: str, flags: QTextDocument.FindFlag) -> list[int]:
        positions = []
        match = self.document().find(needle, 0, flags) if needle else QTextCursor()
        while not match.isNull():
            positions.append(match.selectionStart())
            match = self.document().find(needle, match, flags)
        return positions

    # Qt overrides

    def createMimeDataFromSelection(self) -> QMimeData:
        """Copy several turns with their speakers, but part of one turn as bare text."""
        cursor = self.textCursor()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        picked = []
        for block in self._blocks():
            text = block.text()[max(0, start - block.position()) : max(0, end - block.position())]
            index = _turn_of(block)
            if text.strip() and index is not None:
                turn = self._source[index]
                picked.append(replace(turn, speaker=_speaker_of(block), text=text.strip()))
        data = QMimeData()
        if len(picked) > 1:
            data.setText(render_text(picked, self._names, timestamps=False))
        else:
            data.setText(cursor.selectedText().replace("\u2029", "\n"))
        return data

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if not self.textCursor().hasSelection():
            self.setTextCursor(self.cursorForPosition(event.pos()))
        menu = self.build_menu()
        menu.exec(event.globalPos())
        menu.deleteLater()

    def build_menu(self) -> QMenu:
        menu = self.createStandardContextMenu()
        menu.addSeparator()
        speakers = menu.addMenu("Change speaker to")
        for label in self._order:
            action = speakers.addAction(display_name(label, self._names).replace("&", "&&"))
            action.triggered.connect(lambda _checked, label=label: self.assign_speaker(label))
        return menu

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._layout_margins()
        super().resizeEvent(event)
        self._margin.setGeometry(0, 0, MARGIN_WIDTH, self.height())

    def set_point_size(self, size: int) -> None:
        self.setFont(theme.script_font(size))
        self._layout_margins()
        self._margin.update()

    # Internals

    def _layout_margins(self) -> None:
        """Hold lines to a readable length by giving spare width to the right margin."""
        column = QFontMetricsF(self.font()).horizontalAdvance("n") * MAX_COLUMNS + 40
        spare = self.width() - MARGIN_WIDTH - self.verticalScrollBar().sizeHint().width() - column
        self.setViewportMargins(MARGIN_WIDTH, 0, max(0, int(spare)), 0)

    def _on_cursor_moved(self) -> None:
        index = _turn_of(self.textCursor().block())
        self._margin.update()
        if index is not None:
            self.current_turn_changed.emit(index)

    def _blocks(self) -> Iterator[QTextBlock]:
        block = self.document().begin()
        while block.isValid():
            yield block
            block = block.next()

    def paint_margin(self, painter: QPainter, height: int) -> None:
        colors = theme.current()
        layout = self.document().documentLayout()
        offset = self.verticalScrollBar().value()
        name_font = self.window().font()
        name_font.setBold(True)
        time_font = self.window().font()
        name_metrics, time_metrics = QFontMetricsF(name_font), QFontMetricsF(time_font)
        line = QFontMetricsF(self.font()).height() * 1.25
        width = MARGIN_WIDTH - 34.0

        block = self.cursorForPosition(self.viewport().rect().topLeft()).block()
        while _starts_mid_turn(block):
            block = block.previous()
        while block.isValid():
            rect = layout.blockBoundingRect(block)
            top = rect.top() - offset
            if top > height:
                break
            index = _turn_of(block)
            if index is not None and not _starts_mid_turn(block):
                speaker = _speaker_of(block)
                bar = QRectF(16, top + 3, 4, max(line - 4, rect.height() - TURN_SPACING - 4))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(theme.voice_color(self._order.get(speaker, len(self._order))))
                painter.drawRoundedRect(bar, 2, 2)

                clock = format_clock(self._source[index].start_ms) if self._show_timestamps else ""
                clock_width = time_metrics.horizontalAdvance(clock) + 8 if clock else 0.0
                name = display_name(speaker, self._names)
                # A long name gets its own line, unless the turn is too short to have two.
                below = (
                    name_metrics.horizontalAdvance(name) + clock_width > width
                    and rect.height() - TURN_SPACING > line * 1.5
                )
                room = width if below else width - clock_width
                name = name_metrics.elidedText(name, Qt.TextElideMode.ElideRight, room)
                painter.setFont(name_font)
                painter.setPen(QColor(colors.ink))
                painter.drawText(QRectF(28, top, width, line), Qt.AlignmentFlag.AlignVCenter, name)
                painter.setFont(time_font)
                painter.setPen(QColor(colors.muted))
                left = 28 if below else 28 + name_metrics.horizontalAdvance(name) + 8
                spot = QRectF(left, top + line * 0.8 if below else top, width, line)
                painter.drawText(spot, Qt.AlignmentFlag.AlignVCenter, clock)
            block = block.next()


class _Margin(QWidget):
    def __init__(self, view: TranscriptView) -> None:
        super().__init__(view)
        self._view = view

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(theme.current().page))
        self._view.paint_margin(painter, self.height())


def _turn_of(block: QTextBlock) -> int | None:
    value = block.blockFormat().property(_TURN)
    return int(value) if value is not None else None


def _speaker_of(block: QTextBlock) -> str:
    return str(block.blockFormat().property(_SPEAKER))


def _starts_mid_turn(block: QTextBlock) -> bool:
    """True when this paragraph carries on the turn of the paragraph before it."""
    before = block.previous()
    return (
        block.isValid()
        and before.isValid()
        and _turn_of(block) == _turn_of(before)
        and _speaker_of(block) == _speaker_of(before)
    )
