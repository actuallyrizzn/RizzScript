"""Render the main screens to PNG files so a person can look at them.

    uv run python tools/ui-smoke/capture.py [light] [dark]

Runs offscreen, with sample data and no network access. Files go to tools/ui-smoke/out/.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
for name in ("ASSEMBLYAI_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(name, None)

from PySide6.QtWidgets import QApplication, QWidget

from rizzscript.config import Settings
from rizzscript.naming import Suggestion
from rizzscript.transcript import Turn
from rizzscript.ui import theme
from rizzscript.ui.main_window import MainWindow
from rizzscript.ui.settings_dialog import SettingsDialog

THEMES = {"light": theme.LIGHT, "dark": theme.DARK}
OUT = Path(__file__).parent / "out"
SCRIPT = [
    ("A", 9, "Morning everyone. Let's get started, we have a lot to cover before the vote."),
    ("B", 6, "Thanks, Dana. I sent the revised budget round last night."),
    ("A", 3, "Got it."),
    (
        "C",
        24,
        "I had a look at it on the train. The travel line still seems high to me, given that two "
        "of the four meetings are now remote. Could we move some of that into the archive "
        "project instead? They have been asking for a scanner since the spring.",
    ),
    ("B", 11, "We could. Priya, would half of it cover the scanner, or do you need all of it?"),
    ("C", 5, "Half is plenty."),
    ("A", 8, "Then let's put that to the vote. All in favour of moving half the travel line?"),
    ("D", 2, "Aye."),
    ("B", 2, "Aye."),
    ("C", 2, "Aye."),
    ("A", 12, "Carried. Next item is the website, and I believe that one is yours, Lewis."),
]


def sample_turns() -> list[Turn]:
    turns, clock = [], 1500
    for speaker, seconds, text in SCRIPT * 4:
        turns.append(Turn(speaker, clock, clock + seconds * 1000, text))
        clock += seconds * 1000 + 700
    return turns


def capture(app: QApplication, scheme: str, folder: Path) -> None:
    def shot(widget: QWidget, name: str) -> None:
        for _ in range(3):
            app.processEvents()
        widget.grab().save(str(OUT / f"{scheme}-{name}.png"))

    config = folder / "config.json"
    window = MainWindow(config)
    window.show()
    shot(window, "1-first-run")
    window.start_page.set_has_key(True)
    shot(window, "2-start")
    window.working_page.start(Path("committee-march.m4a"))
    window._show_page(window.working_page)
    shot(window, "3-working")
    window._on_transcribed(Path("committee-march.m4a"), sample_turns())
    shot(window, "4-transcript")
    window.panel.apply_suggestions(
        {
            "A": Suggestion("Dana", "B says “Thanks, Dana” right after A opens the meeting."),
            "B": Suggestion("Lewis", "A hands the website item to Lewis, and B answers."),
            "C": Suggestion("Priya Raman-Castellanos", "Answers when B asks Priya a question."),
            "D": Suggestion(None, "Only says “Aye”, so nothing points to a name."),
        }
    )
    window.view.go_to_turn(3)
    window.find_bar.find_edit.setText("travel")
    window.find_bar.open(replace=True)
    window.find_bar.step()
    shot(window, "5-named-and-finding")
    window.find_bar.hide()
    window.banner.show_problem(
        "Couldn't reach OpenAI. Check your internet connection, then try again.",
        "Try again",
        lambda: None,
    )
    window.resize(window.minimumSize())
    shot(window, "6-smallest-with-problem")
    dialog = SettingsDialog(Settings("a" * 32, ""), config, window)
    dialog.show()
    shot(dialog, "7-settings")
    dialog.close()
    window._unsaved = False
    window.close()


def main() -> int:
    chosen = sys.argv[1:] or list(THEMES)
    OUT.mkdir(exist_ok=True)
    app = QApplication(sys.argv[:1])
    theme.install(app)
    with tempfile.TemporaryDirectory() as folder:
        for scheme in chosen:
            theme.use(app, THEMES[scheme])
            capture(app, scheme, Path(folder))
    print(f"Wrote {', '.join(chosen)} images to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
