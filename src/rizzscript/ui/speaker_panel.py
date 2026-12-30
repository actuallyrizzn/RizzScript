"""The side panel for naming speakers, by hand or with suggestions."""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..naming import Suggestion, parse_candidates
from ..transcript import SpeakerStats, format_clock
from . import theme
from .widgets import button, styled_label


class _Swatch(QWidget):
    """The speaker's colour. Painted, so it follows light and dark."""

    def __init__(self, index: int) -> None:
        super().__init__()
        self._index = index
        self.setFixedSize(4, 16)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.voice_color(self._index)))
        painter.drawRoundedRect(self.rect(), 2, 2)


class _SpeakerRow(QWidget):
    def __init__(self, label: str, index: int) -> None:
        super().__init__()
        title = styled_label(f"Speaker {label}")
        self.stats = styled_label("", "muted")
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name")
        self.name.setAccessibleName(f"Name for speaker {label}")
        self.note = styled_label("", "muted", wrap=True)
        self.note.hide()

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(_Swatch(index))
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.stats)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addLayout(head)
        layout.addWidget(self.name)
        layout.addWidget(self.note)


class SpeakerPanel(QFrame):
    names_changed = Signal(dict)
    suggest_requested = Signal(list)
    cancel_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidePanel")
        self.setFixedWidth(312)
        self._rows: dict[str, _SpeakerRow] = {}

        self._list = QVBoxLayout()
        self._list.setSpacing(18)
        self.candidates = QLineEdit()
        self.candidates.setPlaceholderText("Dana, Lewis, …")
        people = QLabel("&People who might be on it (optional)")
        people.setBuddy(self.candidates)
        self.suggest = button("Suggest names", self._request)
        self.cancel = button("Cancel", self.cancel_requested.emit)
        self.cancel.hide()
        self.status = styled_label("", "muted", wrap=True)
        self.status.hide()

        body = QWidget()
        body.setObjectName("sidePanelBody")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        layout.addWidget(styled_label("Who’s speaking", "heading"))
        layout.addSpacing(4)
        layout.addLayout(self._list)
        layout.addSpacing(22)
        layout.addWidget(styled_label("Suggest names", "heading"))
        layout.addWidget(
            styled_label(
                "Finds names mentioned in the conversation. Sends the transcript’s text to OpenAI.",
                "muted",
                wrap=True,
            )
        )
        layout.addWidget(people)
        layout.addWidget(self.candidates)
        layout.addWidget(self.suggest)
        layout.addWidget(self.cancel)
        layout.addWidget(self.status)
        layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 0, 0, 0)
        outer.addWidget(scroll)

        self._clock = QElapsedTimer()
        self._ticker = QTimer(self, interval=1000)
        self._ticker.timeout.connect(self._tick)

    def set_speakers(self, order: Mapping[str, int]) -> None:
        for old in self._rows.values():
            self._list.removeWidget(old)
            old.hide()
            old.deleteLater()
        self._rows = {}
        for label, index in order.items():
            row = _SpeakerRow(label, index)
            row.name.textChanged.connect(self._emit_names)
            self._rows[label] = row
            self._list.addWidget(row)
        self.candidates.clear()
        self.set_busy(False)
        self.status.hide()

    def set_stats(self, stats: Mapping[str, SpeakerStats]) -> None:
        for label, row in self._rows.items():
            seen = stats.get(label, SpeakerStats(0, 0))
            turns = "1 turn" if seen.turns == 1 else f"{seen.turns} turns"
            row.stats.setText(f"{turns}, {format_clock(seen.speaking_ms)}")

    def names(self) -> dict[str, str]:
        return {
            label: name for label, row in self._rows.items() if (name := row.name.text().strip())
        }

    def set_busy(self, busy: bool) -> None:
        self.suggest.setVisible(not busy)
        self.cancel.setVisible(busy)
        self.candidates.setEnabled(not busy)
        if busy:
            self._clock.start()
            self._ticker.start()
            self._tick()
        else:
            self._ticker.stop()
            self.status.hide()

    def apply_suggestions(self, suggestions: Mapping[str, Suggestion]) -> None:
        """Fill in empty names only. A name the user typed is never overwritten."""
        filled = 0
        for label, row in self._rows.items():
            suggestion = suggestions.get(label)
            if suggestion is None:
                continue
            typed = row.name.text().strip()
            if suggestion.name and not typed:
                row.name.setText(suggestion.name)
                filled += 1
                note = suggestion.evidence
            elif suggestion.name and suggestion.name != typed:
                note = f"Suggested {suggestion.name}: {suggestion.evidence}"
            else:
                note = suggestion.evidence
            row.note.setText(note)
            row.note.setVisible(bool(note))
        total = "1 name" if filled == 1 else f"{filled} names"
        self.status.setText(
            f"Filled in {total}. Check them against the transcript."
            if filled
            else "No new names found. You can type them in above."
        )
        self.status.show()

    def _request(self) -> None:
        self.suggest_requested.emit(parse_candidates(self.candidates.text()))

    def _emit_names(self) -> None:
        self.names_changed.emit(self.names())

    def _tick(self) -> None:
        self.status.setText(
            f"Reading the conversation, {format_clock(self._clock.elapsed())} elapsed"
        )
        self.status.show()
