"""Colours, type and the application style sheet.

Colour has one job in this app: telling voices apart. Everything else is ink on
paper, including the primary button, so a coloured mark always means a speaker.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

ASSETS = Path(__file__).parent.parent / "assets"
SCRIPT_FAMILY = "Courier Prime"
SCRIPT_POINT_SIZE = 13


@dataclass(frozen=True)
class Theme:
    page: str  # behind the transcript
    panel: str  # toolbar, side panel, status bar
    ink: str
    muted: str
    line: str  # decorative dividers
    control: str  # borders that mark a control, 3:1 against page and panel
    selection: str
    problem: str
    voices: tuple[str, ...]
    tick: str  # check mark image, drawn in the page colour


# The voice colours are an ordered categorical palette checked for colour-blind
# separation between neighbours. Keep the order.
LIGHT = Theme(
    page="#ffffff",
    panel="#f1f3f6",
    ink="#1a1d24",
    muted="#596070",
    line="#d8dce4",
    control="#838b9b",
    selection="#cfe0f7",
    problem="#b3261e",
    voices=(
        "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647",
    ),
    tick="tick-light.png",
)  # fmt: skip
DARK = Theme(
    page="#17191e",
    panel="#20232a",
    ink="#eceef2",
    muted="#a0a7b5",
    line="#343944",
    control="#737c8d",
    selection="#2c4a70",
    problem="#ff8a80",
    voices=(
        "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263",
    ),
    tick="tick-dark.png",
)  # fmt: skip


_active = LIGHT


def current() -> Theme:
    return _active


def voice_color(index: int) -> QColor:
    """Colour for the nth speaker heard. Past the palette, neutral: never a repeat."""
    theme = current()
    return QColor(theme.voices[index] if index < len(theme.voices) else theme.muted)


def script_font(point_size: int = SCRIPT_POINT_SIZE) -> QFont:
    font = QFont(SCRIPT_FAMILY, point_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def install(app: QApplication) -> None:
    """Load the bundled font, apply the theme and follow the system's light/dark setting."""
    for name in ("CourierPrime-Regular.ttf", "CourierPrime-Bold.ttf"):
        QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / name))
    app.setStyle("Fusion")
    hints = app.styleHints()
    use(app, _for_scheme(hints.colorScheme()))
    hints.colorSchemeChanged.connect(lambda scheme: use(app, _for_scheme(scheme)))


def _for_scheme(scheme: Qt.ColorScheme) -> Theme:
    return DARK if scheme == Qt.ColorScheme.Dark else LIGHT


def use(app: QApplication, theme: Theme) -> None:
    """Switch every open window to ``theme``."""
    global _active
    _active = theme
    palette = QPalette()
    role = QPalette.ColorRole
    for target, color in {
        role.Window: theme.panel,
        role.WindowText: theme.ink,
        role.Base: theme.page,
        role.AlternateBase: theme.panel,
        role.Text: theme.ink,
        role.PlaceholderText: theme.muted,
        role.Button: theme.panel,
        role.ButtonText: theme.ink,
        role.ToolTipBase: theme.ink,
        role.ToolTipText: theme.page,
        role.Highlight: theme.selection,
        role.HighlightedText: theme.ink,
        role.Link: theme.ink,
    }.items():
        palette.setColor(target, QColor(color))
    for target in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, target, QColor(theme.control))
    app.setPalette(palette)
    app.setStyleSheet(_style_sheet(theme))


def _style_sheet(t: Theme) -> str:
    tick = (ASSETS / t.tick).as_posix()
    return f"""
    QToolBar {{ border: 0; border-bottom: 1px solid {t.line}; padding: 8px 12px; spacing: 8px; }}
    QStatusBar {{ border-top: 1px solid {t.line}; color: {t.muted}; }}
    QStatusBar::item {{ border: 0; }}

    QPushButton {{
        background: {t.page}; color: {t.ink}; border: 1px solid {t.control};
        border-radius: 5px; padding: 6px 14px; min-height: 18px;
    }}
    QPushButton:hover {{ border-color: {t.ink}; }}
    QPushButton:pressed {{ background: {t.line}; }}
    QPushButton:focus {{ border: 2px solid {t.ink}; padding: 5px 13px; }}
    QPushButton:disabled {{ color: {t.control}; border-color: {t.line}; }}
    QPushButton[primary="true"] {{
        background: {t.ink}; color: {t.page}; border-color: {t.ink}; font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{ background: {t.muted}; border-color: {t.muted}; }}
    QPushButton[primary="true"]:focus {{ border: 2px solid {t.control}; }}
    QPushButton[primary="true"]:disabled {{
        background: {t.line}; color: {t.muted}; border-color: {t.line};
    }}

    QLineEdit {{
        background: {t.page}; border: 1px solid {t.control}; border-radius: 5px;
        padding: 6px 8px; min-height: 18px;
    }}
    QLineEdit:focus {{ border: 2px solid {t.ink}; padding: 5px 7px; }}

    QCheckBox {{ spacing: 7px; }}
    QCheckBox::indicator {{
        width: 14px; height: 14px; border: 1px solid {t.control}; border-radius: 3px;
        background: {t.page};
    }}
    QCheckBox::indicator:focus, QCheckBox::indicator:hover {{ border-color: {t.ink}; }}
    QCheckBox::indicator:checked {{
        background: {t.ink}; border-color: {t.ink}; image: url("{tick}");
    }}
    QCheckBox:focus {{ text-decoration: underline; }}

    QLabel[muted="true"] {{ color: {t.muted}; }}
    QLabel[problem="true"] {{ color: {t.problem}; }}
    QLabel[heading="true"] {{ font-size: 15px; font-weight: 600; }}
    QLabel[title="true"] {{ font-size: 24px; font-weight: 600; }}

    #page {{ background: {t.page}; }}
    #sidePanel {{ background: {t.panel}; border-left: 1px solid {t.line}; }}
    #sidePanel QScrollArea, #sidePanelBody {{ background: transparent; border: 0; }}
    #findBar {{ border-bottom: 1px solid {t.line}; }}
    #banner {{ background: {t.page}; border: 1px solid {t.problem}; border-radius: 5px; }}
    #dropZone {{ background: {t.page}; border: 2px dashed {t.control}; border-radius: 12px; }}
    #dropZone[ready="false"] {{ border-color: transparent; }}
    #dropZone[dragging="true"] {{ border: 2px solid {t.ink}; background: {t.panel}; }}

    QProgressBar {{ background: {t.line}; border: 0; border-radius: 2px; max-height: 4px; }}
    QProgressBar::chunk {{ background: {t.ink}; border-radius: 2px; }}
    """
