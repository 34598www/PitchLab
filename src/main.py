"""Entry point for PitchLab."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication

import theme
from i18n import T
from ui import MainWindow
from version import APP_NAME, __version__


def make_icon() -> QIcon:
    # Prefer the bundled skeuomorphic icon asset; fall back to a flat drawing.
    candidates = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(os.path.join(base, "assets", "icon.png"))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png"))
    for path in candidates:
        if os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                return QIcon(pm)

    pm = QPixmap(256, 256)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    grad = QColor(theme.ACCENT)
    p.setBrush(grad)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(8, 8, 240, 240, 56, 56)

    p.setBrush(QColor("#1B1410"))
    path = QPainterPath()
    path.moveTo(104, 78)
    path.lineTo(176, 128)
    path.lineTo(104, 178)
    path.closeSubpath()
    p.fillPath(path, QColor("#1B1410"))
    p.end()
    return QIcon(pm)


def run_selftest(path: str) -> int:
    """Headless smoke test used to verify the packaged exe."""
    import time

    from PySide6.QtCore import QCoreApplication

    from engine import PlayerEngine

    app = QCoreApplication([])  # noqa: F841
    eng = PlayerEngine()
    t0 = time.time()
    eng.load(path)
    print(f"loaded in {time.time() - t0:.2f}s duration={eng.duration:.1f}s sr={eng.sample_rate}")
    eng.play()
    time.sleep(2.0)
    pos = eng.position()
    print(f"play 2s -> pos={pos:.2f}s underruns={eng.underruns}")
    eng.set_speed(1.5)
    eng.set_pitch(-5.0)
    time.sleep(1.5)
    pos2 = eng.position()
    print(f"speed/pitch change -> pos={pos2:.2f}s underruns={eng.underruns}")
    eng.close()
    ok = pos > 0.5 and pos2 > pos
    print("SELFTEST OK" if ok else "SELFTEST FAIL")
    return 0 if ok else 2


def main() -> int:
    if "--version" in sys.argv or "-V" in sys.argv:
        print(f"{APP_NAME} {__version__}")
        return 0

    if "--selftest" in sys.argv:
        idx = sys.argv.index("--selftest")
        target = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else ""
        return run_selftest(target)

    if "--export" in sys.argv:
        idx = sys.argv.index("--export")
        args = sys.argv[idx + 1:]
        if len(args) < 2:
            print(T(
                "用法: --export <输入> <输出.wav|.mp3|.flac> [speed] [semitones]",
                "Usage: --export <input> <output.wav|.mp3|.flac> [speed] [semitones]",
            ))
            return 2
        from exporter import export_file

        src, out = args[0], args[1]
        try:
            speed = float(args[2]) if len(args) > 2 else 1.0
            pitch = float(args[3]) if len(args) > 3 else 0.0
        except ValueError:
            print(T(
                "参数错误: speed 和 semitones 必须是数字",
                "Invalid arguments: speed and semitones must be numbers",
            ))
            return 2
        last = -1

        def on_progress(f: float) -> None:
            nonlocal last
            pct = int(f * 100)
            if pct // 10 != last // 10:
                last = pct
                print(f"  {pct}%", flush=True)

        try:
            res = export_file(src, out, speed, pitch, progress_cb=on_progress)
        except Exception as exc:  # noqa: BLE001 - CLI should print one line, not a traceback
            message = " ".join(str(exc).split())
            print(T(f"导出失败: {message}", f"Export failed: {message}"))
            return 1
        print(f"EXPORT OK -> {res.path}  {res.duration:.1f}s")
        return 0

    if "--dump-ui" in sys.argv:
        idx = sys.argv.index("--dump-ui")
        target = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else ""
        out = sys.argv[idx + 2] if len(sys.argv) > idx + 2 else "ui.png"
        from PySide6.QtCore import QTimer

        app = QApplication(sys.argv[:1])
        app.setApplicationName(APP_NAME)
        app.setApplicationVersion(__version__)
        app.setStyle("Fusion")
        app.setStyleSheet(theme.APP_QSS)
        win = MainWindow()
        win.show()
        if "--link" in sys.argv:
            win.btn_link.setChecked(True)
            win.speed_slider.setValue(1.5)
        if target:
            win._load_path(target)

        def snap():
            win.grab().save(out)
            print("saved", out)
            app.quit()

        QTimer.singleShot(3000, snap)
        return app.exec()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_NAME)
    app.setStyle("Fusion")
    app.setWindowIcon(make_icon())
    app.setStyleSheet(theme.APP_QSS)

    win = MainWindow()
    win.show()

    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        win._load_path(sys.argv[1])

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
