"""Small pieces shared by several screens."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


def styled_label(text: str, role: str | None = None, *, wrap: bool = False) -> QLabel:
    """A label whose ``role`` (muted, heading, title, problem) is styled by the theme."""
    label = QLabel(text)
    # Text can come from an API or a file name, so never interpret it as HTML.
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    if role:
        label.setProperty(role, True)
    return label


def button(text: str, on_click: Callable[[], object], *, primary: bool = False) -> QPushButton:
    result = QPushButton(text)
    result.setProperty("primary", primary)
    result.setAutoDefault(False)
    result.clicked.connect(lambda _checked: on_click())
    return result


class Banner(QWidget):
    """An error shown in place, with its fix beside it. Stays until resolved or dismissed."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        frame = QFrame()
        frame.setObjectName("banner")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.addWidget(frame)
        self._message = styled_label("", "problem", wrap=True)
        self._action = button("", self._act, primary=True)
        self._on_action: Callable[[], object] | None = None
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.addWidget(self._message, 1)
        layout.addWidget(self._action)
        layout.addWidget(button("Dismiss", self.hide))
        self.hide()

    def show_problem(
        self, message: str, action: str = "", on_action: Callable[[], object] | None = None
    ) -> None:
        self._message.setText(message)
        self._action.setText(action)
        self._action.setVisible(on_action is not None)
        self._on_action = on_action
        self.setAccessibleName(message)
        self.show()

    def _act(self) -> None:
        self.hide()
        if self._on_action is not None:
            self._on_action()
