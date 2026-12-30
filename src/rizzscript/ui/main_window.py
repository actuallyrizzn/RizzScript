"""The main window: owns the state and connects the parts."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSaveFile, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, naming, transcription
from ..config import (
    Settings,
    effective_assemblyai_key,
    effective_openai_key,
    load_settings,
    save_settings,
)
from ..errors import UserFacingError
from ..naming import Suggestion
from ..transcript import Turn, format_clock, render_text, speaker_stats
from ..transcription import AUDIO_EXTENSIONS, Stage
from . import theme
from .find_bar import FindBar
from .settings_dialog import SettingsDialog
from .speaker_panel import SpeakerPanel
from .start_page import StartPage, WorkingPage
from .tasks import Report, Task
from .transcript_view import TranscriptView
from .voice_strip import VoiceStrip
from .widgets import Banner, button

AUDIO_FILTER = f"Recordings ({' '.join('*' + ext for ext in AUDIO_EXTENSIONS)});;All files (*)"
MIN_POINT_SIZE, MAX_POINT_SIZE = 9, 28


class MainWindow(QMainWindow):
    def __init__(self, config_path: Path, legacy_config: Path | None = None) -> None:
        super().__init__()
        self._config_path = config_path
        self._settings = load_settings(config_path, legacy_config)
        self._transcription: Task | None = None
        self._naming: Task | None = None
        self._recording: Path | None = None
        self._source: tuple[Turn, ...] = ()
        self._speakers: dict[int, str] = {}
        self._saved_to: Path | None = None
        self._unsaved = False
        self._point_size = theme.SCRIPT_POINT_SIZE

        self.resize(1180, 760)
        self.setMinimumSize(820, 520)
        self.setAcceptDrops(True)
        self._build_pages()
        self._build_actions()
        self._summary = QLabel()
        self.statusBar().addPermanentWidget(self._summary)
        self._show_page(self.start_page)
        self._update_title()

    # Construction

    def _build_pages(self) -> None:
        self.banner = Banner()
        self.start_page = StartPage()
        self.start_page.set_has_key(bool(effective_assemblyai_key(self._settings)))
        self.start_page.open_requested.connect(self.choose_recording)
        self.start_page.settings_requested.connect(self.open_settings)
        self.working_page = WorkingPage()
        self.working_page.cancel_requested.connect(self.cancel_transcription)

        self.view = TranscriptView()
        self.find_bar = FindBar(self.view)
        self.strip = VoiceStrip()
        self.panel = SpeakerPanel()
        self.view.textChanged.connect(self._mark_unsaved)
        self.view.speakers_changed.connect(self._refresh_speakers)
        # Edits and undo can change who said what. Wait for a pause in typing to recount.
        self._recount = QTimer(self, interval=300, singleShot=True)
        self._recount.timeout.connect(self._refresh_speakers)
        self.view.textChanged.connect(self._recount.start)
        self.view.current_turn_changed.connect(self.strip.set_current)
        self.strip.turn_clicked.connect(self.view.go_to_turn)
        self.panel.names_changed.connect(self._on_names_changed)
        self.panel.suggest_requested.connect(self.suggest_names)
        self.panel.cancel_requested.connect(self.cancel_naming)

        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(self.find_bar)
        text.addWidget(self.view, 1)
        lower = QHBoxLayout()
        lower.setSpacing(0)
        lower.addLayout(text, 1)
        lower.addWidget(self.panel)
        self.transcript_page = QWidget()
        page = QVBoxLayout(self.transcript_page)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self.strip)
        page.addLayout(lower, 1)

        self.pages = QStackedWidget()
        for widget in (self.start_page, self.working_page, self.transcript_page):
            self.pages.addWidget(widget)
        central = QWidget()
        central.setObjectName("page")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.banner)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(central)

    def _build_actions(self) -> None:
        keys = QKeySequence.StandardKey
        bar = self.menuBar()

        menu = bar.addMenu("&File")
        self.open_action = self._add(menu, "&Open recording…", keys.Open, self.choose_recording)
        menu.addSeparator()
        self.save_action = self._add(menu, "&Save transcript", keys.Save, self.save)
        self.save_as_action = self._add(menu, "Save transcript &as…", "Ctrl+Shift+S", self.save_as)
        menu.addSeparator()
        self._add(menu, "Se&ttings…", "Ctrl+,", self.open_settings)
        self._add(menu, "&Quit", keys.Quit, self.close)

        menu = bar.addMenu("&Edit")
        editing = [
            self._add(menu, "&Undo", keys.Undo, self.view.undo),
            self._add(menu, "&Redo", keys.Redo, self.view.redo),
            self._add(menu, "&Find…", keys.Find, self.find_bar.open),
            self._add(
                menu, "Find and &replace…", "Ctrl+H", lambda: self.find_bar.open(replace=True)
            ),
        ]
        # Only the transcript should answer these: text fields have their own undo.
        for action in editing[:2]:
            self.view.addAction(action)
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)

        menu = bar.addMenu("&View")
        self.timestamps_action = self._add(menu, "&Timestamps", "Ctrl+T")
        self.timestamps_action.setCheckable(True)
        self.timestamps_action.setChecked(True)
        self.timestamps_action.toggled.connect(self._on_timestamps_toggled)
        self.panel_action = self._add(menu, "&Speaker names", "Ctrl+Shift+N")
        self.panel_action.setCheckable(True)
        self.panel_action.setChecked(True)
        self.panel_action.toggled.connect(self.panel.setVisible)
        self.wrap_action = self._add(menu, "&Wrap long lines")
        self.wrap_action.setCheckable(True)
        self.wrap_action.setChecked(True)
        self.wrap_action.toggled.connect(self._on_wrap_toggled)
        menu.addSeparator()
        viewing = [
            self.timestamps_action,
            self.panel_action,
            self.wrap_action,
            self._add(menu, "&Larger text", keys.ZoomIn, lambda: self._zoom(1)),
            self._add(menu, "S&maller text", keys.ZoomOut, lambda: self._zoom(-1)),
        ]

        menu = bar.addMenu("&Help")
        self._add(menu, "&About RizzScript", None, self._about)
        self._transcript_actions = [self.save_action, self.save_as_action, *editing, *viewing]

        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        toolbar.toggleViewAction().setEnabled(False)
        self.open_button = button("Open recording…", self.choose_recording)
        self.save_button = button("Save transcript", self.save, primary=True)
        self.timestamps_box = QCheckBox("Timestamps")
        self.timestamps_box.setChecked(True)
        self.timestamps_box.toggled.connect(self.timestamps_action.setChecked)
        self.timestamps_action.toggled.connect(self.timestamps_box.setChecked)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        for widget in (self.open_button, spacer, self.timestamps_box, self.save_button):
            toolbar.addWidget(widget)
        self.toolbar = toolbar
        self.addToolBar(toolbar)

    def _add(
        self,
        menu: QMenu,
        text: str,
        shortcut: QKeySequence.StandardKey | str | None = None,
        on_trigger: Callable[[], object] | None = None,
    ) -> QAction:
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        if on_trigger is not None:
            action.triggered.connect(lambda _checked: on_trigger())
        menu.addAction(action)
        return action

    # Transcribing

    def choose_recording(self) -> None:
        folder = str(self._recording.parent) if self._recording else ""
        chosen, _ = QFileDialog.getOpenFileName(self, "Open recording", folder, AUDIO_FILTER)
        if chosen:
            self.transcribe(Path(chosen))

    def transcribe(self, path: Path) -> None:
        key = effective_assemblyai_key(self._settings)
        if not key:
            self.banner.show_problem(
                "Add your AssemblyAI API key before opening a recording.",
                "Open settings",
                self.open_settings,
            )
            return
        if not self._confirm_discard():
            return
        self.cancel_naming()
        self.banner.hide()
        self.working_page.start(path)
        self._show_page(self.working_page)

        def work(cancelled: threading.Event, report: Report) -> list[Turn]:
            return transcription.transcribe(path, key, on_stage=report, cancelled=cancelled)

        task = Task(work, self)
        task.progressed.connect(self._on_stage)
        task.succeeded.connect(lambda turns: self._on_transcribed(path, turns))
        task.failed.connect(lambda error: self._on_transcription_failed(path, error))
        self._transcription = task
        task.start()

    def cancel_transcription(self) -> None:
        if self._transcription is not None:
            self._transcription.cancel()
        self._end_transcription()
        self.statusBar().showMessage("Transcription cancelled", 5000)

    def _end_transcription(self) -> None:
        self._transcription = None
        self.working_page.stop()
        # A transcript that was already open is still there to go back to.
        self._show_page(self.transcript_page if self._recording else self.start_page)

    def _on_stage(self, stage: Stage) -> None:
        self.working_page.set_stage(stage)

    def _on_transcription_failed(self, path: Path, error: UserFacingError) -> None:
        self._end_transcription()
        self._show_error(error, lambda: self.transcribe(path))

    def _on_transcribed(self, path: Path, turns: list[Turn]) -> None:
        self._recording = path
        self._saved_to = None
        self._source = tuple(turns)
        self._speakers = {}
        self.view.set_transcript(turns)
        order = self.view.speaker_order()
        self.panel.set_speakers(order)
        self.view.set_names({})
        self.strip.set_names({})
        self._refresh_speakers()
        self._summary.setText(
            f"{path.name}, {format_clock(max(turn.end_ms for turn in turns))}, "
            + ("1 speaker" if len(order) == 1 else f"{len(order)} speakers")
        )
        self._end_transcription()
        self._unsaved = True  # Nothing is on disk yet, and transcribing again costs money.
        self._update_title()
        self.view.setFocus()

    # Naming speakers

    def suggest_names(self, candidates: list[str]) -> None:
        key = effective_openai_key(self._settings)
        if not key:
            self.banner.show_problem(
                "Suggesting names needs an OpenAI API key. You can also type the names in.",
                "Open settings",
                self.open_settings,
            )
            return
        self.banner.hide()
        turns, model = self.view.turns(), self._settings.naming_model

        def work(_cancelled: threading.Event, _report: Report) -> dict[str, Suggestion]:
            return naming.suggest_names(turns, candidates, api_key=key, model=model)

        task = Task(work, self)
        task.succeeded.connect(self._on_suggested)
        task.failed.connect(lambda error: self._on_naming_failed(candidates, error))
        self._naming = task
        self.panel.set_busy(True)
        task.start()

    def cancel_naming(self) -> None:
        if self._naming is not None:
            self._naming.cancel()
            self._naming = None
            self.panel.set_busy(False)

    def _on_suggested(self, suggestions: dict[str, Suggestion]) -> None:
        self._naming = None
        self.panel.set_busy(False)
        self.panel.apply_suggestions(suggestions)

    def _on_naming_failed(self, candidates: list[str], error: UserFacingError) -> None:
        self._naming = None
        self.panel.set_busy(False)
        self._show_error(error, lambda: self.suggest_names(candidates))

    def _on_names_changed(self, names: dict[str, str]) -> None:
        self.view.set_names(names)
        self.strip.set_names(names)
        self._mark_unsaved()

    def _refresh_speakers(self) -> None:
        speakers = self.view.current_speakers()
        if speakers == self._speakers:
            return
        self._speakers = speakers
        turns = [
            replace(turn, speaker=speakers.get(index, turn.speaker))
            for index, turn in enumerate(self._source)
        ]
        self.panel.set_stats(speaker_stats(turns[index] for index in speakers))
        self.strip.set_turns(turns, self.view.speaker_order())

    # Saving

    def save(self) -> bool:
        return self._write(self._saved_to) if self._saved_to else self.save_as()

    def save_as(self) -> bool:
        assert self._recording is not None
        suggestion = self._saved_to or self._recording.with_suffix(".txt")
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Save transcript", str(suggestion), "Text files (*.txt)"
        )
        if not chosen:
            return False
        path = Path(chosen)
        return self._write(path if path.suffix else path.with_suffix(".txt"))

    def _write(self, path: Path) -> bool:
        text = render_text(
            self.view.turns(), self.panel.names(), timestamps=self.timestamps_action.isChecked()
        )
        # QSaveFile replaces the old file only once the new one is fully written.
        file = QSaveFile(str(path))
        ok = file.open(QSaveFile.OpenModeFlag.WriteOnly)
        if ok:
            file.write(text.encode("utf-8"))
            ok = file.commit()
        if not ok:
            self.banner.show_problem(
                f"Couldn't save to {path}: {file.errorString()}", "Save as…", self.save_as
            )
            return False
        self._saved_to = path
        self._unsaved = False
        self._update_title()
        self.statusBar().showMessage(f"Saved to {path}", 5000)
        return True

    def _confirm_discard(self) -> bool:
        """Offer to save unsaved work. False means the user wants to stay."""
        if not self._unsaved:
            return True
        answer = self._ask_to_save()
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    def _ask_to_save(self) -> int:
        choices = QMessageBox.StandardButton
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("Save this transcript first?")
        box.setInformativeText("If you don’t, the transcript and your edits will be lost.")
        box.setStandardButtons(choices.Save | choices.Discard | choices.Cancel)
        box.setDefaultButton(choices.Save)
        return box.exec()

    # View and settings

    def open_settings(self) -> None:
        dialog = SettingsDialog(self._settings, self._config_path, self)
        if not dialog.exec():
            return
        updated: Settings = dialog.settings()
        try:
            save_settings(updated, self._config_path)
        except OSError as error:
            self.banner.show_problem(f"Couldn't save settings: {error.strerror or error}")
            return
        self._settings = updated
        self.banner.hide()
        self.start_page.set_has_key(bool(effective_assemblyai_key(updated)))
        self.statusBar().showMessage("Settings saved", 5000)

    def _on_timestamps_toggled(self, visible: bool) -> None:
        self.view.set_timestamps_visible(visible)
        self._mark_unsaved()

    def _on_wrap_toggled(self, wrap: bool) -> None:
        modes = QTextEdit.LineWrapMode
        self.view.setLineWrapMode(modes.WidgetWidth if wrap else modes.NoWrap)

    def _zoom(self, step: int) -> None:
        self._point_size = max(MIN_POINT_SIZE, min(MAX_POINT_SIZE, self._point_size + step))
        self.view.set_point_size(self._point_size)

    def _about(self) -> None:
        QMessageBox.about(
            self,
            "About RizzScript",
            f"RizzScript {__version__}\n\nTranscribes recordings, separates the speakers "
            "and helps you name them.\n\ngithub.com/actuallyrizzn/RizzScript",
        )

    def _show_error(self, error: UserFacingError, retry: Callable[[], object]) -> None:
        if error.needs_settings:
            self.banner.show_problem(str(error), "Open settings", self.open_settings)
        else:
            self.banner.show_problem(str(error), "Try again", retry)

    def _show_page(self, page: QWidget) -> None:
        self.pages.setCurrentWidget(page)
        has_transcript = page is self.transcript_page
        busy = page is self.working_page
        self.toolbar.setVisible(has_transcript)
        self._summary.setVisible(has_transcript)
        self.open_action.setEnabled(not busy)
        for action in self._transcript_actions:
            action.setEnabled(has_transcript)

    def _mark_unsaved(self) -> None:
        if self._recording is not None:
            self._unsaved = True
            self._update_title()

    def _update_title(self) -> None:
        name = f"{self._recording.name} - " if self._recording else ""
        self.setWindowTitle(f"{name}RizzScript[*]")
        self.setWindowModified(self._unsaved)

    # Qt overrides

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._transcription is None and _dropped_file(event):
            event.acceptProposedAction()
            self.start_page.set_dragging(True)

    def dragLeaveEvent(self, _event: QDragLeaveEvent) -> None:
        self.start_page.set_dragging(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self.start_page.set_dragging(False)
        path = _dropped_file(event)
        if path is not None:
            event.acceptProposedAction()
            self.transcribe(path)

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._confirm_discard():
            event.ignore()
            return
        for task in (self._transcription, self._naming):
            if task is not None:
                task.cancel()
        event.accept()


def _dropped_file(event: QDropEvent) -> Path | None:
    for url in event.mimeData().urls():
        path = Path(url.toLocalFile())
        if url.isLocalFile() and path.suffix.lower() in AUDIO_EXTENSIONS:
            return path
    return None
