"""Application theme: colours, stylesheet and global palette."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

ACCENT = "#2BD9A0"
ACCENT_ALT = "#35C3E8"
DANGER = "#FF6B6B"
WARNING = "#FFC857"

COLORS = {
    "bg": "#070C11",
    "card": "#0E1621",
    "card_alt": "#111C28",
    "border": "#1B2938",
    "border_strong": "#24384D",
    "text": "#E8F2F9",
    "muted": "#7E93A6",
    "accent": ACCENT,
    "accent_alt": ACCENT_ALT,
    "danger": DANGER,
    "warning": WARNING,
}


def _stylesheet(assets_dir: Path) -> str:
    chevron = (assets_dir / "chevron-down.svg").as_posix()
    return f"""
QWidget {{
    color: {COLORS["text"]};
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}
QMainWindow, QWidget#root {{
    background-color: {COLORS["bg"]};
}}
QToolTip {{
    background-color: #152232;
    color: #DDEBF7;
    border: 1px solid #2A4157;
    border-radius: 6px;
    padding: 6px 8px;
}}
QFrame#card {{
    background-color: {COLORS["card"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 18px;
}}
QLabel {{
    background: transparent;
}}
QLabel#title {{
    font-size: 22px;
    font-weight: 700;
    color: #F2F8FC;
    letter-spacing: 0.2px;
}}
QLabel#subtitle {{
    color: {COLORS["muted"]};
    font-size: 11px;
    letter-spacing: 0.3px;
}}
QLabel#cardTitle {{
    font-size: 15px;
    font-weight: 600;
    color: #EFF7FC;
}}
QLabel#muted {{
    color: {COLORS["muted"]};
    font-size: 11px;
}}
QLabel#fieldLabel {{
    color: #9FB3C6;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.9px;
}}
QLabel#sliderLabel {{
    color: #C6D8E7;
    font-size: 12px;
    font-weight: 500;
}}
QLabel#valueLabel {{
    color: #63E8B8;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#orbTitle {{
    font-size: 16px;
    font-weight: 600;
    color: #F0F8FD;
}}
QLabel#statValue {{
    font-size: 14px;
    font-weight: 600;
    color: #DCECF8;
}}
QLabel#statusPill {{
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#statusPill[state="idle"] {{
    background: #142232;
    color: #8FA9BE;
    border: 1px solid #22364A;
}}
QLabel#statusPill[state="starting"] {{
    background: rgba(76, 201, 240, 0.10);
    color: #7CD8F5;
    border: 1px solid rgba(76, 201, 240, 0.35);
}}
QLabel#statusPill[state="live"] {{
    background: rgba(43, 217, 160, 0.12);
    color: #56E8B4;
    border: 1px solid rgba(43, 217, 160, 0.45);
}}
QLabel#statusPill[state="error"] {{
    background: rgba(255, 107, 107, 0.12);
    color: #FF9898;
    border: 1px solid rgba(255, 107, 107, 0.40);
}}
QPushButton {{
    background: #131F2B;
    border: 1px solid {COLORS["border_strong"]};
    border-radius: 10px;
    padding: 8px 14px;
    color: #D9E8F4;
}}
QPushButton:hover {{
    background: #17283A;
    border-color: #2E4C66;
}}
QPushButton:pressed {{
    background: #0F1A25;
}}
QPushButton:disabled {{
    color: #5F7183;
    background: #0F1822;
    border-color: #1B2938;
}}
QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {ACCENT}, stop:1 {ACCENT_ALT});
    color: #04120D;
    border: none;
    border-radius: 12px;
    padding: 13px 18px;
    font-size: 14px;
    font-weight: 700;
}}
QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #48E8B4, stop:1 #55D2F2);
}}
QPushButton#primary:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #22BF8C, stop:1 #2AAACB);
}}
QPushButton#primary[active="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #FF7A7A, stop:1 #FF5C8A);
    color: #22060B;
}}
QPushButton#primary[active="true"]:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #FF8E8E, stop:1 #FF709A);
}}
QPushButton#ghost {{
    background: transparent;
    border: 1px solid #22344A;
    color: #8FA9BE;
    padding: 6px 10px;
    font-size: 11px;
}}
QPushButton#ghost:hover {{
    background: #162534;
    color: #C7DBEA;
}}
QPushButton#chip {{
    background: #111C28;
    border: 1px solid #22344A;
    border-radius: 12px;
    padding: 5px 9px;
    color: #A9BCCD;
    font-size: 11px;
    font-weight: 500;
}}
QPushButton#chip:hover {{
    background: #17283A;
    color: #D5E7F4;
}}
QPushButton#chip:checked {{
    background: rgba(43, 217, 160, 0.14);
    border-color: {ACCENT};
    color: #6FF0C0;
    font-weight: 600;
}}
QComboBox {{
    background: #111C28;
    border: 1px solid #22344A;
    border-radius: 10px;
    padding: 8px 34px 8px 12px;
    min-height: 20px;
    color: #DDEBF7;
}}
QComboBox:hover {{
    border-color: #2E4C66;
}}
QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox:disabled {{
    color: #6B7C8C;
    background: #0E1721;
    border-color: #1B2938;
}}
QComboBox::drop-down {{
    border: none;
    width: 30px;
}}
QComboBox::down-arrow {{
    image: url({chevron});
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background: #101A25;
    border: 1px solid #22344A;
    border-radius: 8px;
    padding: 4px;
    outline: 0;
    selection-background-color: #193A4D;
    selection-color: #EAF7FF;
}}
QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding: 2px 8px;
    border-radius: 6px;
}}
QSlider {{
    outline: none;
}}
QSlider::groove:horizontal {{
    height: 6px;
    background: #172534;
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {ACCENT}, stop:1 {ACCENT_ALT});
    border-radius: 3px;
}}
QSlider::add-page:horizontal {{
    background: #172534;
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: #F2FAFF;
    width: 15px;
    height: 15px;
    margin: -5px 0;
    border-radius: 7px;
    border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{
    background: #FFFFFF;
    border-color: #6FF0C0;
}}
QSlider:disabled::sub-page:horizontal {{
    background: #2B4254;
}}
QSlider:disabled::handle:horizontal {{
    background: #67808F;
    border-color: #2B4254;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #2A3D50;
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
"""


def apply_theme(app: QApplication, assets_dir: Path) -> None:
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))

    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor(COLORS["bg"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor("#0E1621"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#111C28"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#152232"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#DDEBF7"))
    palette.setColor(QPalette.ColorRole.Text, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor("#131F2B"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#1B4A5C"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#EAF7FF"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["muted"]))
    app.setPalette(palette)

    app.setStyleSheet(_stylesheet(assets_dir))
