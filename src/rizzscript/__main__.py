"""Start the application: ``rizzscript`` or ``python -m rizzscript``."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

# Absolute imports: PyInstaller runs this file as a top-level script.
from rizzscript import __version__
from rizzscript.config import default_config_path
from rizzscript.ui import theme
from rizzscript.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RizzScript")
    app.setApplicationVersion(__version__)
    theme.install(app)
    window = MainWindow(default_config_path(), legacy_config=Path("config.json"))
    window.show()
    if "--check" in sys.argv:  # The release build uses this to prove that the app starts.
        QTimer.singleShot(1000, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
