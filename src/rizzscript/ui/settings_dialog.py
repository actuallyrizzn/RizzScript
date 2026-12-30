"""API keys and the naming model."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ..config import ASSEMBLYAI_ENV, DEFAULT_NAMING_MODEL, OPENAI_ENV, Settings
from .widgets import styled_label


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(500)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(24, 24, 24, 20)
        self._layout.setSpacing(8)

        self.assemblyai = self._field(
            "&AssemblyAI API key",
            settings.assemblyai_api_key,
            "Needed to transcribe.",
            link="https://www.assemblyai.com/dashboard",
            env=ASSEMBLYAI_ENV,
        )
        self.openai = self._field(
            "&OpenAI API key",
            settings.openai_api_key,
            "Only needed for suggesting speaker names.",
            link="https://platform.openai.com/api-keys",
            env=OPENAI_ENV,
        )
        self._keys = (self.assemblyai, self.openai)
        show = QCheckBox("&Show keys")
        show.toggled.connect(self._show_keys)
        self._show_keys(False)
        self._layout.addWidget(show)
        self._layout.addSpacing(12)
        self.model = self._field(
            "&Model for suggesting names",
            settings.naming_model,
            f"Any OpenAI model your account can use. The default is {DEFAULT_NAMING_MODEL}.",
        )
        self._layout.addWidget(
            styled_label(f"Saved unencrypted, on this computer only, in {path}", "muted", wrap=True)
        )
        self._layout.addSpacing(12)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty("primary", True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._layout.addWidget(buttons)

    def settings(self) -> Settings:
        return Settings(
            assemblyai_api_key=self.assemblyai.text().strip(),
            openai_api_key=self.openai.text().strip(),
            naming_model=self.model.text().strip() or DEFAULT_NAMING_MODEL,
        )

    def _field(
        self, label: str, value: str, hint: str, *, link: str = "", env: str = ""
    ) -> QLineEdit:
        edit = QLineEdit(value)
        caption = QLabel(label)
        caption.setBuddy(edit)
        if env and os.environ.get(env, "").strip():
            hint = f"The {env} environment variable is set and is used instead of this."
        if link:
            note = QLabel(f'{hint} <a href="{link}">Get a key</a>')
            note.setOpenExternalLinks(True)
            note.setTextInteractionFlags(
                Qt.TextInteractionFlag.LinksAccessibleByMouse
                | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
            )
            note.setProperty("muted", True)
        else:
            note = styled_label(hint, "muted", wrap=True)
        for widget in (caption, edit, note):
            self._layout.addWidget(widget)
        self._layout.addSpacing(12)
        return edit

    def _show_keys(self, visible: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        for edit in self._keys:
            edit.setEchoMode(mode)
