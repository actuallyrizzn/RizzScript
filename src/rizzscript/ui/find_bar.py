"""Find and replace, docked above the transcript so the text stays visible."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QTextCursor, QTextDocument
from PySide6.QtWidgets import QCheckBox, QFrame, QGridLayout, QLineEdit, QWidget

from .transcript_view import TranscriptView
from .widgets import button, styled_label


class FindBar(QFrame):
    def __init__(self, view: TranscriptView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("findBar")
        self._view = view
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("Find")
        self.find_edit.setAccessibleName("Find")
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("Replace with")
        self.replace_edit.setAccessibleName("Replace with")
        self.match_case = QCheckBox("Match case")
        self.status = styled_label("", "muted")
        self.status.setMinimumWidth(110)
        self._previous = button("Previous", lambda: self.step(backward=True))
        self._next = button("Next", self.step)
        self._replace = button("Replace", self.replace_one)
        self._replace_all = button("Replace all", self.replace_all)

        layout = QGridLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setColumnStretch(0, 1)
        for column, widget in enumerate(
            (self.find_edit, self._previous, self._next, self.match_case, self.status)
        ):
            layout.addWidget(widget, 0, column)
        for column, widget in enumerate((self.replace_edit, self._replace, self._replace_all)):
            layout.addWidget(widget, 1, column)
        layout.addWidget(button("Close", self.close_bar), 1, 4, Qt.AlignmentFlag.AlignRight)

        self.find_edit.textChanged.connect(self._refresh)
        self.match_case.toggled.connect(self._refresh)
        self.find_edit.returnPressed.connect(self.step)
        self.replace_edit.returnPressed.connect(self.replace_one)
        self._refresh()
        self.hide()

    def open(self, *, replace: bool = False) -> None:
        selected = self._view.textCursor().selectedText()
        if selected and "\u2029" not in selected:
            self.find_edit.setText(selected)
        self.show()
        target = self.replace_edit if replace and self.find_edit.text() else self.find_edit
        target.setFocus()
        target.selectAll()
        self._refresh()

    def close_bar(self) -> None:
        self.hide()
        self._view.setFocus()

    def step(self, *, backward: bool = False) -> None:
        """Select the next match, wrapping round at the end of the transcript."""
        needle = self.find_edit.text()
        if not needle:
            return
        flags = self._flags()
        if backward:
            flags |= QTextDocument.FindFlag.FindBackward
        document = self._view.document()
        match = document.find(needle, self._view.textCursor(), flags)
        if match.isNull():
            edge = QTextCursor(document)
            if backward:
                edge.movePosition(QTextCursor.MoveOperation.End)
            match = document.find(needle, edge, flags)
        if not match.isNull():
            self._view.setTextCursor(match)
            self._view.ensureCursorVisible()
        self._refresh()

    def replace_one(self) -> None:
        cursor = self._view.textCursor()
        if cursor.selectionStart() in self._matches() and self._selection_is_match(cursor):
            cursor.insertText(self.replace_edit.text())
        self.step()

    def replace_all(self) -> None:
        needle = self.find_edit.text()
        if needle:
            count = self._view.replace_all(needle, self.replace_edit.text(), self._flags())
            self.status.setText(f"Replaced {count}")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_bar()
        else:
            super().keyPressEvent(event)

    def _selection_is_match(self, cursor: QTextCursor) -> bool:
        selected, needle = cursor.selectedText(), self.find_edit.text()
        if self.match_case.isChecked():
            return selected == needle
        return selected.casefold() == needle.casefold()

    def _flags(self) -> QTextDocument.FindFlag:
        if self.match_case.isChecked():
            return QTextDocument.FindFlag.FindCaseSensitively
        return QTextDocument.FindFlag(0)

    def _matches(self) -> list[int]:
        return self._view.match_positions(self.find_edit.text(), self._flags())

    def _refresh(self) -> None:
        needle = self.find_edit.text()
        matches = self._matches()
        for control in (self._previous, self._next, self._replace, self._replace_all):
            control.setEnabled(bool(matches))
        cursor = self._view.textCursor()
        if not needle:
            self.status.setText("")
        elif not matches:
            self.status.setText("No matches")
        elif cursor.hasSelection() and cursor.selectionStart() in matches:
            position = matches.index(cursor.selectionStart()) + 1
            self.status.setText(f"{position} of {len(matches)}")
        else:
            self.status.setText("1 match" if len(matches) == 1 else f"{len(matches)} matches")
