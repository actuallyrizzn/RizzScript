"""Who spoke when: one lane per speaker across the length of the recording."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QHelpEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..transcript import Turn, display_name, format_clock
from . import theme

LANE = 20
PAD = 12
AXIS = 18
LABEL_WIDTH = 184  # lines up with the transcript's margin
MIN_MARK = 3.0


class VoiceStrip(QWidget):
    turn_clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._turns: Sequence[Turn] = ()
        self._names: Mapping[str, str] = {}
        self._order: Mapping[str, int] = {}
        self._current = 0
        self._end = 1
        self._marks: QPixmap | None = None  # drawn once: there can be thousands
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Who spoke when")
        self.setAccessibleDescription(
            "A timeline of the recording. The transcript below has the same information as text."
        )

    def set_turns(self, turns: Sequence[Turn], order: Mapping[str, int]) -> None:
        """``turns`` must be indexed like the transcript's original turns."""
        self._turns, self._order = turns, order
        self._end = max((turn.end_ms for turn in turns), default=1) or 1
        self._marks = None
        self.setFixedHeight(PAD * 2 + LANE * len(order) + AXIS)
        self.update()

    def set_names(self, names: Mapping[str, str]) -> None:
        self._names = names
        self.update()

    def set_current(self, index: int) -> None:
        if index != self._current:
            self._current = index
            self.update()

    def mark_rect(self, index: int) -> QRectF:
        turn = self._turns[index]
        track = self.width() - LABEL_WIDTH - 24.0
        left = LABEL_WIDTH + track * turn.start_ms / self._end
        width = max(MIN_MARK, track * (turn.end_ms - turn.start_ms) / self._end)
        return QRectF(left, PAD + LANE * self._order[turn.speaker] + 4, width, LANE - 8)

    def turn_at(self, point: QPointF) -> int | None:
        """The nearest turn in the lane under ``point``, so thin marks are easy to hit."""
        best, distance = None, 8.0
        for index in range(len(self._turns)):
            rect = self.mark_rect(index)
            if not rect.top() - 4 <= point.y() <= rect.bottom() + 4:
                continue
            gap = max(rect.left() - point.x(), point.x() - rect.right(), 0.0)
            if gap < distance:
                best, distance = index, gap
        return best

    def paintEvent(self, _event: QPaintEvent) -> None:
        colors = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(colors.panel))
        painter.fillRect(0, self.height() - 1, self.width(), 1, QColor(colors.line))
        if not self._turns:
            return
        right = self.width() - 24.0
        metrics = QFontMetricsF(self.font())
        for label, lane in self._order.items():
            middle = PAD + LANE * lane + LANE / 2
            painter.fillRect(
                QRectF(LABEL_WIDTH, middle, right - LABEL_WIDTH, 1), QColor(colors.line)
            )
            name = metrics.elidedText(
                display_name(label, self._names), Qt.TextElideMode.ElideRight, LABEL_WIDTH - 44.0
            )
            painter.setPen(QColor(colors.ink))
            painter.drawText(
                QRectF(28, middle - LANE / 2, LABEL_WIDTH - 40, LANE),
                Qt.AlignmentFlag.AlignVCenter,
                name,
            )
        if self._marks is None:
            self._marks = self._draw_marks()
        painter.drawPixmap(0, 0, self._marks)

        if self._current < len(self._turns):
            x = self.mark_rect(self._current).left()
            bottom = PAD + LANE * len(self._order)
            painter.fillRect(QRectF(x - 1, PAD - 4, 2, bottom - PAD + 8), QColor(colors.ink))

        axis = QRectF(LABEL_WIDTH, PAD + LANE * len(self._order) + 2, right - LABEL_WIDTH, AXIS + 4)
        painter.setPen(QColor(colors.muted))
        painter.drawText(axis, Qt.AlignmentFlag.AlignLeft, "0:00")
        painter.drawText(axis, Qt.AlignmentFlag.AlignRight, format_clock(self._end))

    def _draw_marks(self) -> QPixmap:
        ratio = self.devicePixelRatioF()
        marks = QPixmap(self.size() * ratio)
        marks.setDevicePixelRatio(ratio)
        marks.fill(Qt.GlobalColor.transparent)
        painter = QPainter(marks)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for index, turn in enumerate(self._turns):
            painter.setBrush(theme.voice_color(self._order[turn.speaker]))
            painter.drawRoundedRect(self.mark_rect(index), 1.5, 1.5)
        painter.end()
        return marks

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._marks = None
        super().resizeEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        # A light/dark switch arrives as a style or palette change.
        self._marks = None
        super().changeEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        over = self.turn_at(event.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        index = self.turn_at(event.position())
        if index is not None and event.button() == Qt.MouseButton.LeftButton:
            self.turn_clicked.emit(index)

    def event(self, event: QEvent) -> bool:
        if isinstance(event, QHelpEvent) and event.type() == QEvent.Type.ToolTip:
            index = self.turn_at(QPointF(event.pos()))
            if index is None:
                QToolTip.hideText()
            else:
                turn = self._turns[index]
                span = f"{format_clock(turn.start_ms)} to {format_clock(turn.end_ms)}"
                QToolTip.showText(
                    event.globalPos(), f"{display_name(turn.speaker, self._names)}, {span}", self
                )
            return True
        return super().event(event)
