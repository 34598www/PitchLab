"""Qt widgets and main window for PitchLab."""
from __future__ import annotations

import math
import os
import random
import subprocess
import sys

import numpy as np

from PySide6.QtCore import (
    QFileSystemWatcher,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import theme
from engine import PlayerEngine
from exporter import ExportCancelled, export_file
from i18n import T
from metadata import TrackMeta, read_track_meta
from version import APP_NAME, __version__


# ---------------------------------------------------------------------------
# helpers & playlist directory discovery
# ---------------------------------------------------------------------------

AUDIO_EXTENSIONS = (
    ".mp3",
    ".wav",
    ".flac",
    ".ogg",
    ".m4a",
    ".aac",
    ".opus",
    ".wma",
    ".amr",
)

_INTERNAL_DIRS = {
    "build",
    "dist",
    "src",
    "native",
    "tools",
    "docs",
    ".git",
    "_internal",
    "third_party_licenses",
    "__pycache__",
    ".venv",
    "venv",
}


def is_audio_file(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and os.path.splitext(path)[1].lower() in AUDIO_EXTENSIONS


def app_root_dir() -> str:
    """Return the PitchLab root folder where users place audio files."""
    override = os.environ.get("PITCHLAB_PLAYLIST_DIR", "").strip()
    if override and os.path.isdir(override):
        return os.path.abspath(override)
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def scan_playlist_dirs(base_dir: str | None = None) -> tuple[list[str], list[str]]:
    """Scan PitchLab's directory (and non-internal subfolders) for audio files."""
    root = os.path.abspath(base_dir or app_root_dir())
    watched_dirs: list[str] = []
    files: list[str] = []
    seen: set[str] = set()

    if not os.path.isdir(root):
        return watched_dirs, files

    candidates = [root]
    try:
        root_entries = sorted(os.listdir(root), key=lambda s: s.lower())
    except OSError:
        root_entries = []

    for name in root_entries:
        if name.startswith((".", "_")) or name.lower() in _INTERNAL_DIRS:
            continue
        sub_path = os.path.join(root, name)
        if os.path.isdir(sub_path):
            candidates.append(sub_path)

    for folder in candidates:
        if not os.path.isdir(folder):
            continue
        watched_dirs.append(folder)
        try:
            entries = sorted(os.listdir(folder), key=lambda s: s.lower())
        except OSError:
            continue
        for name in entries:
            full = os.path.join(folder, name)
            if is_audio_file(full):
                norm = os.path.normcase(os.path.realpath(full))
                if norm not in seen:
                    seen.add(norm)
                    files.append(os.path.abspath(full))
    return watched_dirs, files


def format_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


# ---------------------------------------------------------------------------
# brushed metal helpers (skeuomorphic buttons)
# ---------------------------------------------------------------------------

_BRUSH_CACHE: dict[tuple[int, int, float], QPixmap] = {}


def _brushed_pixmap(width: int, height: int, dpr: float) -> QPixmap:
    """Horizontal brushed-metal streaks, cached per size."""
    key = (max(1, int(width)), max(1, int(height)), round(float(dpr), 2))
    pm = _BRUSH_CACHE.get(key)
    if pm is not None:
        return pm
    pw, ph = max(4, int(width * dpr)), max(4, int(height * dpr))
    rng = np.random.default_rng(20260117)
    cols = max(2, (pw + 25) // 26)
    coarse = rng.normal(0.0, 1.0, size=(ph, cols))
    stripes = np.repeat(coarse, 26, axis=1)[:, :pw]
    if ph > 2:
        stripes[1:-1] = (stripes[:-2] + 2 * stripes[1:-1] + stripes[2:]) * 0.25
    alpha = np.clip(np.abs(stripes) * 34, 0, 42).astype(np.uint8)
    rgba = np.zeros((ph, pw, 4), dtype=np.uint8)
    rgba[..., :3] = np.where((stripes > 0)[..., None], 255, 0)
    rgba[..., 3] = alpha
    img = QImage(rgba.tobytes(), pw, ph, pw * 4, QImage.Format_RGBA8888).copy()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    _BRUSH_CACHE[key] = pm
    return pm


def paint_metal(p: QPainter, rect: QRectF, radius: float, *,
                checked: bool = False, pressed: bool = False,
                hover: bool = False, enabled: bool = True) -> None:
    """Paint a brushed-metal rounded button body (shadow, gradient, streaks, bevel)."""
    r = QRectF(rect)
    dpr = p.device().devicePixelRatio() if p.device() is not None else 1.0
    p.setRenderHint(QPainter.Antialiasing, True)

    # soft drop shadow
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 95))
    p.drawRoundedRect(r.translated(0, 1.6), radius, radius)

    body = r.adjusted(0.8, 0.8, -0.8, -1.6)
    rad = max(1.0, min(radius, body.height() / 2))
    path = QPainterPath()
    path.addRoundedRect(body, rad, rad)

    p.save()
    p.setClipPath(path)
    grad = QLinearGradient(body.topLeft(), body.bottomLeft())
    if not enabled:
        stops = [(0.0, "#5a6664"), (0.5, "#48534f"), (1.0, "#394440")]
    elif checked:
        stops = [(0.0, "#8ff0dd"), (0.35, "#4cb8a8"), (0.7, "#2d7f74"), (1.0, "#1c554e")]
    elif pressed:
        stops = [(0.0, "#93a09d"), (0.4, "#a9b6b3"), (0.75, "#bfcbc8"), (1.0, "#d3ddda")]
    else:
        stops = [(0.0, "#e9f0ee"), (0.30, "#cbd6d3"), (0.58, "#a9b7b4"),
                 (0.82, "#8e9c99"), (1.0, "#6c7a77")]
    for pos, col in stops:
        grad.setColorAt(pos, QColor(col))
    p.fillPath(path, grad)

    tex = _brushed_pixmap(int(body.width()), int(body.height()), dpr)
    p.setOpacity(0.55 if not checked else 0.26)
    p.drawPixmap(body.topLeft(), tex)
    p.setOpacity(1.0)

    if not pressed:
        hl = QLinearGradient(body.topLeft(), QPointF(body.left(), body.top() + body.height() * 0.55))
        hl.setColorAt(0.0, QColor(255, 255, 255, 115))
        hl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, hl)

    sh = QLinearGradient(QPointF(body.left(), body.bottom() - body.height() * 0.5), body.bottomLeft())
    sh.setColorAt(0.0, QColor(0, 0, 0, 0))
    sh.setColorAt(1.0, QColor(0, 0, 0, 85 if not checked else 55))
    p.fillPath(path, sh)

    if hover and enabled and not pressed:
        p.fillPath(path, QColor(255, 255, 255, 22))
    p.restore()

    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(14, 22, 22, 230), 1.3))
    p.drawPath(path)
    p.setPen(QPen(QColor(255, 255, 255, 78 if not checked else 110), 1.0))
    p.drawRoundedRect(body.adjusted(1.4, 1.4, -1.4, -1.4), max(0.5, rad - 1.4), max(0.5, rad - 1.4))


def metal_text_color(checked: bool, enabled: bool = True) -> QColor:
    if not enabled:
        return QColor("#93a3a0")
    return QColor("#0b2a25") if checked else QColor("#142220")


class ValueSlider(QWidget):
    """Custom horizontal slider with optional centre origin."""

    valueChanged = Signal(float)
    draggingChanged = Signal(bool)

    def __init__(self, minimum: float, maximum: float, value: float,
                 step: float = 0.05, center: float | None = None,
                 accent: QColor = theme.C_ACCENT, parent=None):
        super().__init__(parent)
        self._min = float(minimum)
        self._max = float(maximum)
        self._step = float(step)
        self._center = center
        self._value = float(value)
        self._accent = QColor(accent)
        self._dragging = False
        self.setMinimumHeight(26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    # -- api ---------------------------------------------------------
    def value(self) -> float:
        return self._value

    def setValue(self, v: float, emit: bool = True) -> None:
        v = max(self._min, min(self._max, float(v)))
        if self._step > 0:
            v = round((v - self._min) / self._step) * self._step + self._min
            v = max(self._min, min(self._max, v))
        if abs(v - self._value) < 1e-9:
            return
        self._value = v
        self.update()
        if emit:
            self.valueChanged.emit(v)

    def setRange(self, minimum: float, maximum: float) -> None:
        self._min, self._max = float(minimum), float(maximum)
        self._value = max(self._min, min(self._max, self._value))
        self.update()

    # -- geometry ----------------------------------------------------
    def _track_rect(self) -> QRectF:
        r = self.rect()
        margin = 9
        return QRectF(margin, r.height() / 2 - 3, r.width() - 2 * margin, 6)

    def _x_for_value(self, v: float) -> float:
        t = (v - self._min) / (self._max - self._min) if self._max > self._min else 0.0
        tr = self._track_rect()
        return tr.left() + t * tr.width()

    def _value_for_x(self, x: float) -> float:
        tr = self._track_rect()
        t = (x - tr.left()) / tr.width() if tr.width() > 0 else 0.0
        t = max(0.0, min(1.0, t))
        return self._min + t * (self._max - self._min)

    # -- painting ----------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        tr = self._track_rect()

        groove = QPainterPath()
        groove.addRoundedRect(tr, 3, 3)
        p.fillPath(groove, QColor(theme.SURFACE_3))

        xv = self._x_for_value(self._value)
        x_from = self._x_for_value(self._center) if self._center is not None else tr.left()
        if abs(xv - x_from) > 0.5:
            fill = QPainterPath()
            left, right = min(xv, x_from), max(xv, x_from)
            fill.addRoundedRect(QRectF(left, tr.top(), right - left, tr.height()), 3, 3)
            p.fillPath(fill, self._accent)

        if self._center is not None:
            xc = self._x_for_value(self._center)
            p.setPen(QPen(QColor(theme.TEXT_MUTED), 1.5))
            p.drawLine(QPointF(xc, tr.top() - 4), QPointF(xc, tr.bottom() + 4))

        # bevel highlight under the groove
        p.setPen(QPen(QColor(255, 255, 255, 16), 1))
        p.drawLine(QPointF(tr.left() + 2, tr.bottom() + 1.6), QPointF(tr.right() - 2, tr.bottom() + 1.6))

        thumb_r = 8.5
        cy = tr.center().y()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 95))
        p.drawEllipse(QPointF(xv, cy + 1.4), thumb_r, thumb_r)
        knob = QRadialGradient(QPointF(xv - 2.6, cy - 3.0), thumb_r * 1.9)
        knob.setColorAt(0.0, QColor("#f7fbfa"))
        knob.setColorAt(0.45, QColor("#bcc9c6"))
        knob.setColorAt(0.8, QColor("#7f8d8a"))
        knob.setColorAt(1.0, QColor("#485553"))
        p.setBrush(knob)
        p.drawEllipse(QPointF(xv, cy), thumb_r, thumb_r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(16, 26, 25, 210), 1.0))
        p.drawEllipse(QPointF(xv, cy), thumb_r - 0.4, thumb_r - 0.4)
        p.setPen(Qt.NoPen)
        p.setBrush(self._accent)
        p.drawEllipse(QPointF(xv, cy), 2.1, 2.1)

    # -- interaction -------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self.draggingChanged.emit(True)
            self.setValue(self._value_for_x(event.position().x()))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self.setValue(self._value_for_x(event.position().x()))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            self.draggingChanged.emit(False)
        super().mouseReleaseEvent(event)


class PlayButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(60, 60)
        self.setCursor(Qt.PointingHandCursor)
        self._playing = False
        self._hover = False

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        cx, cy = r.width() / 2, r.height() / 2
        radius = min(r.width(), r.height()) / 2 - 2

        dpr = p.device().devicePixelRatio() if p.device() is not None else 1.0

        # soft drop shadow
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawEllipse(QPointF(cx, cy + 2.0), radius, radius)

        # brushed metal outer ring
        ring = QLinearGradient(QPointF(cx - radius, cy - radius), QPointF(cx + radius, cy + radius))
        ring.setColorAt(0.0, QColor("#f4faf8"))
        ring.setColorAt(0.32, QColor("#c5d1ce"))
        ring.setColorAt(0.62, QColor("#8e9e9b"))
        ring.setColorAt(1.0, QColor("#5b6966"))
        p.setBrush(ring)
        p.drawEllipse(QPointF(cx, cy), radius, radius)

        tex = _brushed_pixmap(int(radius * 2), int(radius * 2), dpr)
        clip = QPainterPath()
        clip.addEllipse(QPointF(cx, cy), radius - 1, radius - 1)
        p.save()
        p.setClipPath(clip)
        p.setOpacity(0.5)
        p.drawPixmap(QPointF(cx - radius, cy - radius), tex)
        p.setOpacity(1.0)
        p.restore()

        # enamel cap
        inner_r = radius - 6.0
        if self.isDown():
            c0, c1, c2 = "#4fb7a7", "#1f6259", "#16443e"
        elif self._hover:
            c0, c1, c2 = "#93f3df", "#2f9a8b", "#1b5e55"
        else:
            c0, c1, c2 = "#7fe9d5", "#2b8c7f", "#194f48"
        cap = QRadialGradient(QPointF(cx - inner_r * 0.35, cy - inner_r * 0.45), inner_r * 1.7)
        cap.setColorAt(0.0, QColor(c0))
        cap.setColorAt(0.55, QColor(c1))
        cap.setColorAt(1.0, QColor(c2))
        p.setPen(Qt.NoPen)
        p.setBrush(cap)
        p.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

        glossy = QRadialGradient(QPointF(cx - inner_r * 0.3, cy - inner_r * 0.5), inner_r * 0.95)
        glossy.setColorAt(0.0, QColor(255, 255, 255, 85))
        glossy.setColorAt(0.6, QColor(255, 255, 255, 12))
        glossy.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(glossy)
        p.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(10, 26, 24, 150), 1.4))
        p.drawEllipse(QPointF(cx, cy), inner_r - 0.7, inner_r - 0.7)

        p.setBrush(QColor("#08201d"))
        if self._playing:
            bar_w, bar_h, gap = 6.5, 22, 7
            left = cx - gap / 2 - bar_w / 2
            p.drawRoundedRect(QRectF(left, cy - bar_h / 2, bar_w, bar_h), 3, 3)
            p.drawRoundedRect(QRectF(cx + gap / 2 - bar_w / 2, cy - bar_h / 2, bar_w, bar_h), 3, 3)
        else:
            path = QPainterPath()
            path.moveTo(cx - 8, cy - 13)
            path.lineTo(cx + 14, cy)
            path.lineTo(cx - 8, cy + 13)
            path.closeSubpath()
            p.fillPath(path, QColor("#08201d"))


class ClickableLabel(QLabel):
    """Plain label that emits clicked() on left press."""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ElidedLabel(QLabel):
    """QLabel that elides text instead of forcing the window wider."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full = text or ""
        self._refresh()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self) -> None:
        fm = self.fontMetrics()
        QLabel.setText(self, fm.elidedText(self._full, Qt.ElideRight, max(0, self.width() - 2)))


class PillButton(QPushButton):
    """Brushed-metal pill button."""

    def __init__(self, text: str, tip: str = "", checkable: bool = False, parent=None):
        super().__init__(text, parent)
        self.setToolTip(tip)
        self.setCheckable(checkable)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumHeight(34)
        self.setFont(theme.font(12, 500))

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 32, max(30, self.minimumHeight()))

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        enabled = self.isEnabled()
        paint_metal(p, r, (r.height() - 1.2) / 2,
                    checked=self.isChecked(), pressed=self.isDown(),
                    hover=self.underMouse() and enabled, enabled=enabled)
        p.setPen(metal_text_color(self.isChecked(), enabled))
        p.setFont(self.font())
        p.drawText(r.adjusted(0, -1.6, 0, 0), Qt.AlignCenter, self.text())


class MetalRoundButton(QAbstractButton):
    """Small circular brushed-metal button (stepper +/-)."""

    def __init__(self, text: str, tip: str = "", size: int = 30, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setToolTip(tip)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        paint_metal(p, r, (r.height() - 1.2) / 2,
                    pressed=self.isDown(), hover=self.underMouse() and self.isEnabled(),
                    enabled=self.isEnabled())
        f = QFont(self.font())
        f.setPixelSize(max(10, int(r.height() * 0.50)))
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(metal_text_color(False, self.isEnabled()))
        p.drawText(r.adjusted(0, -1.8, 0, 0), Qt.AlignCenter, self.text())


class Artwork(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(132, 132)
        self._seed = 0
        self._title = ""
        self._loading = False
        self._hover = False
        self._cover = QImage()

    def set_track(self, title: str, cover: bytes | None = None) -> None:
        self._title = title or ""
        self._cover = QImage()
        if cover:
            image = QImage.fromData(cover)
            if not image.isNull():
                self._cover = image
        random.seed(hash(self._title) & 0xFFFFFFFF)
        self._seed = random.randint(0, 359)
        self.update()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)

        path = QPainterPath()
        path.addRoundedRect(r, 20, 20)
        p.setClipPath(path)

        if not self._cover.isNull():
            dpr = self.devicePixelRatioF()
            target_w = max(1, int(round(r.width() * dpr)))
            target_h = max(1, int(round(r.height() * dpr)))
            image = self._cover.scaled(
                target_w,
                target_h,
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            sx = max(0, (image.width() - target_w) // 2)
            sy = max(0, (image.height() - target_h) // 2)
            p.drawImage(r, image, QRectF(sx, sy, target_w, target_h))
        else:
            hue = 150 + (self._seed % 60)        # cool teal family
            top = QColor.fromHsv(hue, 112, 84)
            bottom = QColor.fromHsv((hue + 14) % 360, 170, 32)
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bottom)
            p.fillPath(path, grad)

            glow = QRadialGradient(QPointF(r.center().x() - 30, r.center().y() - 40), r.width() * 0.8)
            glow.setColorAt(0.0, QColor(255, 255, 255, 46))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(path, glow)

            p.setPen(QPen(QColor(255, 255, 255, 40), 1.2))
            for i in range(1, 5):
                p.drawEllipse(r.center(), r.width() * 0.16 * i, r.width() * 0.16 * i)

            p.setPen(QColor(255, 255, 255, 235))
            f = theme.font(46)
            f.setWeight(QFont.Weight.Light)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, "♪")

        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawRoundedRect(r, 20, 20)

        if self._loading:
            p.fillPath(path, QColor(12, 10, 8, 170))
            p.setPen(QColor(255, 255, 255, 230))
            p.setFont(theme.font(15))
            p.drawText(r, Qt.AlignCenter, T("加载中…", "Loading…"))


class Waveform(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(54)
        self._peaks = None
        self._progress = 0.0

    def set_peaks(self, peaks) -> None:
        self._peaks = peaks
        self.update()

    def set_progress(self, frac: float) -> None:
        frac = max(0.0, min(1.0, frac))
        if abs(frac - self._progress) > 1e-4:
            self._progress = frac
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        if self._peaks is None or len(self._peaks) == 0:
            p.setPen(QPen(QColor(theme.LINE), 2, Qt.DashLine))
            p.drawLine(r.left() + 4, r.center().y(), r.right() - 4, r.center().y())
            return
        peaks = self._peaks
        n = len(peaks)
        w = r.width() / n
        mid = r.center().y()
        played_x = self._progress * r.width()
        for i, peak in enumerate(peaks):
            h = max(2.0, float(peak) * (r.height() - 8) * 0.5)
            x = i * w
            color = QColor(theme.ACCENT) if x < played_x else QColor("#4A3A2F")
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, mid - h, max(1.2, w * 0.62), h * 2), 1, 1)


class Card(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setStyleSheet(f"""
            QFrame#Card {{
                background: {theme.SURFACE};
                border-radius: 18px;
            }}
        """)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(14, 6, 14, 6)
        self._layout.setSpacing(2)

        self._header = QHBoxLayout()
        self._header.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px; letter-spacing: 1px;")
        self._header.addWidget(self.title_label)
        self._header.addStretch(1)
        self._layout.addLayout(self._header)

    def body(self) -> QVBoxLayout:
        return self._layout

    def add_header_widget(self, widget: QWidget) -> None:
        self._header.addWidget(widget)

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)


class _ExportWorker(QThread):
    progressed = Signal(int)
    done = Signal(str, float)
    failed = Signal(str)

    def __init__(self, src: str, out: str, speed: float, pitch: float, parent=None):
        super().__init__(parent)
        self._src = src
        self._out = out
        self._speed = speed
        self._pitch = pitch
        self._cancel = False

    def request_cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            res = export_file(
                self._src,
                self._out,
                self._speed,
                self._pitch,
                progress_cb=lambda f: self.progressed.emit(int(f * 100)),
                cancel_cb=lambda: self._cancel,
            )
            self.done.emit(res.path, res.duration)
        except ExportCancelled:
            self.failed.emit(T("已取消导出", "Export cancelled"))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class _TrackLoader(QThread):
    """Decode one track off the UI thread and then read its metadata."""

    done = Signal(object, int)
    failed = Signal(str, int)

    def __init__(self, eng, p, epoch: int):
        super().__init__()
        self.eng, self.p = eng, p
        self.epoch = epoch

    def run(self):
        try:
            self.eng.load(self.p)
            self.done.emit({"path": self.p, "meta": read_track_meta(self.p)}, self.epoch)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc), self.epoch)


class MainWindow(QMainWindow):
    def __init__(self, playlist_dir: str | None = None):
        super().__init__()
        self.setWindowTitle(
            T(
                f"{APP_NAME} {__version__} · 变速变调播放器",
                f"{APP_NAME} {__version__} · Time-Stretch / Pitch-Shift Player",
            )
        )
        self.resize(440, 840)
        self.setMinimumSize(380, 640)
        self.setAcceptDrops(True)

        self.engine = PlayerEngine(self)
        self._load_thread: QThread | None = None
        self._load_epoch = 0
        self._pending_load: str | None = None
        self._closing = False
        self._dragging_progress = False
        self.linked = False
        self._syncing = False
        self._src_path: str | None = None
        self._export_worker = None

        self._playlist_dir: str = os.path.abspath(playlist_dir or app_root_dir())
        self._playlist_paths: list[str] = []
        self._manual_tracks: list[str] = []
        self._fs_watcher = QFileSystemWatcher(self)
        self._watch_timer = QTimer(self)
        self._watch_timer.setSingleShot(True)
        self._watch_timer.setInterval(150)
        self._watch_timer.timeout.connect(self.refresh_playlist)
        self._fs_watcher.directoryChanged.connect(lambda _p: self._watch_timer.start())

        self._build_ui()
        self._connect_engine()
        self.refresh_playlist()

        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {theme.SURFACE_3}; border-radius: 3px; min-height: 30px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("Content")
        scroll.setWidget(content)
        lay = QVBoxLayout(content)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)

        # header
        head = QHBoxLayout()
        head.setSpacing(6)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        about_tip = T("点击查看关于", "Click for About")
        app_title = ClickableLabel(APP_NAME)
        app_title.setStyleSheet(f"color: {theme.TEXT}; font-size: 16px; font-weight: 600;")
        app_title.setToolTip(about_tip)
        app_title.setCursor(Qt.PointingHandCursor)
        app_title.clicked.connect(self._show_about)
        ver = ClickableLabel(f"v{__version__}")
        ver.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        ver.setToolTip(about_tip)
        ver.setCursor(Qt.PointingHandCursor)
        ver.clicked.connect(self._show_about)
        title_row.addWidget(app_title)
        title_row.addWidget(ver)
        sub = QLabel(T("变速不变调 · 变调不变速 · 音高连结", "Time-stretch · Pitch shift · Linked pitch"))
        sub.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 10px;")
        title_box.addLayout(title_row)
        title_box.addWidget(sub)
        head.addLayout(title_box)
        head.addStretch(1)
        self.btn_open = PillButton(T("打开", "Open"), T("打开音频文件 (Ctrl+O)", "Open an audio file (Ctrl+O)"))
        self.btn_loop = PillButton(T("循环", "Loop"), T("循环播放", "Loop playback"), checkable=True)
        self.btn_export = PillButton(
            T("导出", "Export"),
            T("把当前速度/音高渲染成音频文件", "Render the current speed/pitch to an audio file"),
        )
        head.addWidget(self.btn_open)
        head.addWidget(self.btn_loop)
        head.addWidget(self.btn_export)
        lay.addLayout(head)

        # artwork
        art_row = QHBoxLayout()
        art_row.setContentsMargins(0, 2, 0, 4)
        art_row.addStretch(1)
        self.artwork = Artwork()
        art_row.addWidget(self.artwork)
        art_row.addStretch(1)
        lay.addLayout(art_row)

        # track info
        self.lbl_title = ElidedLabel(T("把音频文件拖进来", "Drop an audio file here"))
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setStyleSheet(f"color: {theme.TEXT}; font-size: 16px; font-weight: 600;")
        self.lbl_artist = ElidedLabel(T("或者点击右上角的「打开」", "or click “Open” in the top-right"))
        self.lbl_artist.setAlignment(Qt.AlignCenter)
        self.lbl_artist.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_artist)

        # progress
        self.wave = Waveform()
        self.wave.setMinimumHeight(32)
        self.wave.setMaximumHeight(36)
        lay.addWidget(self.wave)
        self.progress = ValueSlider(0.0, 1.0, 0.0, step=0.0)
        self.progress.setFixedHeight(26)
        self.progress.draggingChanged.connect(self._on_progress_drag)
        self.progress.valueChanged.connect(self._on_progress_value)
        lay.addWidget(self.progress)
        times = QHBoxLayout()
        self.lbl_pos = QLabel("0:00")
        self.lbl_pos.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 11px;")
        self.lbl_dur = QLabel("0:00")
        self.lbl_dur.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        times.addWidget(self.lbl_pos)
        times.addStretch(1)
        times.addWidget(self.lbl_dur)
        lay.addLayout(times)

        # speed card
        speed_card = Card(T("速度 · TEMPO", "SPEED · TEMPO"))
        speed_row = QHBoxLayout()
        speed_row.setSpacing(8)
        self.lbl_speed = QLabel("1.00×")
        self.lbl_speed.setStyleSheet(f"color: {theme.ACCENT}; font-size: 22px; font-weight: 600;")
        self.lbl_speed_pct = QLabel("100%")
        self.lbl_speed_pct.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        self.lbl_speed_pct.setAlignment(Qt.AlignBottom)
        speed_row.addWidget(self.lbl_speed)
        speed_row.addWidget(self.lbl_speed_pct)
        speed_row.addStretch(1)
        self.btn_speed_minus = self._step_button("−")
        self.btn_speed_plus = self._step_button("+")
        speed_row.addWidget(self.btn_speed_minus)
        speed_row.addWidget(self.btn_speed_plus)
        speed_card.body().addLayout(speed_row)
        self.speed_slider = ValueSlider(0.25, 4.0, 1.0, step=0.01, center=1.0)
        speed_card.body().addWidget(self.speed_slider)
        scale = QHBoxLayout()
        for txt in ("0.25×", "0.5×", "1×", "2×", "4×"):
            lab = QLabel(txt)
            lab.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 9px;")
            lab.setAlignment(Qt.AlignCenter)
            scale.addWidget(lab)
        speed_card.body().addLayout(scale)
        lay.addWidget(speed_card)

        # pitch card
        pitch_card = Card(T("音高 · PITCH", "PITCH"))
        self.btn_link = PillButton(
            T("连结速度", "Link speed"),
            T("速度与音高联动：快放升调、慢放降调（磁带式）", "Couple speed and pitch: faster=higher, slower=lower (tape-style varispeed)"),
            checkable=True,
        )
        self.btn_link.setFixedHeight(24)
        self.btn_link.setFont(theme.font(10, 500))
        pitch_card.add_header_widget(self.btn_link)
        pitch_row = QHBoxLayout()
        pitch_row.setSpacing(8)
        self.lbl_pitch = QLabel(T("+0.0 半音", "+0.0 semitones"))
        self.lbl_pitch.setStyleSheet(f"color: {theme.ACCENT}; font-size: 22px; font-weight: 600;")
        self.lbl_pitch_hz = QLabel(T("原调", "Original"))
        self.lbl_pitch_hz.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        self.lbl_pitch_hz.setAlignment(Qt.AlignBottom)
        pitch_row.addWidget(self.lbl_pitch)
        pitch_row.addWidget(self.lbl_pitch_hz)
        pitch_row.addStretch(1)
        self.btn_pitch_minus = self._step_button("−")
        self.btn_pitch_plus = self._step_button("+")
        pitch_row.addWidget(self.btn_pitch_minus)
        pitch_row.addWidget(self.btn_pitch_plus)
        pitch_card.body().addLayout(pitch_row)
        self.pitch_slider = ValueSlider(-24.0, 24.0, 0.0, step=0.1, center=0.0)
        pitch_card.body().addWidget(self.pitch_slider)
        scale2 = QHBoxLayout()
        for txt in ("-24", "-12", "0", "+12", "+24"):
            lab = QLabel(txt)
            lab.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 9px;")
            lab.setAlignment(Qt.AlignCenter)
            scale2.addWidget(lab)
        pitch_card.body().addLayout(scale2)
        lay.addWidget(pitch_card)

        # playlist card
        self.playlist_card = Card(T("播放列表 · PLAYLIST", "PLAYLIST"))
        self.btn_playlist_add = PillButton(
            T("+ 添加", "+ Add"),
            T("添加音频文件到播放列表", "Add audio files to playlist"),
        )
        self.btn_playlist_add.setFixedHeight(24)
        self.btn_playlist_add.setFont(theme.font(10, 500))
        self.btn_playlist_folder = PillButton(
            T("目录", "Folder"),
            T(
                "打开 PitchLab 目录（放入音频文件即可自动显示在播放列表中）",
                "Open PitchLab folder (audio files placed inside appear automatically)",
            ),
        )
        self.btn_playlist_folder.setFixedHeight(24)
        self.btn_playlist_folder.setFont(theme.font(10, 500))
        self.btn_playlist_refresh = PillButton(
            T("刷新", "Refresh"),
            T("重新扫描 PitchLab 目录下的音频文件", "Rescan audio files in PitchLab folder"),
        )
        self.btn_playlist_refresh.setFixedHeight(24)
        self.btn_playlist_refresh.setFont(theme.font(10, 500))
        self.playlist_card.add_header_widget(self.btn_playlist_add)
        self.playlist_card.add_header_widget(self.btn_playlist_folder)
        self.playlist_card.add_header_widget(self.btn_playlist_refresh)

        self.lbl_playlist_empty = QLabel(
            T(
                "把音频放入 PitchLab 目录或拖入窗口，即可自动显示在这里",
                "Place audio files in the PitchLab folder or drop them here",
            )
        )
        self.lbl_playlist_empty.setAlignment(Qt.AlignCenter)
        self.lbl_playlist_empty.setWordWrap(True)
        self.lbl_playlist_empty.setStyleSheet(
            f"color: {theme.TEXT_MUTED}; font-size: 11px; padding: 12px 6px;"
        )
        self.playlist_card.body().addWidget(self.lbl_playlist_empty)

        self.playlist_widget = QListWidget()
        self.playlist_widget.setObjectName("PlaylistWidget")
        self.playlist_widget.setMinimumHeight(110)
        self.playlist_widget.setMaximumHeight(180)
        self.playlist_widget.setFrameShape(QFrame.NoFrame)
        self.playlist_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.playlist_widget.setCursor(Qt.PointingHandCursor)
        self.playlist_widget.setStyleSheet(f"""
            QListWidget#PlaylistWidget {{
                background: {theme.SURFACE_2};
                border: 1px solid {theme.LINE};
                border-radius: 10px;
                padding: 4px;
                outline: none;
            }}
            QListWidget#PlaylistWidget::item {{
                color: {theme.TEXT};
                padding: 6px 8px;
                border-radius: 6px;
                margin: 1px 0px;
            }}
            QListWidget#PlaylistWidget::item:hover {{
                background: {theme.SURFACE_3};
            }}
            QListWidget#PlaylistWidget::item:selected {{
                background: {theme.SURFACE_3};
                color: {theme.ACCENT};
            }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {theme.SURFACE_3}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)
        self.playlist_card.body().addWidget(self.playlist_widget)
        lay.addWidget(self.playlist_card)

        lay.addStretch(1)

        # transport
        transport = QHBoxLayout()
        transport.setSpacing(8)
        self.btn_prev = PillButton("|◀", T("上一曲 (PageUp)", "Previous track (PageUp)"))
        self.btn_back = PillButton("◀ 5s", T("后退 5 秒 (←)", "Back 5 seconds (←)"))
        self.play_btn = PlayButton()
        self.btn_fwd = PillButton("5s ▶", T("前进 5 秒 (→)", "Forward 5 seconds (→)"))
        self.btn_next = PillButton("▶|", T("下一曲 (PageDown)", "Next track (PageDown)"))
        transport.addStretch(1)
        transport.addWidget(self.btn_prev)
        transport.addWidget(self.btn_back)
        transport.addWidget(self.play_btn)
        transport.addWidget(self.btn_fwd)
        transport.addWidget(self.btn_next)
        transport.addStretch(1)
        lay.addLayout(transport)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.btn_reset2 = PillButton(T("重置", "Reset"), T("重置速度与音高", "Reset speed and pitch"))
        self.btn_reset2.setFixedHeight(30)
        self.btn_reset2.setFont(theme.font(11, 500))
        self.lbl_volume_icon = QLabel(T("音量", "Volume"))
        self.lbl_volume_icon.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        self.volume_slider = ValueSlider(0.0, 1.0, 0.85, step=0.01)
        self.volume_slider.setFixedHeight(26)
        bottom.addWidget(self.btn_reset2)
        bottom.addWidget(self.lbl_volume_icon)
        bottom.addWidget(self.volume_slider, 1)
        lay.addLayout(bottom)

        # wiring (UI only)
        self.btn_open.clicked.connect(self.open_file)
        self.btn_loop.toggled.connect(self.engine.set_loop)
        self.play_btn.clicked.connect(self._on_play_clicked)
        self.btn_prev.clicked.connect(self.play_previous)
        self.btn_back.clicked.connect(lambda: self._seek_relative(-5.0))
        self.btn_fwd.clicked.connect(lambda: self._seek_relative(5.0))
        self.btn_next.clicked.connect(self.play_next)
        self.btn_reset2.clicked.connect(self.reset_params)
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        self.pitch_slider.valueChanged.connect(self._on_pitch_changed)
        self.btn_link.toggled.connect(self._on_link_toggled)
        self.volume_slider.valueChanged.connect(self.engine.set_volume)
        self.btn_export.clicked.connect(self.export_current)
        self.btn_speed_minus.clicked.connect(lambda: self._nudge_speed(-0.05))
        self.btn_speed_plus.clicked.connect(lambda: self._nudge_speed(+0.05))
        self.btn_pitch_minus.clicked.connect(lambda: self._nudge_pitch(-0.1))
        self.btn_pitch_plus.clicked.connect(lambda: self._nudge_pitch(+0.1))
        self.btn_playlist_add.clicked.connect(self._add_files_dialog)
        self.btn_playlist_folder.clicked.connect(self._open_playlist_folder)
        self.btn_playlist_refresh.clicked.connect(self.refresh_playlist)
        self.playlist_widget.itemClicked.connect(self._on_playlist_item_clicked)
        self.playlist_widget.itemActivated.connect(self._on_playlist_item_clicked)

    def _step_button(self, text: str) -> MetalRoundButton:
        return MetalRoundButton(text, T("微调", "Fine-tune"), size=30)

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            T(f"关于 {APP_NAME}", f"About {APP_NAME}"),
            T(
                f"{APP_NAME} {__version__}\n"
                "桌面端变速变调播放器。\n"
                "MIT 许可 · 独立实现。",
                f"{APP_NAME} {__version__}\n"
                "Desktop time-stretch / pitch-shift player.\n"
                "MIT-licensed · independent implementation.",
            ),
        )

    # ------------------------------------------------------------------
    def _connect_engine(self) -> None:
        self.engine.stateChanged.connect(self._on_state)
        self.engine.durationChanged.connect(self._on_duration)
        self.engine.error.connect(self._on_error)
        self.engine.finished.connect(self._on_finished)

    def _on_state(self, playing: bool) -> None:
        self.play_btn.set_playing(playing)

    def _on_duration(self, duration: float) -> None:
        self.lbl_dur.setText(format_time(duration))

    def _on_error(self, message: str) -> None:
        self.lbl_artist.setText(T(f"出错了：{message[:80]}", f"Error: {message[:80]}"))

    def _on_finished(self) -> None:
        self.play_btn.set_playing(False)

    # ------------------------------------------------------------------
    def _tick(self) -> None:
        if not self.engine.has_audio():
            return
        dur = self.engine.duration
        pos = self.engine.position()
        if not self._dragging_progress and dur > 0:
            self.progress.setValue(pos / dur, emit=False)
            self.wave.set_progress(pos / dur)
        self.lbl_pos.setText(format_time(pos))
        self.lbl_dur.setText(format_time(dur))

    def _on_progress_drag(self, dragging: bool) -> None:
        self._dragging_progress = dragging
        if not dragging and self.engine.has_audio():
            self.engine.seek(self.progress.value() * self.engine.duration)

    def _on_progress_value(self, value: float) -> None:
        if self._dragging_progress:
            self.lbl_pos.setText(format_time(value * self.engine.duration))

    # ------------------------------------------------------------------
    def _on_speed_changed(self, value: float) -> None:
        speed = round(value, 3)
        self.engine.set_speed(speed)
        self.lbl_speed.setText(f"{speed:.2f}×")
        self.lbl_speed_pct.setText(f"{int(round(speed * 100))}%")
        if self.linked and not self._syncing:
            self._sync_pitch_from_speed()

    def _on_pitch_changed(self, value: float) -> None:
        semis = round(value, 2)
        self.engine.set_pitch(semis)
        self.lbl_pitch.setText(T(f"{semis:+.1f} 半音", f"{semis:+.1f} semitones"))
        ratio = 2 ** (semis / 12.0)
        if self.linked:
            self.lbl_pitch_hz.setText(T("跟随速度", "Follows speed"))
        elif abs(semis) < 0.05:
            self.lbl_pitch_hz.setText(T("原调", "Original"))
        else:
            self.lbl_pitch_hz.setText(f"×{ratio:.3f}")
        if self.linked and not self._syncing:
            self._sync_speed_from_pitch()

    # -- speed / pitch linking ---------------------------------------
    def _on_link_toggled(self, on: bool) -> None:
        self.linked = bool(on)
        if self.linked:
            self._sync_pitch_from_speed()
            self.lbl_pitch_hz.setText(T("跟随速度", "Follows speed"))
        else:
            self._on_pitch_changed(self.pitch_slider.value())

    def _sync_pitch_from_speed(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        try:
            speed = max(0.25, min(4.0, self.speed_slider.value()))
            self.pitch_slider.setValue(12.0 * math.log2(speed))
        finally:
            self._syncing = False

    def _sync_speed_from_pitch(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        try:
            semis = max(-24.0, min(24.0, self.pitch_slider.value()))
            self.speed_slider.setValue(2 ** (semis / 12.0))
        finally:
            self._syncing = False

    def _nudge_speed(self, delta: float) -> None:
        self.speed_slider.setValue(self.speed_slider.value() + delta)

    def _nudge_pitch(self, delta: float) -> None:
        self.pitch_slider.setValue(self.pitch_slider.value() + delta)

    def reset_params(self) -> None:
        self.speed_slider.setValue(1.0)
        self.pitch_slider.setValue(0.0)

    def _seek_relative(self, delta: float) -> None:
        if self.engine.has_audio():
            self.engine.seek(self.engine.position() + delta)

    # -- export ------------------------------------------------------
    def export_current(self) -> None:
        if not self.engine.has_audio() or not self._src_path:
            QMessageBox.information(self, T("导出", "Export"), T("先打开一个音频文件吧", "Open an audio file first"))
            return

        stem = os.path.splitext(os.path.basename(self._src_path))[0]
        speed = self.speed_slider.value()
        pitch = self.pitch_slider.value()
        tag = f"{speed:.2f}x"
        if abs(pitch) >= 0.05:
            tag += f"_{pitch:+.1f}st"
        folder = os.path.dirname(self._src_path) or os.path.expanduser("~")
        suggested = os.path.join(folder, f"{stem}_{tag}.wav")

        path, selected = QFileDialog.getSaveFileName(
            self,
            T("导出音频", "Export audio"),
            suggested,
            T(
                "WAV 音频 (*.wav);;MP3 音频 (*.mp3);;FLAC 音频 (*.flac)",
                "WAV audio (*.wav);;MP3 audio (*.mp3);;FLAC audio (*.flac)",
            ),
        )
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".wav", ".mp3", ".flac"):
            ext = ".mp3" if "MP3" in selected else (".flac" if "FLAC" in selected else ".wav")
            path += ext

        if os.path.normcase(os.path.realpath(path)) == os.path.normcase(
            os.path.realpath(self._src_path)
        ):
            QMessageBox.warning(
                self,
                T("导出", "Export"),
                T(
                    "输出文件不能与当前打开的音频文件相同",
                    "The output file must not be the currently open audio file.",
                ),
            )
            return

        dlg = QProgressDialog(T("正在导出…", "Exporting…"), T("取消", "Cancel"), 0, 100, self)
        dlg.setWindowTitle(T("导出", "Export"))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setValue(0)
        dlg.setStyleSheet(f"""
            QProgressDialog {{ background: {theme.SURFACE}; color: {theme.TEXT}; }}
            QLabel {{ color: {theme.TEXT}; }}
            QProgressBar {{
                background: {theme.SURFACE_3}; border: none; border-radius: 6px;
                height: 12px; text-align: center; color: {theme.TEXT_MUTED};
            }}
            QProgressBar::chunk {{ background: {theme.ACCENT}; border-radius: 6px; }}
            QPushButton {{
                color: {theme.TEXT_DIM}; background: {theme.SURFACE_2};
                border: none; border-radius: 8px; padding: 6px 14px;
            }}
            QPushButton:hover {{ background: {theme.SURFACE_3}; }}
        """)

        worker = _ExportWorker(self._src_path, path, speed, pitch, self)
        self._export_worker = worker
        worker.progressed.connect(dlg.setValue)
        worker.done.connect(lambda p, d: self._on_export_done(dlg, p, d))
        worker.failed.connect(lambda m: self._on_export_failed(dlg, m))
        dlg.canceled.connect(worker.request_cancel)
        self.btn_export.setEnabled(False)
        worker.start()

    def _on_export_done(self, dlg, path: str, duration: float) -> None:
        dlg.close()
        self.btn_export.setEnabled(True)
        box = QMessageBox(self)
        box.setWindowTitle(T("导出完成", "Export complete"))
        box.setIcon(QMessageBox.Information)
        box.setText(T("导出完成", "Export complete"))
        box.setInformativeText(
            T(
                f"{os.path.basename(path)}\n时长 {format_time(duration)}",
                f"{os.path.basename(path)}\nDuration {format_time(duration)}",
            )
        )
        open_btn = box.addButton(T("打开文件夹", "Open folder"), QMessageBox.ActionRole)
        box.addButton(T("关闭", "Close"), QMessageBox.AcceptRole)
        box.exec()
        if box.clickedButton() is open_btn:
            try:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            except Exception:
                pass

    def _on_export_failed(self, dlg, message: str) -> None:
        dlg.close()
        self.btn_export.setEnabled(True)
        QMessageBox.warning(self, T("导出失败", "Export failed"), message[:300])

    # -- playlist ----------------------------------------------------
    def playlist_paths(self) -> list[str]:
        """Return the ordered list of audio file paths currently in the playlist."""
        return list(self._playlist_paths)

    def set_playlist_dir(self, folder: str) -> list[str]:
        """Set the watched PitchLab folder and refresh the playlist."""
        if folder and os.path.isdir(folder):
            self._playlist_dir = os.path.abspath(folder)
        return self.refresh_playlist()

    def refresh_playlist(self) -> list[str]:
        """Scan PitchLab's directory for audio files, merge manual tracks, and update the UI."""
        watched_dirs, discovered = scan_playlist_dirs(self._playlist_dir)

        old_dirs = self._fs_watcher.directories()
        if old_dirs:
            self._fs_watcher.removePaths(old_dirs)
        if watched_dirs:
            self._fs_watcher.addPaths(watched_dirs)

        merged: list[str] = []
        seen: set[str] = set()
        for p in discovered:
            norm = os.path.normcase(os.path.realpath(p))
            if norm not in seen:
                seen.add(norm)
                merged.append(os.path.abspath(p))

        kept_manual: list[str] = []
        for p in self._manual_tracks:
            if os.path.isfile(p):
                kept_manual.append(os.path.abspath(p))
                norm = os.path.normcase(os.path.realpath(p))
                if norm not in seen:
                    seen.add(norm)
                    merged.append(os.path.abspath(p))
        self._manual_tracks = kept_manual
        self._playlist_paths = merged
        self._update_playlist_ui()
        return list(self._playlist_paths)

    def add_to_playlist(self, paths: list[str] | str, play_first: bool = False) -> list[str]:
        """Add one or more files or directories to the playlist."""
        raw_list = [paths] if isinstance(paths, str) else list(paths)
        added: list[str] = []
        existing_manual = {os.path.normcase(os.path.realpath(p)) for p in self._manual_tracks if os.path.exists(p)}

        for entry in raw_list:
            if not entry:
                continue
            full = os.path.abspath(entry)
            if os.path.isdir(full):
                try:
                    names = sorted(os.listdir(full), key=lambda s: s.lower())
                except OSError:
                    names = []
                for name in names:
                    sub_file = os.path.join(full, name)
                    if is_audio_file(sub_file):
                        norm = os.path.normcase(os.path.realpath(sub_file))
                        if norm not in existing_manual:
                            existing_manual.add(norm)
                            self._manual_tracks.append(os.path.abspath(sub_file))
                        added.append(os.path.abspath(sub_file))
            elif os.path.isfile(full):
                norm = os.path.normcase(os.path.realpath(full))
                if norm not in existing_manual:
                    existing_manual.add(norm)
                    self._manual_tracks.append(full)
                added.append(full)

        self.refresh_playlist()
        if play_first and added:
            self._load_path(added[0])
        return added

    def _update_playlist_ui(self) -> None:
        count = len(self._playlist_paths)
        self.playlist_card.set_title(
            T(f"播放列表 · PLAYLIST ({count})", f"PLAYLIST ({count})")
        )
        self.lbl_playlist_empty.setVisible(count == 0)
        self.playlist_widget.setVisible(count > 0)

        current_norm = (
            os.path.normcase(os.path.realpath(self._src_path))
            if self._src_path and os.path.exists(self._src_path)
            else (os.path.normcase(os.path.abspath(self._src_path)) if self._src_path else "")
        )

        self.playlist_widget.blockSignals(True)
        try:
            self.playlist_widget.clear()
            selected_row = -1
            for idx, p in enumerate(self._playlist_paths):
                p_norm = (
                    os.path.normcase(os.path.realpath(p))
                    if os.path.exists(p)
                    else os.path.normcase(os.path.abspath(p))
                )
                is_active = bool(current_norm and p_norm == current_norm)
                prefix = "▶ " if is_active else f"{idx + 1:02d}. "
                name = os.path.basename(p)
                parent_dir = os.path.basename(os.path.dirname(p))
                root_name = os.path.basename(self._playlist_dir)
                if parent_dir and parent_dir.lower() != root_name.lower():
                    label_text = f"{prefix}{name}  [{parent_dir}]"
                else:
                    label_text = f"{prefix}{name}"
                item = QListWidgetItem(label_text)
                item.setData(Qt.UserRole, p)
                item.setToolTip(p)
                if is_active:
                    f = theme.font(12, 600)
                    item.setFont(f)
                    item.setForeground(QColor(theme.ACCENT))
                    selected_row = idx
                else:
                    item.setFont(theme.font(12, 400))
                    item.setForeground(QColor(theme.TEXT))
                self.playlist_widget.addItem(item)
            if selected_row >= 0:
                self.playlist_widget.setCurrentRow(selected_row)
        finally:
            self.playlist_widget.blockSignals(False)

    def _on_playlist_item_clicked(self, item: QListWidgetItem) -> None:
        if item is None:
            return
        path = item.data(Qt.UserRole)
        if path and os.path.isfile(path):
            self._load_path(str(path))

    def _add_files_dialog(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            T("添加音频文件到播放列表", "Add audio files to playlist"),
            self._playlist_dir,
            T(
                "音频文件 (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.opus *.wma *.amr);;所有文件 (*.*)",
                "Audio files (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.opus *.wma *.amr);;All files (*.*)",
            ),
        )
        if paths:
            self.add_to_playlist(paths, play_first=not self.engine.has_audio())

    def _open_playlist_folder(self) -> None:
        folder = self._playlist_dir
        os.makedirs(folder, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass

    def _on_play_clicked(self) -> None:
        if self.engine.has_audio():
            self.engine.toggle()
        elif self._playlist_paths:
            row = self.playlist_widget.currentRow()
            idx = row if 0 <= row < len(self._playlist_paths) else 0
            self._load_path(self._playlist_paths[idx])

    def _current_playlist_index(self) -> int:
        if not self._src_path or not self._playlist_paths:
            return -1
        target = (
            os.path.normcase(os.path.realpath(self._src_path))
            if os.path.exists(self._src_path)
            else os.path.normcase(os.path.abspath(self._src_path))
        )
        for idx, p in enumerate(self._playlist_paths):
            norm = (
                os.path.normcase(os.path.realpath(p))
                if os.path.exists(p)
                else os.path.normcase(os.path.abspath(p))
            )
            if norm == target:
                return idx
        return -1

    def play_next(self) -> None:
        if not self._playlist_paths:
            return
        idx = self._current_playlist_index()
        next_idx = (idx + 1) % len(self._playlist_paths)
        self._load_path(self._playlist_paths[next_idx])

    def play_previous(self) -> None:
        if not self._playlist_paths:
            return
        idx = self._current_playlist_index()
        prev_idx = (idx - 1) % len(self._playlist_paths) if idx >= 0 else 0
        self._load_path(self._playlist_paths[prev_idx])

    # ------------------------------------------------------------------
    def open_file(self, path: str | None = None) -> None:
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self,
                T("打开音频文件", "Open audio file"),
                "",
                T(
                    "音频文件 (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.opus *.wma *.amr);;所有文件 (*.*)",
                    "Audio files (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.opus *.wma *.amr);;All files (*.*)",
                ),
            )
        if not path:
            return
        self._load_path(path)

    def _load_path(self, path: str) -> None:
        abs_path = os.path.abspath(path)
        if os.path.isfile(abs_path):
            norm = os.path.normcase(os.path.realpath(abs_path))
            existing = {
                os.path.normcase(os.path.realpath(p))
                for p in self._playlist_paths
                if os.path.exists(p)
            }
            if norm not in existing:
                self._manual_tracks.append(abs_path)
                self._playlist_paths.append(abs_path)
        self._load_epoch += 1
        self._pending_load = path
        self._src_path = path
        self._update_playlist_ui()
        self.artwork.set_loading(True)
        self.lbl_title.setText(os.path.basename(path))
        self.lbl_artist.setText(T("正在解码…", "Decoding…"))
        self.lbl_dur.setText("0:00")
        self.lbl_pos.setText("0:00")
        self.wave.set_peaks(None)
        self.progress.setValue(0.0, emit=False)

        # Only one decode runs at a time. A newer request is kept as pending
        # and started when the active thread finishes; stale results are
        # ignored by _load_epoch. This keeps the QThread alive and prevents an
        # older load from replacing the newest track.
        self._start_pending_load()

    def _start_pending_load(self) -> None:
        if self._closing or self._load_thread is not None or self._pending_load is None:
            return
        path = self._pending_load
        self._pending_load = None
        epoch = self._load_epoch
        loader = _TrackLoader(self.engine, path, epoch)
        loader.done.connect(self._on_loaded)
        loader.failed.connect(self._on_load_failed)
        loader.finished.connect(self._on_load_thread_finished)
        self._load_thread = loader
        loader.start()

    def _on_load_thread_finished(self) -> None:
        self._load_thread = None
        if not self._closing:
            self._start_pending_load()

    def _on_loaded(self, result, epoch: int) -> None:
        if epoch != self._load_epoch or self._closing:
            return
        self.artwork.set_loading(False)
        if isinstance(result, dict):
            path = str(result.get("path") or "")
            meta = result.get("meta") or TrackMeta()
        else:
            path = str(result or "")
            meta = TrackMeta()
        name = os.path.splitext(os.path.basename(path))[0]
        file_title = name
        file_artist = T("未知艺术家", "Unknown artist")
        if " - " in name:
            file_artist, file_title = name.split(" - ", 1)
        title = meta.title or file_title
        artist = meta.artist or file_artist
        self.lbl_title.setText(title)
        self.lbl_artist.setText(artist)
        self.artwork.set_track(title, meta.cover)
        self.wave.set_peaks(self.engine.peaks())
        self._on_duration(self.engine.duration)
        self._update_playlist_ui()
        self.engine.play()

    def _on_load_failed(self, message: str, epoch: int) -> None:
        if epoch != self._load_epoch or self._closing:
            return
        self.artwork.set_loading(False)
        self.lbl_artist.setText(T(f"加载失败：{message[:60]}", f"Failed to load: {message[:60]}"))

    # ------------------------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        local_paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if not local_paths:
            return
        if len(local_paths) == 1 and os.path.isfile(local_paths[0]):
            self._load_path(local_paths[0])
        else:
            self.add_to_playlist(local_paths, play_first=True)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Space:
            self._on_play_clicked()
        elif key == Qt.Key_Left:
            self._seek_relative(-5.0)
        elif key == Qt.Key_Right:
            self._seek_relative(5.0)
        elif key == Qt.Key_PageUp:
            self.play_previous()
        elif key == Qt.Key_PageDown:
            self.play_next()
        elif key == Qt.Key_O and event.modifiers() & Qt.ControlModifier:
            self.open_file()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self._closing = True
        self._watch_timer.stop()
        self._load_epoch += 1
        self._pending_load = None
        loader = self._load_thread
        if loader is not None and loader.isRunning():
            loader.wait()
        self._load_thread = None
        self.engine.close()
        super().closeEvent(event)
