"""Theme constants for PitchLab."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

# cool dark palette
BG = "#10161A"
SURFACE = "#172025"
SURFACE_2 = "#1F2A30"
SURFACE_3 = "#2A3840"
ACCENT = "#57E0C8"
ACCENT_DIM = "#3BAF9B"
ACCENT_SOFT = "#143A36"
TEXT = "#EAF6F4"
TEXT_DIM = "#A9C2BE"
TEXT_MUTED = "#6F8B87"
LINE = "#24343A"

C_BG = QColor(BG)
C_SURFACE = QColor(SURFACE)
C_SURFACE_2 = QColor(SURFACE_2)
C_ACCENT = QColor(ACCENT)
C_TEXT = QColor(TEXT)
C_TEXT_DIM = QColor(TEXT_DIM)
C_TEXT_MUTED = QColor(TEXT_MUTED)


def font(size: int, weight: int = 400, family: str = "") -> QFont:
    families = [
        family,
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "DengXian",
        "SimHei",
        "Segoe UI",
    ]
    available = set(QFontDatabase.families())
    chosen = next((f for f in families if f and f in available), "")
    f = QFont(chosen) if chosen else QFont()
    f.setPixelSize(size)
    f.setWeight(
        QFont.Weight.Bold if weight >= 600 else QFont.Weight.Medium if weight >= 500 else QFont.Weight.Normal
    )
    return f


APP_QSS = f"""
QWidget {{
    color: {TEXT};
    background: transparent;
}}
QMainWindow, #Root {{
    background: {BG};
}}
QToolTip {{
    background: {SURFACE_3};
    color: {TEXT};
    border: 1px solid {LINE};
    padding: 4px 8px;
}}
"""
