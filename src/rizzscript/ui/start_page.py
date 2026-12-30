"""The two screens shown before there is a transcript: start, and work in progress."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QProgressBar, QVBoxLayout, QWidget

from ..transcript import format_clock
from ..transcription import Stage
from .widgets import button, styled_label

_CENTER = Qt.AlignmentFlag.AlignHCenter


class StartPage(QWidget):
    """An invitation to open a recording or, on first run, to add the key it needs."""

    open_requested = Signal()
    settings_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._zone = QFrame()
        self._zone.setObjectName("dropZone")
        self._zone.setMinimumSize(540, 260)
        self._zone.setMaximumSize(640, 340)
        self._title = styled_label("", "title", wrap=True)
        self._detail = styled_label("", "muted", wrap=True)
        self.action = button("", self._act, primary=True)
        for label in (self._title, self._detail):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        inner = QVBoxLayout(self._zone)
        inner.setContentsMargins(48, 40, 48, 40)
        inner.setSpacing(12)
        inner.addStretch()
        inner.addWidget(self._title)
        inner.addWidget(self._detail)
        inner.addSpacing(8)
        inner.addWidget(self.action, 0, _CENTER)
        inner.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addWidget(self._zone, 1, Qt.AlignmentFlag.AlignCenter)
        self.set_has_key(False)

    def set_has_key(self, has_key: bool) -> None:
        self._has_key = has_key
        self._set_zone("ready", has_key)
        if has_key:
            self._title.setText("Drop a recording here")
            self._detail.setText(
                "MP3, WAV, M4A and most other audio or video files. "
                "The recording is sent to AssemblyAI to be transcribed."
            )
            self.action.setText("Open recording…")
        else:
            self._title.setText("Add your AssemblyAI key to start")
            self._detail.setText(
                "RizzScript uses your own AssemblyAI account to transcribe recordings. "
                "You only need to do this once."
            )
            self.action.setText("Add API key…")

    def set_dragging(self, dragging: bool) -> None:
        self._set_zone("dragging", dragging)

    def _set_zone(self, name: str, value: bool) -> None:
        self._zone.setProperty(name, value)
        self._zone.style().unpolish(self._zone)
        self._zone.style().polish(self._zone)

    def _act(self) -> None:
        (self.open_requested if self._has_key else self.settings_requested).emit()


class WorkingPage(QWidget):
    """Reports only what is known: the stage and the time elapsed. No invented percentage."""

    cancel_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stage = styled_label("", "title")
        self._file = styled_label("", "muted", wrap=True)
        self._file.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._elapsed = styled_label("", "muted")
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setFixedWidth(320)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addStretch()
        layout.addWidget(self._stage, 0, _CENTER)
        layout.addWidget(self._file)
        layout.addSpacing(8)
        layout.addWidget(bar, 0, _CENTER)
        layout.addWidget(self._elapsed, 0, _CENTER)
        layout.addSpacing(8)
        layout.addWidget(button("Cancel", self.cancel_requested.emit), 0, _CENTER)
        layout.addStretch()

        self._clock = QElapsedTimer()
        self._ticker = QTimer(self, interval=1000)
        self._ticker.timeout.connect(self._tick)

    def start(self, path: Path) -> None:
        self._file.setText(path.name)
        self.set_stage(Stage.UPLOADING)
        self._clock.start()
        self._ticker.start()
        self._tick()

    def stop(self) -> None:
        self._ticker.stop()

    def set_stage(self, stage: Stage) -> None:
        self._stage.setText(stage.value)

    def _tick(self) -> None:
        self._elapsed.setText(f"{format_clock(self._clock.elapsed())} elapsed")
