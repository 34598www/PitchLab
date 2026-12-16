"""Small runtime localization helper.

The UI follows the system language by default: Chinese locales use Chinese,
all other locales use English.  Set PITCHLAB_LANG=zh or PITCHLAB_LANG=en to
override it for testing.
"""
from __future__ import annotations

import os


def language() -> str:
    override = os.environ.get("PITCHLAB_LANG", "").strip().lower()
    if override.startswith("zh"):
        return "zh"
    if override.startswith("en"):
        return "en"
    try:
        from PySide6.QtCore import QLocale

        name = QLocale.system().name().lower()
    except Exception:  # noqa: BLE001
        name = ""
    return "zh" if name.startswith("zh") else "en"


def T(zh: str, en: str) -> str:
    """Return the string for the active language."""
    return en if language() == "en" else zh
